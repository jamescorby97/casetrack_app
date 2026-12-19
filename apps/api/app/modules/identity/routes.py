"""HTTP endpoints for the identity module. Thin: parse, call the service, return."""

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import JSONResponse

from app.core.clock import Now
from app.core.config import get_settings
from app.core.database import DbSession
from app.modules.identity import service
from app.modules.identity.dependencies import SESSION_COOKIE, CurrentAdviser
from app.modules.identity.schemas import (
    LoginRequest,
    LoginResponse,
    MeResponse,
    SignupRequest,
    SignupResponse,
)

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


@router.post("/login", response_model=LoginResponse)
def login(
    body: LoginRequest, db: DbSession, now: Now, response: Response
) -> LoginResponse | JSONResponse:
    outcome = service.log_in(db, email=body.email, password=body.password, now=now)
    if isinstance(outcome, service.LoginFailed):
        # Returned rather than raised, so the failed-attempt count is committed.
        return JSONResponse(
            status_code=outcome.status_code, content={"detail": outcome.message}
        )

    response.set_cookie(
        key=SESSION_COOKIE,
        value=outcome.token,
        max_age=int(service.SESSION_MAX_LENGTH.total_seconds()),
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        path="/",
    )
    return LoginResponse(
        adviser_id=outcome.adviser.id,
        full_name=outcome.adviser.full_name,
        two_factor=outcome.two_factor,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DbSession, now: Now, response: Response) -> None:
    # Works even if not logged in, so the frontend can always call it safely.
    if token := request.cookies.get(SESSION_COOKIE):
        service.log_out(db, token=token, now=now)
    response.delete_cookie(
        key=SESSION_COOKIE,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        path="/",
    )


@router.get("/me")
def me(user: CurrentAdviser, db: DbSession) -> MeResponse:
    return MeResponse.from_adviser(service.get_adviser(db, user.adviser_id))
