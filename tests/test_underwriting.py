from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from backend.schemas import UnderwritingInput
from backend.services.underwriting import annualized_irr, calculate, duties, sensitivity


def inputs(**overrides):
    return UnderwritingInput(**{
        'city': 'Mumbai', 'agreement_price': 10_000_000, 'circle_rate_value': 9_000_000,
        'exit_price': 14_000_000, 'area_sqft': 1000, **overrides,
    })


@pytest.mark.parametrize('city,stamp,registration,transfer', [
    ('Mumbai', 600000, 30000, 0), ('Pune', 700000, 30000, 0), ('Thane', 700000, 30000, 0),
    ('Bengaluru', 560000, 200000, 0), ('Delhi', 600000, 100000, 0), ('Gurugram', 700000, 50000, 0),
    ('Noida', 700000, 100000, 0), ('Lucknow', 700000, 100000, 0), ('Hyderabad', 400000, 50000, 150000),
    ('Ahmedabad', 490000, 100000, 0), ('Surat', 490000, 100000, 0), ('Jaipur', 720000, 100000, 0),
    ('Chennai', 700000, 400000, 0), ('Kochi', 800000, 200000, 0), ('Chandigarh', 700000, 100000, 0),
    ('Mohali', 700000, 100000, 0),
])
def test_city_duties(city, stamp, registration, transfer):
    result = duties(inputs(city=city))
    assert (result['stamp_duty'], result['registration'], result['transfer_duty']) == (stamp, registration, transfer)
    assert result['total_duties'] == stamp + registration + transfer


@pytest.mark.parametrize('city,buyer,stamp,registration', [
    ('Mumbai', 'female', 500000, 30000), ('Pune', 'female', 600000, 30000), ('Thane', 'female', 600000, 30000),
    ('Delhi', 'corporate', 700000, 100000), ('Delhi', 'joint', 500000, 100000), ('Delhi', 'female', 400000, 100000),
    ('Gurugram', 'female', 500000, 50000), ('Gurugram', 'joint', 600000, 50000),
    ('Noida', 'joint', 650000, 100000), ('Ahmedabad', 'female', 390000, 0), ('Surat', 'female', 390000, 0),
    ('Jaipur', 'female', 600000, 100000), ('Chandigarh', 'joint', 600000, 100000), ('Mohali', 'female', 500000, 100000),
    ('Bengaluru', 'female', 560000, 200000), ('Hyderabad', 'female', 400000, 50000), ('Chennai', 'female', 700000, 400000),
])
def test_profile_concessions(city, buyer, stamp, registration):
    result = duties(inputs(city=city, buyer_profile=buyer))
    assert (result['stamp_duty'], result['registration']) == (stamp, registration)


@pytest.mark.parametrize('value,rate', [(2_000_000, '.02'), (2_000_001, '.03'), (4_500_000, '.03'), (4_500_001, '.05')])
def test_bengaluru_slab_ceilings(value, rate):
    result = duties(inputs(city='Bengaluru', agreement_price=1_000_000, circle_rate_value=value))
    assert result['assessable_value'] == value
    assert result['base_stamp_rate'] == D(rate)
    assert result['registration'] == D(value) * D('.02')


@pytest.mark.parametrize('value,fee', [(50000, 100), (50001, 500), (2500000, 12500), (2500001, 15000), (3000000, 15000),
                                       (3000001, 20000), (9000000, 45000), (9000001, 50000)])
def test_haryana_registration_schedule(value, fee):
    result = duties(inputs(city='Gurugram', circle_rate_value=value, agreement_price=value))
    assert result['registration'] == fee


def test_duty_cap_and_up_authority_surcharge():
    small = duties(inputs(agreement_price=500_000, circle_rate_value=600_000))
    assert small['registration'] == 6000
    up = duties(inputs(city='Noida', buyer_profile='female', up_authority_surcharge=True, agreement_price=20_000_000))
    assert up['stamp_concession'] == 100_000
    assert up['authority_surcharge'] == 400_000
    assert up['stamp_duty'] == 1_700_000
    below_cap = duties(inputs(city='Lucknow', buyer_profile='female', agreement_price=5_000_000, circle_rate_value=5_000_000))
    assert below_cap['stamp_duty'] == 300_000


def test_included_metro_cess_and_corporate_surcharge_are_itemized():
    mumbai = duties(inputs())
    delhi = duties(inputs(city='Delhi', buyer_profile='corporate'))
    assert (mumbai['base_stamp_duty'], mumbai['metro_cess'], mumbai['stamp_duty']) == (500000, 100000, 600000)
    assert (delhi['base_stamp_duty'], delhi['corporate_surcharge'], delhi['stamp_duty']) == (600000, 100000, 700000)


def test_safe_harbor_exact_boundary_and_reference_screen():
    at = calculate(inputs(agreement_price=9_000_000, circle_rate_value=10_000_000))
    below = calculate(inputs(agreement_price='8999999.99', circle_rate_value=10_000_000))
    assert at['sec_50c_alert'] is False and at['phantom_taxable_differential'] == 0
    assert at['circle_rate_reference'] == {'buyer_screening_alert': True, 'seller_screening_alert': True}
    assert below['sec_50c_alert'] and below['phantom_taxable_differential'] == D('1000000.01')
    assert '56(2)(x)' in below['warnings'][0] and '50C' in below['warnings'][0]


def test_resident_tds_coverage_and_nri_certificate():
    under = calculate(inputs(agreement_price=4_900_000, circle_rate_value=5_100_000))['tds']
    at = calculate(inputs(agreement_price=5_000_000, circle_rate_value=4_800_000))['tds']
    nri = calculate(inputs(seller_residency='nri', nri_tds_rate='.1495'))['tds']
    certificate = calculate(inputs(seller_residency='nri', lower_deduction_rate='0'))['tds']
    assert under['withholding'] == 0 and under['resident_higher_value_estimate'] == 51_000
    assert at['withholding'] == 50_000 and at['seller_payout'] == 4_950_000
    assert nri['withholding'] == 1_495_000 and nri['additional_buyer_cost'] == 0
    assert certificate['withholding'] == 0


def test_gst_tax_basis_and_cash_flow_timing():
    use = inputs(construction_status='under_construction', holding_months=23, capital_renovation_cost=200_000,
                 monthly_maintenance=4_000, monthly_rent=20_000)
    result = calculate(use)
    ready = calculate(use.model_copy(update={'construction_status': 'ready_oc_received'}))
    assert result['gst'] == 500_000 and result['builder_transfer_fee'] == 150_000
    assert ready['gst'] == 0 and ready['builder_transfer_fee'] == 0
    assert result['allowable_cost_basis'] == 11_070_000
    assert result['capital_gains_regime'] == 'STCG' and result['capital_gains_tax_rate'] == D('.312')
    assert result['capital_gains_tax'] == 914_160
    assert result['total_interest_carry'] == 1_045_000
    assert len(result['cash_flows']) == 24 and result['cash_flows'][-1] == result['exit_proceeds_after_tax_and_debt']
    assert result['cash_flows'][1:-1] == [-32_500] * 22
    assert sum(result['cash_flows']) == result['post_tax_net_profit']
    assert (ready['post_tax_net_profit'] - result['post_tax_net_profit']) == 650_000


def test_ltcg_cliff_savings_net_of_carry_and_hold_range():
    at_23 = calculate(inputs(holding_months=23))
    at_24 = calculate(inputs(holding_months=24))
    assert at_24['capital_gains_tax_rate'] == D('.13')
    assert at_24['capital_gains_regime'] == 'LTCG' and at_24['ltcg_cliff'] is None
    assert at_23['ltcg_cliff']['post_tax_profit_change'] == at_24['post_tax_net_profit'] - at_23['post_tax_net_profit']
    assert calculate(inputs(holding_months=17))['ltcg_cliff'] is None
    assert calculate(inputs(holding_months=18))['ltcg_cliff']['extra_months'] == 6
    assert calculate(inputs(exit_price=1_000_000))['capital_gains_tax'] == 0


def test_annualized_irr_edge_cases_and_known_root():
    assert annualized_irr([-100] + [0] * 11 + [115]) == pytest.approx(.15, abs=2e-6)
    assert annualized_irr([-100, 110]) == pytest.approx(1.1 ** 12 - 1, abs=2e-6)
    assert annualized_irr([-100] + [0] * 11 + [30]) == pytest.approx(-.70, abs=2e-6)
    assert annualized_irr([-100, 10_000]) is None
    assert annualized_irr([-100, -50]) is None
    assert annualized_irr([-100, 500, -450]) is None
    assert annualized_irr([0, 10]) is None
    assert annualized_irr([-1, float('nan')]) is None
    assert annualized_irr([-1, float('inf')]) is None


def test_lrd_constraint_and_zero_rate():
    no_rent = calculate(inputs(monthly_maintenance=1000))['lrd']
    financed = calculate(inputs(monthly_rent=21_000, monthly_maintenance=2000, lrd_interest_rate=0, lrd_tenor_months=100))['lrd']
    assert no_rent['indicative_lrd_proceeds'] == 0 and no_rent['dscr'] is None
    assert financed['monthly_net_operating_income'] == 17_950
    assert financed['indicative_lrd_proceeds'] == 1_436_000
    assert financed['monthly_lrd_debt_service'] == 14_360
    assert financed['dscr'] == D('1.25')


def test_sensitivity_dimensions_center_and_edges():
    data = sensitivity(inputs())
    assert len(data['rows']) == 5 and all(len(row['cases']) == 5 for row in data['rows'])
    assert data['rows'][2]['cases'][2]['post_tax_net_profit'] == calculate(inputs())['post_tax_net_profit']
    assert data['rows'][0]['cases'][0]['exit_price'] == 12_600_000
    assert data['rows'][3]['cases'][2]['capital_gains_regime'] == 'LTCG'
    assert sensitivity(inputs(holding_months=1))['rows'][0]['cases'] == [None] * 5


@pytest.mark.parametrize('overrides', [
    {'ltv_pct': '.90'}, {'agreement_price': 0}, {'exit_price': -100}, {'monthly_rent': 'nan'},
    {'holding_months': 0}, {'holding_months': '12'}, {'city': 'Goa'}, {'lower_deduction_rate': 0},
    {'lower_deduction_rate': '.14', 'seller_residency': 'nri'}, {'up_authority_surcharge': True},
])
def test_model_rejects_invalid_inputs(overrides):
    with pytest.raises(ValidationError):
        inputs(**overrides)
