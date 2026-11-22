from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.database import setup_database
from backend.main import create_app
from backend.models import Base, Deal, DealComp, PipelineItem, SavedScenario
from backend.schemas import UnderwritingInput
from backend.seed_data import seed


@pytest.fixture
def client():
    with TestClient(create_app('sqlite://'), base_url='http://localhost') as test_client:
        yield test_client


def test_pilot_ranking_includes_local_inventory_and_published_references(client):
    rows = client.get('/api/pilot').json()['items']
    assert len(rows) == 8
    assert {row['city'] for row in rows} == {'Delhi', 'Gurugram'}
    assert [row['score'] for row in rows] == sorted((row['score'] for row in rows), reverse=True)
    for row in rows:
        assert row['score'] == sum(row['components'].values()) <= 100
        assert row['location']['precision'] == 'micromarket'
        assert 28 < row['location']['latitude'] < 29 and 76 < row['location']['longitude'] < 78
    published = [row for row in rows if row['source'] == 'pilot']
    assert len(published) == 6
    assert all(row['reference']['source_url'].startswith('https://') for row in published)
    assert all(row['entry_discount'] is None and row['comp_count'] == 0 for row in published)
    assert all(row['components']['entry_discount'] == 0 for row in published)
    delhi = client.get('/api/pilot?city=Delhi&limit=2').json()
    assert len(delhi['items']) == 2 and delhi['next_offset'] == 2
    assert all(row['city'] == 'Delhi' for row in delhi['items'])
    assert client.get('/api/pilot?city=Delhi&offset=2').json()['next_offset'] is None
    assert client.get('/api/pilot?city=Mumbai').status_code == 422


def test_pilot_scores_compare_after_cost_results_at_base_and_stress_exit(client):
    row = next(item for item in client.get('/api/pilot').json()['items'] if item['id'] == 8)
    terms = client.get('/api/deals/8').json()['terms']
    base = client.post('/api/underwriting/calculate', json=terms).json()
    stress_exit = str(D(terms['exit_price']) * D('.95'))
    stress = client.post('/api/underwriting/calculate', json={**terms, 'exit_price': stress_exit}).json()
    assert D(row['stress_change']) == D('.05')
    assert row['after_cost_profit'] == base['post_tax_net_profit']
    assert row['stress_profit'] == stress['post_tax_net_profit']
    assert D(row['net_margin']) == (D(row['after_cost_profit']) / D(base['purchase_cost'])).quantize(D('.000001'))
    assert row['components']['comparable_depth'] == 3


def test_add_pilot_property_and_reference(client):
    payload = {
        'name': 'Pilot user property', 'micromarket_id': 8, 'asset_type': 'residential',
        'terms': {'city': 'Delhi', 'agreement_price': '9500000', 'circle_rate_value': '9250000',
                  'exit_price': '14000000', 'area_sqft': '1100', 'holding_months': 24},
        'pilot_evidence': {'thesis': 'Buy below a comparable in the same building.',
                           'diligence': 'Review title and verify area.', 'source_url': 'https://dda.gov.in/'},
        'comps': [{'name': 'Entered comp', 'area_sqft': 1100, 'sale_price': 10800000, 'months_ago': 2}],
    }
    invalid = {**payload, 'pilot_evidence': {**payload['pilot_evidence'], 'source_url': 'javascript:alert(1)'}}
    assert client.post('/api/deals', json=invalid).status_code == 422
    other_city = {**payload, 'terms': {**payload['terms'], 'city': 'Mumbai'}, 'micromarket_id': 1}
    assert client.post('/api/deals', json=other_city).status_code == 422
    response = client.post('/api/deals', json=payload)
    assert response.status_code == 201, response.text
    saved = response.json()
    row = next(item for item in client.get('/api/pilot?city=Delhi').json()['items'] if item['id'] == saved['id'])
    assert row['source'] == 'user' and row['comp_count'] == 1 and D(row['entry_discount']) > 0
    assert row['reference']['thesis'] == payload['pilot_evidence']['thesis']
    assert row['reference'] == saved['pilot_reference']


def test_pilot_upgrade_preserves_rows_and_seeds_only_once(tmp_path):
    url = f'sqlite:///{(tmp_path / "pre-pilot.sqlite3").as_posix()}'
    engine, session_factory = setup_database(url)
    new_tables = {'pilot_references', 'deal_lifecycle', 'scenario_snapshots'}
    old_tables = [table for table in Base.metadata.sorted_tables if table.name not in new_tables]
    Base.metadata.create_all(engine, tables=old_tables)
    with session_factory() as session:
        seed(session)
        item = session.scalar(select(PipelineItem).where(PipelineItem.deal_id == 1))
        item.next_action = 'Keep this workspace edit.'
        terms = UnderwritingInput(city='Delhi', agreement_price=10_000_000, circle_rate_value=10_000_000,
                                  exit_price=12_000_000, area_sqft=1000).model_dump(mode='json')
        session.add(Deal(name='Existing user deal', micromarket_id=8, asset_type='residential', terms=terms, source='user',
                         comps=[DealComp(name='Keep user comp', area_sqft=1000, sale_price=11_000_000, months_ago=2)]))
        session.add(SavedScenario(name='Existing retained case', deal_id=1, inputs={'keep': True}, result={'keep': True}))
        session.commit()
    with engine.connect() as connection:
        before = {table.name: connection.execute(table.select()).all() for table in old_tables}

    for _ in range(2):
        with TestClient(create_app(url), base_url='http://localhost') as api:
            assert len(api.get('/api/pilot').json()['items']) == 9
            assert len(api.get('/api/deals').json()['items']) == 25

    with engine.connect() as connection:
        assert connection.exec_driver_sql('PRAGMA foreign_key_check').all() == []
        for table in old_tables:
            rows_after = set(connection.execute(table.select()).all()) if table.name == 'seed_runs' else None
            if rows_after is not None:
                assert set(before[table.name]) <= rows_after
                continue
            key = table.primary_key.columns.values()[0]
            existing_ids = [row._mapping[key] for row in before[table.name]]
            after = connection.execute(table.select().where(key.in_(existing_ids)).order_by(key)).all()
            old = sorted(before[table.name], key=lambda row: row._mapping[key])
            assert after == old, table.name
    engine.dispose()
