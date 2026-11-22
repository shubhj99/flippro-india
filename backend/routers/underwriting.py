from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from backend.database import DB
from backend.models import Deal, SavedScenario, ScenarioSnapshot
from backend.routers.common import Cursor, PageSize, get_or_404, page, utc_iso, wire
from backend.schemas import ScenarioCreate, UnderwritingInput
from backend.services.deal_state import deal_revision, is_archived
from backend.services.underwriting import MODEL_VERSION, calculate_with_downside, sensitivity

router = APIRouter(prefix='/api/underwriting', tags=['underwriting'])


@router.post('/calculate')
def calculate_case(payload: UnderwritingInput):
    return wire(calculate_with_downside(payload))


@router.post('/sensitivity')
def sensitivity_cases(payload: UnderwritingInput):
    return wire(sensitivity(payload))


def scenario_data(item):
    snapshot = item.snapshot
    saved_model = snapshot.model_version if snapshot else item.result.get('model_version')
    current_revision = deal_revision(item.deal) if item.deal is not None else None
    if item.deal is None:
        deal_status = 'unlinked'
    elif is_archived(item.deal):
        deal_status = 'archived'
    elif snapshot is None or snapshot.deal_revision is None:
        deal_status = 'legacy_untracked'
    else:
        deal_status = 'changed' if snapshot.deal_revision != current_revision else 'current'
    return {'id': item.id, 'name': item.name, 'deal_id': item.deal_id, 'inputs': item.inputs,
            'result': item.result, 'created_at': utc_iso(item.created_at),
            'comparison': {'deal_status': deal_status, 'saved_deal_revision': snapshot.deal_revision if snapshot else None,
                           'current_deal_revision': current_revision, 'saved_model_version': saved_model,
                           'current_model_version': MODEL_VERSION, 'model_changed': saved_model != MODEL_VERSION}}


@router.get('/scenarios')
def get_scenarios(db: DB, after: Cursor = 0, limit: PageSize = 50):
    rows, next_cursor = page(db.scalars(select(SavedScenario).where(SavedScenario.id > after)
                                       .order_by(SavedScenario.id).limit(limit + 1)).all(), limit)
    return {'items': [scenario_data(row) for row in rows], 'next_after': next_cursor}


@router.post('/scenarios', status_code=201)
def save_scenario(payload: ScenarioCreate, db: DB):
    deal = None
    if payload.deal_id is not None:
        deal = get_or_404(db, Deal, payload.deal_id, 'Deal')
        if deal.market.city != payload.inputs.city:
            raise HTTPException(422, 'Scenario city must match its linked deal.')
        if is_archived(deal):
            raise HTTPException(409, 'Restore the deal before saving a new linked scenario.')
        if payload.deal_revision is not None and payload.deal_revision > deal_revision(deal):
            raise HTTPException(409, 'The supplied source revision is newer than the linked deal.')
    elif payload.deal_revision is not None:
        raise HTTPException(422, 'A source revision requires a linked deal.')
    scenario = SavedScenario(name=payload.name, deal=deal, inputs=payload.inputs.model_dump(mode='json'),
                             result=wire(calculate_with_downside(payload.inputs)),
                             snapshot=ScenarioSnapshot(deal_revision=payload.deal_revision, model_version=MODEL_VERSION))
    db.add(scenario)
    db.commit()
    return scenario_data(scenario)
