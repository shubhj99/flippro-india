from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from sqlalchemy import select

from backend.database import DB
from backend.models import Deal, DealComp, MicroMarket
from backend.routers.common import Cursor, PageSize, get_or_404, market_data, page, wire
from backend.schemas import Asset, City, DealCreate, UnderwritingInput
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
    }
    if detail:
        data['comps'] = [{'id': comp.id, 'name': comp.name, 'area_sqft': comp.area_sqft, 'sale_price': str(comp.sale_price),
                          'price_sqft': money(Decimal(comp.sale_price) / comp.area_sqft), 'months_ago': comp.months_ago}
                         for comp in deal.comps]
    return data


@router.get('')
def list_deals(db: DB, city: City | None = None, asset_type: Asset | None = None, after: Cursor = 0, limit: PageSize = 50):
    statement = select(Deal).where(Deal.id > after)
    if city:
        statement = statement.join(Deal.market).where(MicroMarket.city == city)
    if asset_type:
        statement = statement.where(Deal.asset_type == asset_type)
    rows, next_cursor = page(db.scalars(statement.order_by(Deal.id).limit(limit + 1)).all(), limit)
    return wire({'items': [deal_data(deal) for deal in rows], 'next_after': next_cursor})


@router.get('/{deal_id}')
def get_deal(deal_id: ObjectId, db: DB):
    return wire(deal_data(get_or_404(db, Deal, deal_id, 'Deal'), detail=True))


@router.post('', status_code=201)
def create_deal(payload: DealCreate, db: DB):
    market = get_or_404(db, MicroMarket, payload.micromarket_id, 'Micromarket')
    if market.city != payload.terms.city:
        raise HTTPException(422, 'The underwriting city must match the chosen micromarket.')
    deal = Deal(name=payload.name, market=market, asset_type=payload.asset_type,
                terms=payload.terms.model_dump(mode='json'), rera_number=payload.rera_number,
                comps=[DealComp(**comp.model_dump()) for comp in payload.comps])
    db.add(deal)
    db.commit()
    return wire(deal_data(deal, detail=True))


@router.post('/{deal_id}/verify-rera')
def verify_rera(deal_id: ObjectId, db: DB, request: Request):
    deal = get_or_404(db, Deal, deal_id, 'Deal')
    audit = request.app.state.registry.verify(City(deal.market.city), deal.rera_number)
    deal.rera_audit = audit.as_dict()
    db.commit()
    return deal.rera_audit
