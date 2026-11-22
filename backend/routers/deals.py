from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from backend.database import DB
from backend.models import Deal, DealComp, DealLifecycle, MicroMarket, PilotReference, utc_now
from backend.routers.common import Cursor, PageSize, get_or_404, market_data, page, utc_iso, wire
from backend.schemas import Asset, City, DealCreate, DealUpdate, UnderwritingInput
from backend.services.deal_state import (
    active_deals, deal_identity, deal_revision, is_archived, name_conflict, normal_name, provenance, terms_basis, touch,
)
from backend.services.pilot import reference_data
from backend.services.scoring import score
from backend.services.underwriting import calculate, money

router = APIRouter(prefix='/api/deals', tags=['deals'])
ObjectId = Annotated[int, Path(ge=1, le=2_147_483_647)]


def deal_data(deal, *, detail=False):
    terms = UnderwritingInput.model_validate(deal.terms)
    model = calculate(terms, include_cliff=False)
    data = {
        'id': deal.id, 'name': deal.name, 'market': market_data(deal.market), 'asset_type': deal.asset_type,
        'terms': deal.terms, 'source': deal.source, 'score': score(deal, terms), 'rera_number': deal.rera_number,
        'rera_audit': deal.rera_audit, 'comp_count': len(deal.comps),
        'indicative_irr': model['annualized_equity_irr'], 'indicative_net_yield': model['lrd']['net_rental_yield'],
        'revision': deal_revision(deal), 'archived': is_archived(deal), 'provenance': provenance(deal.source),
        'terms_basis': terms_basis(deal),
    }
    if detail:
        data['pilot_reference'] = reference_data(deal.pilot_reference)
        data['comps'] = [{'id': comp.id, 'name': comp.name, 'area_sqft': comp.area_sqft, 'sale_price': str(comp.sale_price),
                          'price_sqft': money(Decimal(comp.sale_price) / comp.area_sqft), 'months_ago': comp.months_ago,
                          'recent': comp.months_ago <= 12, 'provenance': 'sample' if deal.source == 'sample' else 'user_entered'}
                         for comp in deal.comps]
    return data


@router.get('')
def list_deals(db: DB, city: City | None = None, asset_type: Asset | None = None, after: Cursor = 0,
               limit: PageSize = 50, include_archived: bool = False):
    statement = select(Deal).where(Deal.id > after)
    if not include_archived:
        statement = statement.where(active_deals())
    if city:
        statement = statement.join(Deal.market).where(MicroMarket.city == city)
    if asset_type:
        statement = statement.where(Deal.asset_type == asset_type)
    rows, next_cursor = page(db.scalars(statement.order_by(Deal.id).limit(limit + 1)).all(), limit)
    return wire({'items': [deal_data(deal) for deal in rows], 'next_after': next_cursor})


@router.get('/{deal_id}')
def get_deal(deal_id: ObjectId, db: DB):
    return wire(deal_data(get_or_404(db, Deal, deal_id, 'Deal'), detail=True))


def _check_comp_set(values):
    keys = {(normal_name(comp.name), comp.area_sqft, comp.sale_price, comp.months_ago) for comp in values}
    if len(keys) != len(values):
        raise HTTPException(422, 'Remove duplicate comparable sales.')


def _commit_deal(db, market_id, name, *, own_id=None):
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise HTTPException(409, 'This deal changed. Reopen the dossier and retry.') from None
    except IntegrityError:
        db.rollback()
        if name_conflict(db, market_id, name, own_id):
            raise HTTPException(409, 'A deal with this name already exists in this micromarket.') from None
        if own_id is not None and db.get(DealLifecycle, own_id) is not None:
            raise HTTPException(409, 'This deal changed. Reopen the dossier and retry.') from None
        raise


@router.post('', status_code=201)
def create_deal(payload: DealCreate, db: DB):
    market = get_or_404(db, MicroMarket, payload.micromarket_id, 'Micromarket')
    if market.city != payload.terms.city:
        raise HTTPException(422, 'The underwriting city must match the chosen micromarket.')
    if name_conflict(db, market.id, payload.name):
        raise HTTPException(409, 'A deal with this name already exists in this micromarket.')
    _check_comp_set(payload.comps)
    deal = Deal(name=payload.name, market=market, asset_type=payload.asset_type,
                terms=payload.terms.model_dump(mode='json'), rera_number=payload.rera_number,
                lifecycle=DealLifecycle(identity=deal_identity(market.id, payload.name), revision=1),
                comps=[DealComp(**comp.model_dump()) for comp in payload.comps])
    if evidence := payload.pilot_evidence:
        deal.pilot_reference = PilotReference(
            thesis=evidence.thesis, diligence=evidence.diligence,
            source_url=str(evidence.source_url) if evidence.source_url else None,
            source_title='User-supplied reference' if evidence.source_url else None,
            entry_basis='User-entered underwriting assumptions.',
        )
    db.add(deal)
    _commit_deal(db, market.id, payload.name)
    return wire(deal_data(deal, detail=True))


@router.patch('/{deal_id}')
def update_deal(deal_id: ObjectId, payload: DealUpdate, db: DB):
    deal = get_or_404(db, Deal, deal_id, 'Deal')
    if is_archived(deal) or payload.revision != deal_revision(deal):
        raise HTTPException(409, 'This deal is archived or changed. Reopen the dossier and retry.')
    if payload.terms and payload.terms.city != deal.market.city:
        raise HTTPException(422, 'The underwriting city must match the chosen micromarket.')
    renamed = payload.name is not None and normal_name(payload.name) != normal_name(deal.name)
    if renamed and name_conflict(db, deal.micromarket_id, payload.name, deal.id):
        raise HTTPException(409, 'A deal with this name already exists in this micromarket.')
    changes = {comp.id: comp for comp in payload.comps or [] if comp.id is not None}
    if payload.comps and deal.source == 'sample':
        raise HTTPException(422, 'Keep sample comparables intact. Enter comparable evidence on a published reference or a user deal.')
    if changes.keys() - {comp.id for comp in deal.comps}:
        raise HTTPException(422, 'A comparable does not belong to this deal.')
    changes = {comp.id: changes[comp.id] for comp in deal.comps if comp.id in changes and any(
        getattr(comp, field) != getattr(changes[comp.id], field) for field in ('name', 'area_sqft', 'sale_price', 'months_ago'))}
    new_comps = [comp for comp in payload.comps or [] if comp.id is None]
    if new_comps or changes:
        _check_comp_set([changes.get(comp.id, comp) for comp in deal.comps] + new_comps)
    terms_changed = payload.terms is not None and payload.terms != UnderwritingInput.model_validate(deal.terms)
    name_changed = payload.name is not None and payload.name != deal.name
    if not (name_changed or terms_changed or changes or new_comps):
        return wire(deal_data(deal, detail=True))
    if name_changed:
        deal.name = payload.name
    if terms_changed:
        deal.terms = payload.terms.model_dump(mode='json')
    for comp in deal.comps:
        if change := changes.get(comp.id):
            for field, value in change.model_dump(exclude={'id'}).items():
                setattr(comp, field, value)
    deal.comps.extend(DealComp(**comp.model_dump(exclude={'id'})) for comp in new_comps)
    state = touch(deal, rename=renamed)
    if terms_changed:
        state.terms_edited = True
    _commit_deal(db, deal.micromarket_id, deal.name, own_id=deal.id)
    return wire(deal_data(deal, detail=True))


def _set_archive(deal_id, db, archived):
    deal = get_or_404(db, Deal, deal_id, 'Deal')
    if is_archived(deal) != archived:
        touch(deal).archived_at = utc_now() if archived else None
        _commit_deal(db, deal.micromarket_id, deal.name, own_id=deal.id)
    return {'id': deal.id, 'archived': is_archived(deal), 'revision': deal_revision(deal),
            'archived_at': utc_iso(deal.lifecycle.archived_at) if is_archived(deal) else None}


@router.delete('/{deal_id}')
def archive_deal(deal_id: ObjectId, db: DB):
    return _set_archive(deal_id, db, True)


@router.post('/{deal_id}/restore')
def restore_deal(deal_id: ObjectId, db: DB):
    return _set_archive(deal_id, db, False)


@router.post('/{deal_id}/verify-rera')
def verify_rera(deal_id: ObjectId, db: DB, request: Request):
    deal = get_or_404(db, Deal, deal_id, 'Deal')
    audit = request.app.state.registry.verify(City(deal.market.city), deal.rera_number)
    deal.rera_audit = audit.as_dict()
    db.commit()
    return deal.rera_audit
