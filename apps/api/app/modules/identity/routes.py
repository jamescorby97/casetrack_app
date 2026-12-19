"""HTTP endpoints for the identity module. Thin: parse, call the service, return."""

from fastapi import APIRouter, status

from app.core.database import DbSession
from app.modules.identity import service
from app.modules.identity.schemas import SignupRequest, SignupResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, db: DbSession) -> SignupResponse:
    if body.invite_code is not None:
        adviser = service.sign_up_with_invite(
            db,
            invite_code=body.invite_code,
            email=body.email,
            full_name=body.full_name,
            password=body.password,
        )
    else:
        assert body.firm_name is not None  # guaranteed by SignupRequest
        adviser = service.sign_up_new_firm(
            db,
            firm_name=body.firm_name,
            email=body.email,
            full_name=body.full_name,
            password=body.password,
        )
    return SignupResponse.from_adviser(adviser)
