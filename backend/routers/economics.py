from typing import Annotated

from fastapi import APIRouter, Query

from backend.routers.common import wire
from backend.schemas import EconomicsInput
from backend.services.economics import simulate

router = APIRouter(prefix='/api/economics', tags=['platform economics'])


@router.get('/simulate')
def run_simulation(inputs: Annotated[EconomicsInput, Query()]):
    return wire(simulate(inputs))
