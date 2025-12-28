from fastapi import APIRouter

router = APIRouter()


@router.get("/health", summary="Healthcheck de l'API")
def healthcheck():
    return {"status": "ok"}