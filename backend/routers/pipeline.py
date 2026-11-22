from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, raiseload

from backend.database import DB
from backend.models import Deal, PartnerVendor, PipelineItem
from backend.routers.common import Cursor, PageSize, get_or_404, page, utc_iso
from backend.routers.deals import ObjectId
from backend.schemas import City, PartnerCategory, PipelineCreate, PipelineUpdate, Stage

router = APIRouter(prefix='/api', tags=['deal room'])


def item_data(item):
    return {'id': item.id, 'deal_id': item.deal_id, 'deal_name': item.deal.name, 'city': item.deal.market.city,
            'stage': item.stage, 'owner': item.owner, 'next_action': item.next_action, 'updated_at': utc_iso(item.updated_at)}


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
                       'specialty': row.specialty, 'source': 'sample'} for row in rows], 'next_after': next_cursor}
