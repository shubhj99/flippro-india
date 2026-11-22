from decimal import Decimal as D
import math
import sqlite3
from time import perf_counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend import pilot_data
from backend.database import setup_database
from backend.main import create_app
from backend.models import Base, Deal, DealComp, PilotReference, SavedScenario, SeedRun
from backend.schemas import UnderwritingInput
from backend.seed_data import seed
from backend.sqlite_snapshot import snapshot_database


TERMS = {'city': 'Delhi', 'agreement_price': '10000000', 'circle_rate_value': '10000000',
         'exit_price': '12000000', 'area_sqft': '1000', 'holding_months': 24, 'ltv_pct': '0',
         'buy_brokerage_pct': '0', 'sell_brokerage_pct': '0'}
COMP = {'name': 'Fictional nearby sale', 'sale_price': 12_000_000, 'area_sqft': 1000, 'months_ago': 12}


@pytest.fixture
def api():
    with TestClient(create_app('sqlite://'), base_url='http://localhost') as client:
        yield client


def new_deal(client, name, **overrides):
    data = {'name': name, 'micromarket_id': 8, 'asset_type': 'residential', 'terms': TERMS, **overrides}
    response = client.post('/api/deals', json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_seed_failure_rolls_back_pilot_only_and_fk_enforces(tmp_path, monkeypatch):
    url = f'sqlite:///{(tmp_path / "rollback.sqlite3").as_posix()}'
    engine, sessions = setup_database(url)
    Base.metadata.create_all(engine)
    with sessions() as db:
        seed(db)
    with engine.connect() as connection:
        assert connection.exec_driver_sql('PRAGMA foreign_keys').scalar_one() == 1
        with pytest.raises(IntegrityError):
            connection.execute(DealComp.__table__.insert().values(deal_id=999, name='orphan', sale_price=1, area_sqft=1, months_ago=0))

    real_seed = pilot_data._insert_pilot

    def fail_after_flush(db):
        real_seed(db)
        db.flush()
        raise RuntimeError('Fictional mid-seed failure')

    monkeypatch.setattr(pilot_data, '_insert_pilot', fail_after_flush)
    with sessions() as db:
        with pytest.raises(RuntimeError, match='mid-seed'):
            pilot_data.seed_pilot(db)
        assert db.scalar(select(func.count()).select_from(Deal)) == 18
        assert db.scalar(select(func.count()).select_from(PilotReference)) == 0
        assert db.get(SeedRun, 'ncr-pilot-references-v1') is None
    monkeypatch.setattr(pilot_data, '_insert_pilot', real_seed)
    with TestClient(create_app(url), base_url='http://localhost') as client:
        assert len(client.get('/api/pilot').json()['items']) == 8
    with engine.connect() as connection:
        assert connection.exec_driver_sql('PRAGMA foreign_key_check').all() == []
    engine.dispose()


def test_delhi_fixture_and_loss_parity_across_pilot_api_and_sensitivity(api):
    deal = new_deal(api, 'Fictional Delhi fixture')
    costs = api.post('/api/underwriting/calculate', json=TERMS).json()
    assert costs['purchase_cost'] == '10700000.00' and costs['loan_principal'] == '0.00'
    assert costs['allowable_cost_basis'] == '10700000.00'
    assert costs['capital_gains_tax'] == '169000.00' and costs['post_tax_net_profit'] == '1131000.00'
    assert list(map(D, costs['cash_flows'])) == [-10_700_000] + [0] * 23 + [11_831_000]
    assert math.isclose(costs['annualized_equity_irr'], (11_831_000 / 10_700_000) ** .5 - 1, abs_tol=1e-7)
    assert costs['downside']['capital_gains_tax'] == '91000.00'
    assert costs['downside']['post_tax_net_profit'] == '609000.00'
    assert 'Planning assumptions' in costs['planning_notice']
    sensitivity = api.post('/api/underwriting/sensitivity', json=TERMS).json()['rows']
    assert len(sensitivity) == 5 and all(len(row['cases']) == 5 for row in sensitivity)
    assert sensitivity[2]['cases'][2]['post_tax_net_profit'] == costs['post_tax_net_profit']
    assert sensitivity[2]['cases'][1]['post_tax_net_profit'] == costs['downside']['post_tax_net_profit']
    row = next(item for item in api.get('/api/pilot').json()['items'] if item['id'] == deal['id'])
    assert row['stress_profit'] == costs['downside']['post_tax_net_profit']
    assert row['stress_margin'] == costs['downside']['net_margin']
    assert row['net_margin'] == '0.105701'

    loss_terms = {**TERMS, 'exit_price': '9500000'}
    loss_deal = new_deal(api, 'Fictional Delhi loss', terms=loss_terms)
    loss = api.post('/api/underwriting/calculate', json=loss_terms).json()
    loss_row = next(item for item in api.get('/api/pilot').json()['items'] if item['id'] == loss_deal['id'])
    assert loss_row['after_cost_profit'] == loss['post_tax_net_profit'] == '-1200000.00'
    assert loss_row['irr'] == loss['annualized_equity_irr'] < 0
    assert loss_row['signal'] == 'Downside loss'
    assert api.post('/api/underwriting/calculate', json={**TERMS, 'exit_price': '.01'}).json()['annualized_equity_irr'] is None


def test_deal_edit_archive_restore_and_saved_scenario_versions(tmp_path, monkeypatch):
    url = f'sqlite:///{(tmp_path / "lifecycle.sqlite3").as_posix()}'
    with TestClient(create_app(url), base_url='http://localhost') as client:
        deal = new_deal(client, 'Fictional service flat', comps=[COMP])
        endpoint = f'/api/deals/{deal["id"]}'
        assert client.post('/api/deals', json={'name': 'fictional  SERVICE flat', 'micromarket_id': 8,
                           'asset_type': 'residential', 'terms': TERMS}).status_code == 409
        case_payload = {'name': 'Original model', 'deal_id': deal['id'], 'inputs': TERMS}
        case = client.post('/api/underwriting/scenarios', json={**case_payload, 'deal_revision': 1}).json()
        assert case['comparison']['deal_status'] == 'current'
        assert client.post('/api/pipeline', json={'deal_id': deal['id'], 'owner': 'Fixture', 'next_action': 'Inspect'}).status_code == 201
        assert client.patch(endpoint, json={'revision': 1, 'name': deal['name']}).json()['revision'] == 1
        assert client.patch(endpoint, json={'revision': 1, 'comps': [{**COMP, 'id': 999999}]}).status_code == 422
        edited = client.patch(endpoint, json={'revision': 1, 'terms': {**TERMS, 'exit_price': '11500000'},
                              'comps': [{**COMP, 'id': deal['comps'][0]['id'], 'months_ago': 13}]}).json()
        assert edited['revision'] == 2 and edited['comps'][0]['recent'] is False
        row = next(row for row in client.get('/api/pilot').json()['items'] if row['id'] == deal['id'])
        assert row['entry_discount'] is None and row['evidence_status'] == 'needs_comps'
        assert D(row['after_cost_profit']) < D(case['result']['post_tax_net_profit'])
        assert client.patch(endpoint, json={'revision': 1, 'name': 'Stale write'}).status_code == 409
        stale = client.post('/api/underwriting/scenarios', json={**case_payload, 'deal_revision': 1})
        assert stale.status_code == 201 and stale.json()['comparison']['deal_status'] == 'changed'
        assert stale.json()['comparison']['saved_deal_revision'] == 1
        untracked = client.post('/api/underwriting/scenarios', json=case_payload)
        assert untracked.status_code == 201 and untracked.json()['comparison']['deal_status'] == 'legacy_untracked'
        assert client.post('/api/underwriting/scenarios', json={**case_payload, 'deal_revision': 3}).status_code == 409
    with TestClient(create_app(url), base_url='http://localhost') as client:
        from backend.routers import underwriting as route

        monkeypatch.setattr(route, 'MODEL_VERSION', 'fixture-next-version')
        loaded = client.get('/api/underwriting/scenarios').json()['items'][0]
        assert loaded['result'] == case['result'] and loaded['inputs'] == case['inputs']
        assert loaded['comparison']['deal_status'] == 'changed' and loaded['comparison']['model_changed']
        assert client.delete(endpoint).json()['archived'] is True
        assert client.delete(endpoint).json()['revision'] == 3
        assert client.get(endpoint).json()['comps'][0]['id'] == deal['comps'][0]['id']
        assert deal['id'] not in {row['id'] for row in client.get('/api/pilot').json()['items']}
        assert deal['id'] not in {row['id'] for row in client.get('/api/deals').json()['items']}
        assert deal['id'] in {row['id'] for row in client.get('/api/deals?include_archived=true').json()['items']}
        assert any(item['deal_id'] == deal['id'] and item['deal_archived'] for item in client.get('/api/pipeline').json()['items'])
        assert client.get('/api/underwriting/scenarios').json()['items'][0]['comparison']['deal_status'] == 'archived'
        assert client.post(endpoint + '/restore').json()['archived'] is False
        assert deal['id'] in {row['id'] for row in client.get('/api/pilot').json()['items']}


def test_intake_evidence_and_invalid_comparables(api):
    payload = {'name': 'Fictional validated property', 'micromarket_id': 8, 'asset_type': 'residential', 'terms': TERMS}
    for invalid in ([{**COMP, 'sale_price': 0}], [{'name': 'Incomplete'}], [COMP, COMP]):
        assert api.post('/api/deals', json={**payload, 'comps': invalid}).status_code == 422
    evidence = {'thesis': 'Fictional', 'diligence': 'Check its comps'}
    for location in ('?access_token=', '?session_token=', '#'):
        secret_link = {**evidence, 'source_url': f'https://example.test/{location}fictional-private-marker'}
        response = api.post('/api/deals', json={**payload, 'pilot_evidence': secret_link})
        assert response.status_code == 422 and 'fictional-private-marker' not in response.text
    public_url = 'https://example.test/project'
    accepted = api.post('/api/deals', json={**payload, 'pilot_evidence': {**evidence, 'source_url': public_url}})
    assert accepted.status_code == 201 and accepted.json()['pilot_reference']['source_url'] == public_url
    reference = next(row for row in api.get('/api/pilot').json()['items'] if row['source'] == 'pilot')
    endpoint = f'/api/deals/{reference["id"]}'
    updated = api.patch(endpoint, json={'revision': 1, 'comps': [COMP]}).json()
    assert updated['provenance'] == 'published_reference' and updated['comps'][0]['provenance'] == 'user_entered'


@pytest.mark.parametrize(('rent', 'rate', 'months', 'dscr', 'proceeds', 'payment'), [
    ('6000', '0', 120, '1.25', '576000.00', '4800.00'),
    ('10000', '0', 120, '1.25', '650000.00', '5416.67'),
    ('12500', '.12', 1, '1.25', '9900.99', '10000.00'),
    ('.03', '0', 1, '2', '0.01', '0.01'),
    ('0', '0', 1, '1.25', '0.00', '0.00'),
])
def test_lrd_respects_both_caps_at_currency_precision(api, rent, rate, months, dscr, proceeds, payment):
    data = {**TERMS, 'agreement_price': '1000000', 'monthly_rent': rent, 'vacancy_pct': '0',
            'lrd_interest_rate': rate, 'lrd_tenor_months': months, 'lrd_min_dscr': dscr}
    result = api.post('/api/underwriting/calculate', json=data).json()['lrd']
    assert result['indicative_lrd_proceeds'] == proceeds
    assert result['monthly_lrd_debt_service'] == payment
    assert D(proceeds) <= D('650000') and D(payment) * D(dscr) <= D(rent)


def test_boundary_inputs_and_pipeline_and_economics(api):
    base = api.post('/api/underwriting/calculate', json=TERMS).json()
    assert base['duties']['assessable_value'] == '10000000' and base['sec_50c_alert'] is False
    nri = api.post('/api/underwriting/calculate', json={**TERMS, 'seller_residency': 'nri', 'lower_deduction_rate': '.07'}).json()
    assert D(nri['tds']['withholding']) == 700_000
    short = api.post('/api/underwriting/calculate', json={**TERMS, 'holding_months': 23, 'ltv_pct': '.899999',
                     'construction_status': 'under_construction'}).json()
    assert short['capital_gains_regime'] == 'STCG' and short['gst'] == '500000.00'
    assert api.post('/api/underwriting/calculate', json={**TERMS, 'ltv_pct': '.90'}).status_code == 422

    data = {'deal_id': 8, 'owner': 'Fixture', 'next_action': 'Review'}
    assert api.post('/api/pipeline', json={**data, 'stage': 'Closed'}).status_code == 409
    item_id = api.post('/api/pipeline', json=data).json()['id']
    endpoint = f'/api/pipeline/{item_id}'
    assert api.post('/api/pipeline', json=data).status_code == 409
    assert api.patch(endpoint, json={'stage': 'Closed'}).status_code == 409
    assert api.patch(endpoint, json={'stage': 'Closing'}).status_code == 200
    assert api.patch(endpoint, json={'stage': 'Closed'}).status_code == 200
    assert api.patch(endpoint, json={'stage': 'Financing'}).status_code == 409
    assert all(row['capacity_status'] == 'unverified' for row in api.get('/api/partners').json()['items'])

    projection = api.get('/api/economics/simulate').json()
    first, last = projection['years'][0], projection['years'][-1]
    assert (first['transactions'], first['b2b_transactions'], first['b2c_transactions']) == (120, 78, 42)
    assert (last['transactions'], last['b2b_transactions'], last['b2c_transactions']) == (343, 223, 120)
    assert (first['revenue'], first['ebitda']) == ('21150000.00', '10490000.00')
    assert (last['revenue'], last['variable_cost'], last['fixed_cost'], last['ebitda']) == (
        '60450000.00', '9039353.40', '12444850.00', '38965796.60')
    assert projection['break_even_year'] == 1


def test_snapshot_restore_and_redacted_errors(tmp_path, caplog):
    source, backup, restored = (tmp_path / name for name in ('source.sqlite3', 'backup.sqlite3', 'restored.sqlite3'))
    app = create_app(f'sqlite:///{source.as_posix()}')

    @app.get('/fictional-private-error')
    def private_error():
        raise RuntimeError('fictional-private-canary')

    with TestClient(app, base_url='http://localhost') as client:
        response = client.get('/fictional-private-error')
        assert response.status_code == 500 and 'fictional-private-canary' not in response.text
        assert 'fictional-private-canary' not in caplog.text and response.headers['X-Request-ID'] in caplog.text
        wrong_body = client.post('/api/underwriting/calculate', json={**TERMS, 'fictional-private-canary': True})
        assert wrong_body.status_code == 422 and 'fictional-private-canary' not in wrong_body.text
    with pytest.raises(RuntimeError, match='Check the configured database') as error:
        with TestClient(create_app('fictional-private-database-canary'), base_url='http://localhost'):
            pass
    assert 'fictional-private-database-canary' not in caplog.text + str(error.value)
    snapshot_database(source, backup)
    snapshot_database(backup, restored)
    with pytest.raises(FileExistsError):
        snapshot_database(backup, restored)
    with sqlite3.connect(restored) as db:
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
        assert db.execute('SELECT COUNT(*) FROM deals').fetchone()[0] == 24


def test_pilot_ties_and_offset_pages_on_500_fictional_deals(api):
    terms = UnderwritingInput.model_validate(TERMS).model_dump(mode='json')
    with api.app.state.session_factory() as db:
        db.add_all(Deal(name=f'Fictional scale case {index}', micromarket_id=8, asset_type='residential',
                        source='user', terms=terms) for index in range(500))
        db.commit()
    started = perf_counter()
    offset, ids, ties = 0, [], []
    while offset is not None:
        response = api.get('/api/pilot', params={'limit': 100, 'offset': offset}).json()
        ids.extend(row['id'] for row in response['items'])
        ties.extend(row['id'] for row in response['items'] if row['name'].startswith('Fictional scale case'))
        offset = response['next_offset']
    assert len(ids) == len(set(ids)) == 508
    assert len(ties) == 500 and ties == sorted(ties)
    assert [row['id'] for row in api.get('/api/pilot?limit=100').json()['items']] == ids[:100]
    print(f'Pilot offset traversal: {len(ids)} rows in {perf_counter() - started:.3f}s including repeat page')
