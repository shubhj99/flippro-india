from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from backend.database import DB
from backend.models import Deal, MicroMarket
from backend.routers.common import Cursor, PageSize, wire
from backend.schemas import City, PILOT_CITIES
from backend.services.deal_state import active_deals
from backend.services.pilot import rank_candidate

router = APIRouter(prefix='/api/pilot', tags=['Delhi–Gurgaon pilot'])


@router.get('')
def pilot_candidates(db: DB, city: City | None = None, offset: Cursor = 0, limit: PageSize = 50):
    if city is not None and city not in PILOT_CITIES:
        raise HTTPException(422, 'The pilot covers Delhi and Gurugram.')
    cities = (city,) if city else PILOT_CITIES
    deals = db.scalars(select(Deal).join(Deal.market).where(MicroMarket.city.in_(cities), active_deals()))
    candidates = [rank_candidate(deal) for deal in deals]
    candidates.sort(key=lambda row: (-row['score'], -row['stress_margin'], row['id']))
    return wire({
        'items': candidates[offset:offset + limit],
        'next_offset': offset + limit if len(candidates) > offset + limit else None,
    })
