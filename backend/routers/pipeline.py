from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, raiseload

from backend.database import DB
from backend.models import Deal, PartnerVendor, PipelineItem
from backend.routers.common import Cursor, PageSize, get_or_404, page, utc_iso
from backend.routers.deals import ObjectId
from backend.schemas import City, PartnerCategory, PipelineCreate, PipelineUpdate, Stage
from backend.services.deal_state import is_archived

router = APIRouter(prefix='/api', tags=['deal room'])


def item_data(item):
    return {'id': item.id, 'deal_id': item.deal_id, 'deal_name': item.deal.name, 'city': item.deal.market.city,
            'stage': item.stage, 'owner': item.owner, 'next_action': item.next_action, 'updated_at': utc_iso(item.updated_at),
            'deal_archived': is_archived(item.deal)}


@router.get('/pipeline')
def get_pipeline(db: DB, stage: Stage | None = None, after: Cursor = 0, limit: PageSize = 50):
    query = select(PipelineItem).where(PipelineItem.id > after).options(joinedload(PipelineItem.deal).options(raiseload(Deal.comps)))
    if stage:
        query = query.where(PipelineItem.stage == stage)
    rows, next_cursor = page(db.scalars(query.order_by(PipelineItem.id).limit(limit + 1)).all(), limit)
    return {'items': list(map(item_data, rows)), 'next_after': next_cursor}


@router.post('/pipeline', status_code=201)
def add_pipeline(payload: PipelineCreate, db: DB):
    deal = get_or_404(db, Deal, payload.deal_id, 'Deal')
    if is_archived(deal) or payload.stage == Stage.closed:
        raise HTTPException(409, 'Start the pipeline in an open stage with an active deal.')
    item = PipelineItem(deal=deal, **payload.model_dump(exclude={'deal_id'}))
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.scalar(select(PipelineItem.id).where(PipelineItem.deal_id == deal.id)) is None:
            raise
        raise HTTPException(409, 'This deal is already in the pipeline.') from None
    return item_data(item)


@router.patch('/pipeline/{item_id}')
def update_pipeline(item_id: ObjectId, payload: PipelineUpdate, db: DB):
    item = get_or_404(db, PipelineItem, item_id, 'Pipeline item')
    if is_archived(item.deal):
        raise HTTPException(409, 'Restore the deal before changing its pipeline item.')
    if payload.stage is not None and payload.stage != item.stage:
        if item.stage == Stage.closed:
            raise HTTPException(409, 'Closed items keep their final stage.')
        if payload.stage == Stage.closed and item.stage != Stage.closing:
            raise HTTPException(409, 'Move the item to Closing before closing it.')
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    db.commit()
    return item_data(item)


@router.get('/partners')
def get_partners(db: DB, category: PartnerCategory | None = None, city: City | None = None,
                 after: Cursor = 0, limit: PageSize = 50):
    query = select(PartnerVendor).where(PartnerVendor.id > after)
    if category:
        query = query.where(PartnerVendor.category == category)
    if city:
        query = query.where(PartnerVendor.city == city)
    rows, next_cursor = page(db.scalars(query.order_by(PartnerVendor.id).limit(limit + 1)).all(), limit)
    return {'items': [{'id': row.id, 'name': row.name, 'city': row.city, 'category': row.category,
                       'specialty': row.specialty, 'source': 'sample', 'capacity_status': 'unverified'} for row in rows],
            'next_after': next_cursor}
