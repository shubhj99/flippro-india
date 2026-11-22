from datetime import timezone
from decimal import Decimal
from typing import Annotated

from fastapi import HTTPException, Query
from fastapi.encoders import jsonable_encoder

PageSize = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[int, Query(ge=0, le=2_147_483_647)]


def page(rows, limit):
    return rows[:limit], rows[limit - 1].id if len(rows) > limit else None


def wire(data):
    return jsonable_encoder(data, custom_encoder={Decimal: lambda value: format(value, 'f')})


def get_or_404(db, model, object_id, label):
    obj = db.get(model, object_id)
    if obj is None:
        raise HTTPException(404, f'{label} not found.')
    return obj


def utc_iso(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value.tzinfo is None else value.isoformat()


def market_data(item):
    return {'id': item.id, 'name': item.name, 'city': item.city, 'tier': item.tier,
            'median_price_sqft': item.median_price_sqft, 'liquidity_days': item.liquidity_days,
            'annual_growth_bps': item.annual_growth_bps, 'source': 'sample'}
