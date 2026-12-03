from fastapi import APIRouter

from .database import postgres_status

router = APIRouter(prefix="/api/clinical", tags=["clinical"])


@router.get("/status")
def clinical_status():
    state = postgres_status()
    return {"database": "postgresql", **state}
