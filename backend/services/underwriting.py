from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from math import exp, isfinite, log1p

from backend.schemas import Buyer, City, Construction, Residency, UnderwritingInput

D = Decimal
ZERO = D(0)
ONE = D(1)
LAKH = D(100_000)
MODEL_VERSION = 'flippro-brief-2026.2'
STRESS_CHANGE = D('.05')
PLANNING_NOTICE = 'Planning assumptions. Confirm applicable taxes, fees, title and evidence for the specific transaction.'

# Rates are the brief's planning assumptions, with city explicitly resolved.
# Columns are male, female, joint, corporate, and registration (percent).
CITY_RATES = {
    City.mumbai: ('MH', 6, 5, 6, 6, 1),
    City.pune: ('MH', 7, 6, 7, 7, 1),
    City.thane: ('MH', 7, 6, 7, 7, 1),
    City.bengaluru: ('KA', 5, 5, 5, 5, 2),
    City.delhi: ('DL', 6, 4, 5, 7, 1),
    City.gurugram: ('HR', 7, 5, 6, 7, 0),
    City.noida: ('UP', 7, 7, '6.5', 7, 1),
    City.lucknow: ('UP', 7, 7, '6.5', 7, 1),
    City.hyderabad: ('TS', 4, 4, 4, 4, '.5'),
    City.ahmedabad: ('GJ', '4.9', '3.9', '4.9', '4.9', 1),
    City.surat: ('GJ', '4.9', '3.9', '4.9', '4.9', 1),
    City.jaipur: ('RJ', 6, 5, 6, 6, 1),
    City.chennai: ('TN', 7, 7, 7, 7, 4),
    City.kochi: ('KL', 8, 8, 8, 8, 2),
    City.chandigarh: ('CH', 7, 5, 6, 7, 1),
    City.mohali: ('PB', 7, 5, 6, 7, 1),
}

HARYANA_FEES = (
    (50_000, 100), (100_000, 500), (500_000, 1_000), (1_000_000, 5_000),
    (2_000_000, 10_000), (2_500_000, 12_500), (3_000_000, 15_000),
    (4_000_000, 20_000), (5_000_000, 25_000), (6_000_000, 30_000),
    (7_000_000, 35_000), (8_000_000, 40_000), (9_000_000, 45_000),
)


def money(value):
    return D(value).quantize(D('.01'), rounding=ROUND_HALF_UP)


def ratio(numerator, denominator):
    return (numerator / denominator).quantize(D('.000001'), rounding=ROUND_HALF_UP) if denominator else None


def duties(inputs: UnderwritingInput):
    value = max(inputs.agreement_price, inputs.circle_rate_value)
    state, male, female, joint, corporate, registration_pct = CITY_RATES[inputs.city]
    rate = {Buyer.male: male, Buyer.female: female, Buyer.joint: joint, Buyer.corporate: corporate}[inputs.buyer_profile]
    rate = D(rate) / 100
    metro_rate = D('.01') if inputs.city == City.mumbai else ZERO
    corporate_rate = D('.01') if inputs.city == City.delhi and inputs.buyer_profile == Buyer.corporate else ZERO
    rate -= metro_rate + corporate_rate
    if state == 'KA':
        rate = D('.02') if value <= 20 * LAKH else D('.03') if value <= 45 * LAKH else D('.05')

    metro_cess = money(value * metro_rate)
    corporate_surcharge = money(value * corporate_rate)
    base = money(value * (rate + metro_rate + corporate_rate)) - metro_cess - corporate_surcharge
    cess = money(base * {'KA': D('.10'), 'RJ': D('.20')}.get(state, ZERO))
    surcharge = money(base * D('.02')) if state == 'KA' else ZERO
    authority = money(value * D('.02')) if state == 'UP' and inputs.up_authority_surcharge else ZERO
    concession = money(min(value * D('.01'), LAKH)) if state == 'UP' and inputs.buyer_profile == Buyer.female else ZERO
    transfer = money(value * D('.015')) if state == 'TS' else ZERO
    registration = money(value * D(registration_pct) / 100)
    if state == 'MH':
        registration = min(registration, D(30_000))
    elif state == 'HR':
        registration = D(next((fee for ceiling, fee in HARYANA_FEES if value <= ceiling), 50_000))
    elif state == 'GJ' and inputs.buyer_profile == Buyer.female:
        registration = ZERO

    stamp = base + cess + surcharge + metro_cess + corporate_surcharge + authority - concession
    return {
        'state': state, 'assessable_value': value, 'base_stamp_rate': rate,
        'base_stamp_duty': base, 'cess_on_stamp_duty': cess, 'surcharge_on_stamp_duty': surcharge,
        'metro_cess': metro_cess, 'corporate_surcharge': corporate_surcharge,
        'authority_surcharge': authority, 'stamp_concession': concession, 'stamp_duty': stamp,
        'transfer_duty': transfer, 'registration': registration,
        'total_duties': stamp + transfer + registration,
    }


def annualized_irr(cash_flows):
    """Solve for an annual effective rate using monthly discount periods."""
    values = [float(value) for value in cash_flows]
    if len(values) < 2 or values[0] >= 0 or not all(map(isfinite, values)):
        return None
    nonzero = [value for value in values if value]
    if sum((left > 0) != (right > 0) for left, right in zip(nonzero, nonzero[1:])) != 1:
        return None
    scale = max(map(abs, values))
    values = [value / scale for value in values]

    def evaluate(rate):
        factor = exp(-log1p(rate) / 12)
        npv = 0.0
        derivative = 0.0
        discount = 1.0
        for month, cash in enumerate(values):
            term = cash * discount
            npv += term
            derivative -= month * term
            discount *= factor
        return npv, derivative / (12 * (1 + rate))

    lower, upper = -.95, 10.0
    f_lower, slope_lower = evaluate(lower)
    f_upper, slope_upper = evaluate(upper)
    tolerance = 1e-7
    if abs(f_lower) <= abs(slope_lower) * tolerance:
        return lower
    if abs(f_upper) <= abs(slope_upper) * tolerance:
        return upper
    if (f_lower > 0) == (f_upper > 0):
        return None

    current = (lower + upper) / 2
    for _ in range(100):
        value, slope = evaluate(current)
        if value == 0 or upper - lower <= tolerance:
            return current
        if (value > 0) == (f_lower > 0):
            lower, f_lower = current, value
        else:
            upper = current
        candidate = current - .75 * value / slope if slope else current
        margin = .25 * (upper - lower)
        current = candidate if lower + margin < candidate < upper - margin else (lower + upper) / 2
    return None


def lrd(inputs, purchase_cost):
    noi = money(inputs.monthly_rent * (ONE - inputs.vacancy_pct) - inputs.monthly_maintenance)
    interest = inputs.lrd_interest_rate / 12
    months = inputs.lrd_tenor_months
    payment_factor = interest / (ONE - (ONE + interest) ** -months) if interest else ONE / months
    collateral_limit = (inputs.agreement_price * inputs.lrd_ltv_pct).quantize(D('.01'), rounding=ROUND_DOWN)
    payment_limit = (max(ZERO, noi) / inputs.lrd_min_dscr).quantize(D('.01'), rounding=ROUND_DOWN)
    income_principal = payment_limit / payment_factor if interest else payment_limit * months
    income_limit = income_principal.quantize(D('.01'), rounding=ROUND_DOWN)
    proceeds = min(collateral_limit, income_limit)
    debt_service = money(proceeds * payment_factor)
    return {
        'monthly_net_operating_income': noi,
        'annual_net_operating_income': noi * 12,
        'gross_rental_yield': ratio(inputs.monthly_rent * 12, inputs.agreement_price),
        'net_rental_yield': ratio(noi * 12, purchase_cost),
        'ltv_limit': collateral_limit, 'dscr_limit': income_limit, 'monthly_dscr_payment_limit': payment_limit,
        'indicative_lrd_proceeds': proceeds,
        'monthly_lrd_debt_service': debt_service, 'dscr': ratio(noi, debt_service),
        'annual_cash_after_debt_service': (noi - debt_service) * 12,
        'yield_on_equity_after_lrd': ratio((noi - debt_service) * 12, purchase_cost - proceeds),
    }


def calculate(inputs: UnderwritingInput, *, include_cliff=True):
    price, sale = inputs.agreement_price, inputs.exit_price
    duty = duties(inputs)
    under_construction = inputs.construction_status == Construction.under_construction
    gst = money(price * D('.05')) if under_construction else ZERO
    transfer_fee = money(inputs.area_sqft * inputs.builder_transfer_fee_per_sqft) if under_construction else ZERO
    buy_fee = money(price * inputs.buy_brokerage_pct)
    sell_fee = money(sale * inputs.sell_brokerage_pct)
    purchase_cost = price + duty['total_duties'] + gst + transfer_fee + buy_fee + inputs.capital_renovation_cost
    basis = price + duty['stamp_duty'] + duty['registration'] + buy_fee + sell_fee + inputs.capital_renovation_cost
    gain = sale - basis
    long_term = inputs.holding_months >= 24
    tax_rate = (D('.125') if long_term else inputs.marginal_tax_rate) * D('1.04')
    tax = money(max(ZERO, gain) * tax_rate)

    loan = money(price * inputs.ltv_pct)
    interest = money(loan * inputs.annual_interest_rate / 12)
    rent_received = money(inputs.monthly_rent * (ONE - inputs.vacancy_pct))
    carry = rent_received - interest - inputs.monthly_maintenance
    initial_equity = purchase_cost - loan
    exit_proceeds = sale - loan - sell_fee - tax
    months = inputs.holding_months
    carry_months = months - 1
    cash_flows = [-initial_equity] + [carry] * carry_months + [exit_proceeds]
    profit = sum(cash_flows, ZERO)

    threshold = inputs.circle_rate_value * D('.90')
    circle_alert = price < threshold
    buyer_check = (inputs.circle_rate_value - price) > max(D(50_000), price * D('.10'))
    seller_check = inputs.circle_rate_value > price * D('1.10')
    warnings = []
    if circle_alert:
        warnings.append('Modeled circle-rate alert: buyer deemed-income exposure under legacy Section 56(2)(x) and seller capital-gain exposure under legacy Section 50C. Confirm the transaction-specific thresholds before closing.')
    if buyer_check != circle_alert or seller_check != circle_alert:
        warnings.append('The statutory screening comparisons and the brief’s 90% threshold produce different flags for this transaction.')

    if inputs.seller_residency == Residency.nri:
        tds_rate = inputs.nri_tds_rate if inputs.lower_deduction_rate is None else inputs.lower_deduction_rate
        tds_section = '195 (legacy) / confirm Section 393(2) applicability'
        warnings.append('Critical escrow action: confirm the NRI withholding rate, surcharge, filing route and any lower deduction certificate before releasing funds. The gross-price rate is a planning estimate.')
    else:
        tds_rate = D('.01') if price >= 50 * LAKH else ZERO
        tds_section = '194-IA (legacy) / Section 393(1), Form 141 Schedule B'
        if price < duty['assessable_value'] and duty['assessable_value'] >= 50 * LAKH:
            warnings.append('Resident withholding guidance uses the higher of consideration and stamp valuation. The brief uses agreement price only.')
    tds = money(price * tds_rate)
    reference_tds = None
    if inputs.seller_residency == Residency.resident:
        reference_tds = money(duty['assessable_value'] * D('.01')) if duty['assessable_value'] >= 50 * LAKH else ZERO

    result = {
        'model_version': MODEL_VERSION, 'planning_notice': PLANNING_NOTICE,
        'duties': duty, 'gst': gst, 'builder_transfer_fee': transfer_fee,
        'buy_brokerage': buy_fee, 'sell_brokerage': sell_fee, 'renovation_cost': inputs.capital_renovation_cost,
        'purchase_cost': purchase_cost, 'purchase_equity': initial_equity, 'loan_principal': loan,
        'monthly_interest': interest, 'total_interest_carry': interest * carry_months,
        'monthly_maintenance': inputs.monthly_maintenance, 'monthly_rent_received': rent_received,
        'monthly_net_cash_flow': carry, 'exit_proceeds_after_tax_and_debt': exit_proceeds,
        'allowable_cost_basis': basis, 'taxable_capital_gain': max(ZERO, gain), 'capital_gain': gain,
        'capital_gains_regime': 'LTCG' if long_term else 'STCG', 'capital_gains_tax_rate': tax_rate,
        'capital_gains_tax': tax, 'sec_50c_alert': circle_alert, 'safe_harbor_threshold': threshold,
        'phantom_taxable_differential': inputs.circle_rate_value - price if circle_alert else ZERO,
        'circle_rate_reference': {'seller_screening_alert': seller_check, 'buyer_screening_alert': buyer_check},
        'tds': {'section': tds_section, 'rate': tds_rate, 'withholding': tds, 'seller_payout': price - tds,
                'additional_buyer_cost': ZERO, 'resident_higher_value_estimate': reference_tds},
        'cash_flows': cash_flows, 'post_tax_net_profit': profit,
        'annualized_equity_irr': annualized_irr(cash_flows), 'equity_multiple': ratio(initial_equity + profit, initial_equity),
        'lrd': lrd(inputs, purchase_cost), 'warnings': warnings, 'ltcg_cliff': None,
    }
    if include_cliff and 18 <= months < 24:
        at_cliff = calculate(inputs.model_copy(update={'holding_months': 24}), include_cliff=False)
        result['ltcg_cliff'] = {
            'label': '24-Month LTCG Cliff Optimizer', 'target_month': 24,
            'post_tax_net_profit_at_24': at_cliff['post_tax_net_profit'],
            'post_tax_profit_change': at_cliff['post_tax_net_profit'] - profit,
            'tax_savings': tax - at_cliff['capital_gains_tax'], 'extra_months': 24 - months,
        }
    return result


def reprice_exit(inputs, change, *, months=None):
    sale = max(D('.01'), money(inputs.exit_price * (ONE + change)))
    terms = inputs.model_copy(update={'exit_price': sale, 'holding_months': months or inputs.holding_months})
    return sale, calculate(terms, include_cliff=False)


def downside_case(inputs, purchase_cost):
    sale, result = reprice_exit(inputs, -STRESS_CHANGE)
    profit = result['post_tax_net_profit']
    return {'exit_price': sale, 'exit_reduction': STRESS_CHANGE, 'post_tax_net_profit': profit,
            'net_margin': ratio(profit, purchase_cost), 'capital_gains_tax': result['capital_gains_tax'],
            'annualized_equity_irr': result['annualized_equity_irr']}


def calculate_with_downside(inputs):
    base = calculate(inputs)
    return {**base, 'downside': downside_case(inputs, base['purchase_cost'])}


def sensitivity(inputs: UnderwritingInput):
    exit_changes = [D('-.10'), D('-.05'), ZERO, D('.05'), D('.10')]
    offsets = [-6, -3, 0, 3, 6]
    rows = []
    for offset in offsets:
        months = inputs.holding_months + offset
        cases = []
        for change in exit_changes:
            if not 1 <= months <= 120:
                cases.append(None)
                continue
            sale, result = reprice_exit(inputs, change, months=months)
            cases.append({'exit_price': sale, 'annualized_equity_irr': result['annualized_equity_irr'],
                          'post_tax_net_profit': result['post_tax_net_profit'], 'capital_gains_regime': result['capital_gains_regime']})
        rows.append({'holding_months': months, 'month_offset': offset, 'cases': cases})
    return {'exit_price_changes': exit_changes, 'rows': rows}
