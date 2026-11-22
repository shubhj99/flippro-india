from decimal import Decimal as D
from statistics import median

from backend.schemas import Asset, Construction, Persona
from backend.services.underwriting import money, ratio

WEIGHTS = {
    Persona.value: (15, 30, 15, 15, 25, 0),
    Persona.income: (15, 10, 10, 5, 5, 55),
    Persona.conservative: (35, 20, 30, 0, 5, 10),
    Persona.growth: (10, 15, 15, 40, 20, 0),
}


def bounded(value):
    return max(0, min(100, round(value)))


def score(deal, terms):
    market = deal.market
    ask_per_sqft = terms.agreement_price / terms.area_sqft
    fresh_comps = [D(comp.sale_price) / comp.area_sqft for comp in deal.comps if comp.months_ago <= 12]
    comp_median = median(fresh_comps) if fresh_comps else None
    benchmark = comp_median if comp_median is not None else D(market.median_price_sqft)
    discount = (benchmark - ask_per_sqft) / benchmark
    gross_spread = (terms.exit_price - terms.agreement_price) / terms.agreement_price
    status = (deal.rera_audit or {}).get('status', 'pending')
    rera = {'matched': 88, 'review': 50, 'not_found': 10, 'missing': 20, 'pending': 35}[status]
    comp_score = bounded(30 + min(len(fresh_comps), 5) * 8 + discount * 110) if fresh_comps else 25
    liquidity = bounded(115 - market.liquidity_days * D('.85'))
    spread = bounded(30 + gross_spread * 190)
    composite = bounded((rera * 25 + comp_score * 25 + liquidity * 25 + spread * 25) / 100)
    return {
        'composite': composite, 'rera': rera, 'comparables': comp_score, 'liquidity': liquidity, 'spread': spread,
        'ask_per_sqft': money(ask_per_sqft), 'comp_median_per_sqft': money(comp_median) if comp_median is not None else None,
        'benchmark_source': 'recent_comp_median' if fresh_comps else 'micromarket_median',
        'discount_to_benchmark': ratio(benchmark - ask_per_sqft, benchmark), 'gross_exit_spread': ratio(gross_spread, D(1)),
        'recent_comp_count': len(fresh_comps),
    }


def fit(deal, terms, scores, persona):
    growth = bounded(D(deal.market.annual_growth_bps) / 10)
    net_rent = terms.monthly_rent * (1 - terms.vacancy_pct) - terms.monthly_maintenance
    income = bounded(net_rent * 12 / terms.agreement_price * 950)
    if deal.asset_type == Asset.commercial and terms.monthly_rent:
        income = min(income + 10, 100)
    values = (scores['rera'], scores['comparables'], scores['liquidity'], growth, scores['spread'], income)
    match = bounded(sum(value * weight for value, weight in zip(values, WEIGHTS[persona])) / 100)
    if persona == Persona.conservative and terms.construction_status == Construction.under_construction:
        match = max(0, match - 14)
    drivers = dict(zip(('RERA', 'Comparables', 'Liquidity', 'Market growth', 'Exit spread', 'Rental yield'), values))
    return {'persona': persona, 'match_score': match, 'drivers': drivers}
