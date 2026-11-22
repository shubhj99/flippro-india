from decimal import Decimal as D, ROUND_HALF_UP

from backend.schemas import EconomicsInput
from backend.services.underwriting import money, ratio


def simulate(inputs: EconomicsInput):
    rows = []
    for year in range(1, 6):
        elapsed = year - 1
        total = int((D(inputs.annual_transactions) * (1 + inputs.annual_growth) ** elapsed).to_integral_value(rounding=ROUND_HALF_UP))
        b2b = int((total * inputs.b2b_share).to_integral_value(rounding=ROUND_HALF_UP))
        b2c = total - b2b
        b2b_revenue = money(b2b * inputs.average_deal_value * inputs.b2b_take_rate)
        b2c_revenue = money(b2c * inputs.average_deal_value * inputs.b2c_take_rate)
        revenue = b2b_revenue + b2c_revenue
        gmv = money(total * inputs.average_deal_value)
        cost_multiplier = (1 + inputs.annual_cost_growth) ** elapsed
        fixed = money(inputs.annual_fixed_cost * cost_multiplier)
        variable = money(total * inputs.cost_per_deal * cost_multiplier)
        contribution = revenue - variable
        ebitda = contribution - fixed
        rows.append({'year': year, 'transactions': total, 'b2b_transactions': b2b, 'b2c_transactions': b2c,
                     'gmv': gmv, 'b2b_revenue': b2b_revenue, 'b2c_revenue': b2c_revenue, 'revenue': revenue,
                     'effective_take_rate': ratio(revenue, gmv), 'fixed_cost': fixed,
                     'variable_cost': variable, 'contribution': contribution, 'ebitda': ebitda,
                     'ebitda_margin': ratio(ebitda, revenue)})
    return {'assumptions': inputs.model_dump(mode='json'), 'years': rows,
            'break_even_year': next((row['year'] for row in rows if row['ebitda'] >= 0), None),
            'cumulative_ebitda': sum(row['ebitda'] for row in rows)}
