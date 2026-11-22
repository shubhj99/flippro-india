from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from backend.database import DB
from backend.models import Deal, SavedScenario
from backend.routers.common import Cursor, PageSize, get_or_404, page, utc_iso, wire
from backend.schemas import ScenarioCreate, UnderwritingInput
from backend.services.underwriting import calculate, sensitivity

router = APIRouter(prefix='/api/underwriting', tags=['underwriting'])


@router.post('/calculate')
def calculate_case(payload: UnderwritingInput):
    return wire(calculate(payload))


@router.post('/sensitivity')
def sensitivity_cases(payload: UnderwritingInput):
    return wire(sensitivity(payload))


def scenario_data(item):
    return {'id': item.id, 'name': item.name, 'deal_id': item.deal_id, 'inputs': item.inputs,
            'result': item.result, 'created_at': utc_iso(item.created_at)}


@router.get('/scenarios')
def get_scenarios(db: DB, after: Cursor = 0, limit: PageSize = 50):
    rows, next_cursor = page(db.scalars(select(SavedScenario).where(SavedScenario.id > after)
                                       .order_by(SavedScenario.id).limit(limit + 1)).all(), limit)
    return {'items': [scenario_data(row) for row in rows], 'next_after': next_cursor}


@router.post('/scenarios', status_code=201)
def save_scenario(payload: ScenarioCreate, db: DB):
    if payload.deal_id is not None:
        deal = get_or_404(db, Deal, payload.deal_id, 'Deal')
        if deal.market.city != payload.inputs.city:
            raise HTTPException(422, 'Scenario city must match its linked deal.')
    scenario = SavedScenario(name=payload.name, deal_id=payload.deal_id, inputs=payload.inputs.model_dump(mode='json'),
                             result=wire(calculate(payload.inputs)))
    db.add(scenario)
    db.commit()
    return scenario_data(scenario)
