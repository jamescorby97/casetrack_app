from fastapi import FastAPI

from app.core.errors import add_error_handlers
from app.modules.cases.routes import router as cases_router
from app.modules.clients.routes import router as clients_router
from app.modules.identity.routes import firm_router
from app.modules.identity.routes import router as identity_router

app = FastAPI(title="Casetrack API")
add_error_handlers(app)
app.include_router(identity_router)
app.include_router(firm_router)
app.include_router(clients_router)
app.include_router(cases_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
