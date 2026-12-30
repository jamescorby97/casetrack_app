from fastapi import APIRouter, FastAPI

from app.core.errors import add_error_handlers
from app.modules.cases.routes import router as cases_router
from app.modules.clients.routes import router as clients_router
from app.modules.identity.routes import firm_router
from app.modules.identity.routes import router as identity_router

# Every endpoint lives under /api. The web app is served from the same site and
# forwards /api to us (Vite's proxy locally, Static Web Apps in Azure), so the
# session cookie works without CORS.
API_PREFIX = "/api"

api = APIRouter(prefix=API_PREFIX)
api.include_router(identity_router)
api.include_router(firm_router)
api.include_router(clients_router)
api.include_router(cases_router)


@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app = FastAPI(
    title="Casetrack API",
    openapi_url=f"{API_PREFIX}/openapi.json",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=None,
)
add_error_handlers(app)
app.include_router(api)
