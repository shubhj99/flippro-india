from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.services.rera_adapter import RegistryAudit

BASE_URL = 'http://localhost'


@pytest.fixture
def client():
    with TestClient(create_app('sqlite://'), base_url=BASE_URL) as test_client:
        yield test_client


def underwriting_inputs(**overrides):
    return {'city': 'Mumbai', 'agreement_price': '10000000', 'circle_rate_value': '9500000',
            'exit_price': '13000000', 'area_sqft': 900, **overrides}


def create_payload(**overrides):
    return {'name': 'Worli test asset', 'micromarket_id': 1, 'asset_type': 'residential', 'terms': underwriting_inputs(),
            'comps': [{'name': 'Worli test comp', 'area_sqft': 800, 'sale_price': 12000000, 'months_ago': 2}], **overrides}


def test_frontend_and_openapi(client):
    response = client.get('/')
    assert response.status_code == 200 and '<title>FlipPro India' in response.text
    assert "default-src 'self'" in response.headers['content-security-policy']
    for path in ['/assets/app.js', '/assets/styles.css', '/assets/pilot.js', '/assets/pilot.css', '/assets/vendor/tailwind.css',
                 '/assets/vendor/chart.umd.min.js', '/assets/vendor/lucide.min.js']:
        asset = client.get(path)
        assert asset.status_code == 200 and asset.content
    assert client.get('/openapi.json').json()['info']['title'] == 'FlipPro India'


def test_seed_inventory_and_filters(client):
    all_deals = client.get('/api/deals').json()
    original = [deal for deal in all_deals['items'] if deal['source'] == 'sample']
    assert len(original) == 18 and all_deals['next_after'] is None
    assert sum(deal['comp_count'] for deal in original) == 54
    assert len({deal['market']['city'] for deal in all_deals['items']}) == 16
    assert {deal['market']['tier'] for deal in all_deals['items']} == {1, 2}
    pune = client.get('/api/deals', params={'city': 'Pune', 'asset_type': 'commercial'}).json()['items']
    assert len(pune) == 1 and pune[0]['market']['city'] == 'Pune'
    assert client.get('/api/deals', params={'city': 'Pune', 'asset_type': 'residential'}).json()['items'] == []
    first = client.get('/api/deals', params={'limit': 2}).json()
    second = client.get('/api/deals', params={'limit': 2, 'after': first['next_after']}).json()
    assert [row['id'] for row in first['items'] + second['items']] == [1, 2, 3, 4]
    assert client.get('/api/deals/1').json()['comps'][0]['months_ago'] == 2
    assert client.get('/api/deals/9000').status_code == 404


def test_create_deal_and_registry_outcomes(client):
    created = client.post('/api/deals', json=create_payload(rera_number='TX-6789'))
    assert created.status_code == 201
    row = created.json()
    assert row['source'] == 'user' and row['comp_count'] == 1 and row['score']['recent_comp_count'] == 1
    assert row['terms']['agreement_price'] == '10000000'
    assert client.get(f'/api/deals/{row["id"]}').json()['name'] == 'Worli test asset'
    for deal_id, expected in ((row['id'], 'not_found'), (1, 'matched'), (6, 'review'), (8, 'missing')):
        response = client.post(f'/api/deals/{deal_id}/verify-rera')
        assert response.status_code == 200
        assert response.json()['status'] == expected and response.json()['source'] == 'simulated_registry'
        assert client.get(f'/api/deals/{deal_id}').json()['rera_audit'] == response.json()
    assert client.post('/api/deals/9000/verify-rera').status_code == 404
    assert client.post('/api/deals', json=create_payload(micromarket_id=999)).status_code == 404
    assert client.post('/api/deals', json=create_payload(terms=underwriting_inputs(city='Delhi'))).status_code == 422


def test_calculation_sensitivity_and_scenario_round_trip(client):
    terms = underwriting_inputs(holding_months=21, monthly_rent='54000', monthly_maintenance='5000')
    result = client.post('/api/underwriting/calculate', json=terms)
    assert result.status_code == 200 and result.headers['cache-control'] == 'no-store'
    result_data = result.json()
    assert result_data['duties']['stamp_duty'] == '600000.00'
    assert result_data['ltcg_cliff']['target_month'] == 24
    assert sum(map(Decimal, result_data['cash_flows'])) == Decimal(result_data['post_tax_net_profit'])
    grid = client.post('/api/underwriting/sensitivity', json=terms)
    assert grid.status_code == 200 and len(grid.json()['rows']) == 5
    assert grid.json()['rows'][2]['cases'][2]['annualized_equity_irr'] == result_data['annualized_equity_irr']
    response = client.post('/api/underwriting/scenarios', json={'name': 'IC base case', 'deal_id': 1, 'inputs': terms})
    assert response.status_code == 201 and response.json()['result'] == result_data
    saved = client.get('/api/underwriting/scenarios').json()['items']
    assert saved == [response.json()] and saved[0]['created_at'].endswith('+00:00')
    assert client.post('/api/underwriting/scenarios', json={'name': 'Invalid', 'deal_id': 2, 'inputs': terms}).status_code == 422
    assert client.post('/api/underwriting/scenarios', json={'name': 'Missing', 'deal_id': 999, 'inputs': terms}).status_code == 404


def test_investor_personas_and_micromarkets(client):
    first_ids = []
    for persona in ('value_flipper', 'income_investor', 'capital_preserver', 'growth_investor'):
        rows = client.get('/api/matches', params={'persona': persona, 'limit': 4}).json()
        assert rows['next_offset'] == 4 and rows['items'][0]['persona'] == persona
        scores = [item['match_score'] for item in rows['items']]
        assert scores == sorted(scores, reverse=True) and all(0 <= score <= 100 for score in scores)
        first_ids.append(rows['items'][0]['deal']['id'])
    assert len(set(first_ids)) >= 2
    delhi = client.get('/api/micromarkets', params={'city': 'Delhi'}).json()['items']
    assert {market['name'] for market in delhi} == {'Dwarka', 'Dwarka Sector 14', 'Vasant Kunj', 'Karkardooma'}
    assert all(market['city'] == 'Delhi' for market in delhi)
    by_city = client.get('/api/matches', params={'city': 'Bengaluru'}).json()['items']
    assert len(by_city) == 2 and all(item['deal']['market']['city'] == 'Bengaluru' for item in by_city)
    assert client.get('/api/matches', params={'persona': 'other'}).status_code == 422


def test_pipeline_lifecycle_conflict_and_partners(client):
    assert len(client.get('/api/pipeline').json()['items']) == 6
    payload = {'deal_id': 10, 'owner': 'Credit', 'next_action': 'Check tenant financials'}
    response = client.post('/api/pipeline', json=payload)
    assert response.status_code == 201 and response.json()['stage'] == 'Screening'
    item_id = response.json()['id']
    assert client.post('/api/pipeline', json=payload).status_code == 409
    changed = client.patch(f'/api/pipeline/{item_id}', json={'stage': 'Financing', 'owner': 'Legal'})
    assert changed.status_code == 200 and changed.json()['stage'] == 'Financing'
    assert changed.json()['next_action'] == payload['next_action']
    assert changed.json() in client.get('/api/pipeline', params={'stage': 'Financing'}).json()['items']
    assert client.patch(f'/api/pipeline/{item_id}', json={'stage': None}).status_code == 422
    assert client.patch(f'/api/pipeline/{item_id}', json={}).status_code == 422
    assert client.patch('/api/pipeline/9000', json={'stage': 'Closing'}).status_code == 404
    assert len(client.get('/api/partners').json()['items']) == 12
    partners = client.get('/api/partners', params={'category': 'Legal', 'city': 'Mumbai'}).json()['items']
    assert [(partner['category'], partner['city']) for partner in partners] == [('Legal', 'Mumbai')]


def test_economics_formula_and_zero_revenue(client):
    params = {'annual_transactions': 10, 'average_deal_value': '1000000', 'b2b_share': '.6', 'b2b_take_rate': '.01',
              'b2c_take_rate': '.02', 'annual_growth': '.1', 'annual_fixed_cost': '50000', 'cost_per_deal': '1000',
              'annual_cost_growth': '0'}
    result = client.get('/api/economics/simulate', params=params).json()
    year = result['years'][0]
    assert len(result['years']) == 5 and result['break_even_year'] == 1
    assert year['b2b_transactions'] == 6 and year['b2c_transactions'] == 4
    assert year['b2b_revenue'] == '60000.00' and year['b2c_revenue'] == '80000.00'
    assert year['ebitda'] == '80000.00' and year['effective_take_rate'] == '0.014000'
    zero = client.get('/api/economics/simulate', params={'b2b_take_rate': 0, 'b2c_take_rate': 0}).json()
    assert zero['break_even_year'] is None and zero['years'][0]['ebitda_margin'] is None
    assert client.get('/api/economics/simulate', params={'annual_transactions': 0}).status_code == 422


def test_error_boundaries_and_cross_origin_write(client):
    body = underwriting_inputs(ltv_pct='.90')
    invalid = client.post('/api/underwriting/calculate', json=body)
    assert invalid.status_code == 422 and invalid.json()['detail'][0]['loc'] == ['body', 'ltv_pct']
    assert invalid.json()['request_id'] == invalid.headers['x-request-id']
    assert client.post('/api/underwriting/calculate', content='{', headers={'Content-Type': 'application/json'}).status_code == 422
    assert client.get('/api/deals', params={'limit': 0}).status_code == 422
    assert client.get('/api/deals', headers={'Host': 'external.invalid'}).status_code == 400
    response = client.post('/api/deals/1/verify-rera', headers={'Origin': 'https://external.invalid'})
    assert response.status_code == 403 and response.json()['detail'] == 'Cross-origin write denied.'


def test_internal_error_is_redacted_and_correlated():
    app = create_app('sqlite://')

    @app.get('/api/test-failure')
    def fail():
        raise RuntimeError('Internal test message')

    with TestClient(app, base_url=BASE_URL) as client:
        result = client.get('/api/test-failure')
    assert result.status_code == 500 and 'Internal test message' not in result.text
    assert result.json()['request_id'] == result.headers['x-request-id']


def test_persistence_and_idempotent_seeding(tmp_path):
    url = f'sqlite:///{(tmp_path / "app.sqlite3").as_posix()}'
    with TestClient(create_app(url), base_url=BASE_URL) as client:
        assert client.post('/api/deals', json=create_payload()).status_code == 201
    with TestClient(create_app(url), base_url=BASE_URL) as client:
        rows = client.get('/api/deals').json()['items']
        assert len([row for row in rows if row['source'] != 'pilot']) == 19
        assert len([row for row in rows if row['source'] == 'pilot']) == 6
        assert len(client.get('/api/pipeline').json()['items']) == 6


def test_alternate_rera_adapter_is_used():
    class TestRegistry:
        def verify(self, city, registration):
            assert city == 'Mumbai' and registration == 'DEMO-0001'
            return RegistryAudit('test_registry', 'matched', registration, {'registry_match': True}, 'Test match')

    with TestClient(create_app('sqlite://', registry=TestRegistry()), base_url=BASE_URL) as client:
        result = client.post('/api/deals/1/verify-rera')
    assert result.status_code == 200 and result.json()['source'] == 'test_registry'
