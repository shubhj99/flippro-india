from fastapi import APIRouter
from sqlalchemy import select

from backend.database import DB
from backend.models import Deal, MicroMarket
from backend.routers.common import Cursor, PageSize, market_data, page, wire
from backend.routers.deals import deal_data
from backend.schemas import City, Persona, UnderwritingInput
from backend.services.deal_state import active_deals
from backend.services.scoring import fit, score

router = APIRouter(prefix='/api', tags=['market intelligence'])


@router.get('/matches')
def get_matches(db: DB, persona: Persona = Persona.value, city: City | None = None, offset: Cursor = 0, limit: PageSize = 50):
    query = select(Deal).where(active_deals())
    if city:
        query = query.join(Deal.market).where(MicroMarket.city == city)
    ranked = []
    for deal in db.scalars(query):
        terms = UnderwritingInput.model_validate(deal.terms)
        match = fit(deal, terms, score(deal, terms), persona)
        ranked.append((match, deal))
    ranked.sort(key=lambda row: (-row[0]['match_score'], row[1].id))
    return wire({'items': [match | {'deal': deal_data(deal)} for match, deal in ranked[offset:offset + limit]],
                 'next_offset': offset + limit if len(ranked) > offset + limit else None})


@router.get('/micromarkets')
def get_markets(db: DB, city: City | None = None, after: Cursor = 0, limit: PageSize = 50):
    query = select(MicroMarket).where(MicroMarket.id > after)
    if city:
        query = query.where(MicroMarket.city == city)
    rows, next_cursor = page(db.scalars(query.order_by(MicroMarket.id).limit(limit + 1)).all(), limit)
    return {'items': list(map(market_data, rows)), 'next_after': next_cursor}
