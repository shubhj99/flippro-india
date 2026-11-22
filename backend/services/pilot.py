from decimal import Decimal as D

from backend.pilot_data import CITY_CENTRES, MARKET_CENTRES
from backend.schemas import Construction, UnderwritingInput, public_reference_url
from backend.services.deal_state import provenance, terms_basis
from backend.services.scoring import score
from backend.services.underwriting import PLANNING_NOTICE, calculate, downside_case, ratio


def reference_data(reference):
    if reference is None:
        return None
    return {
        'thesis': reference.thesis, 'diligence': reference.diligence,
        'source_title': reference.source_title,
        'source_url': reference.source_url if public_reference_url(reference.source_url) else None,
        'entry_basis': reference.entry_basis,
    }


def _points(value, target, weight):
    if value is None:
        return 0
    return round(max(D(0), min(D(1), value / target)) * weight)


def rank_candidate(deal):
    terms = UnderwritingInput.model_validate(deal.terms)
    model = calculate(terms, include_cliff=False)
    stress = downside_case(terms, model['purchase_cost'])
    comps = score(deal, terms)
    comp_count = comps['recent_comp_count']
    margin = ratio(model['post_tax_net_profit'], model['purchase_cost'])
    stressed_margin = stress['net_margin']
    gap = comps['discount_to_benchmark'] if comp_count else None
    ready = terms.construction_status == Construction.ready

    components = {
        'net_margin': _points(margin, D('.12'), 35),
        'downside': _points(stressed_margin, D('.08'), 25),
        'entry_discount': _points(gap, D('.15'), 25),
        'possession': 10 if ready else 0,
        'comparable_depth': min(comp_count, 5),
    }
    basis = {'sample': 'Sample data', 'pilot': 'Published reference'}.get(deal.source, 'User entry')
    if stress['post_tax_net_profit'] < 0:
        signal = 'Downside loss'
    elif not comp_count:
        signal = 'Comps needed'
    elif not ready or model['sec_50c_alert']:
        signal = 'Diligence needed'
    else:
        signal = 'Holds in stress case'

    flags = []
    if not comp_count:
        flags.append('Add recent same-project transactions to establish an entry discount.')
    elif deal.source == 'sample':
        flags.append('The comparable sales in this sample are fictional.')
    else:
        flags.append('Reconcile the entered comparable sales with transaction documents.')
    if not ready:
        flags.append('Confirm occupancy, possession and transfer terms. The model includes construction-stage costs.')
    if model['sec_50c_alert']:
        flags.append('The price triggers the model’s circle-value alert. Verify the applicable assessment.')

    market = deal.market
    point = MARKET_CENTRES.get((market.city, market.name))
    latitude, longitude = point or CITY_CENTRES[market.city]
    return {
        'id': deal.id, 'name': deal.name, 'city': market.city, 'market': market.name, 'market_id': market.id,
        'asset_type': deal.asset_type, 'source': deal.source, 'basis': basis,
        'provenance': provenance(deal.source), 'terms_basis': terms_basis(deal),
        'evidence_status': 'sample' if deal.source == 'sample' else 'entered_comps' if comp_count else 'needs_comps',
        'planning_notice': PLANNING_NOTICE,
        'location': {'latitude': latitude, 'longitude': longitude,
                     'precision': 'micromarket' if point else 'city'},
        'score': sum(components.values()), 'components': components, 'signal': signal,
        'entry': terms.agreement_price, 'exit_price': terms.exit_price, 'holding_months': terms.holding_months,
        'area_sqft': terms.area_sqft, 'after_cost_profit': model['post_tax_net_profit'],
        'net_margin': margin, 'irr': model['annualized_equity_irr'], 'stress_change': stress['exit_reduction'],
        'stress_exit_price': stress['exit_price'],
        'stress_profit': stress['post_tax_net_profit'], 'stress_margin': stressed_margin,
        'ready_assumption': ready, 'entry_discount': gap, 'comp_count': comp_count,
        'flags': flags, 'reference': reference_data(deal.pilot_reference),
    }
