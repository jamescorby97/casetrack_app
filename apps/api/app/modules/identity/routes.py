"""HTTP endpoints for the identity module. Thin: parse, call the service, return."""

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import JSONResponse

from app.core.clock import Now
from app.core.config import get_settings
from app.core.database import DbSession
from app.modules.identity import service
from app.modules.identity.dependencies import (
    SESSION_COOKIE,
    CurrentAdviser,
    PasswordLogin,
)
from app.modules.identity.schemas import (
    InviteCodeResponse,
    LoginRequest,
    LoginResponse,
    MeResponse,
    RecoveryCodesResponse,
    RecoveryCodeUsedResponse,
    SignupRequest,
    SignupResponse,
    TwoFactorCodeRequest,
    TwoFactorSetupResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])
firm_router = APIRouter(prefix="/firm", tags=["firm"])


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, db: DbSession, now: Now) -> SignupResponse:
    if body.invite_code is not None:
        adviser = service.sign_up_with_invite(
            db,
            invite_code=body.invite_code,
            email=body.email,
            full_name=body.full_name,
            password=body.password,
            now=now,
        )
    else:
        assert body.firm_name is not None  # guaranteed by SignupRequest
        adviser = service.sign_up_new_firm(
            db,
            firm_name=body.firm_name,
            email=body.email,
            full_name=body.full_name,
            password=body.password,
            now=now,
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

    _set_session_cookie(response, outcome.token)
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
    _clear_session_cookie(response)


@router.get("/me")
def me(user: CurrentAdviser, db: DbSession) -> MeResponse:
    return MeResponse.from_adviser(service.get_adviser(db, user.adviser_id))


# --- Two-factor authentication ---
# These accept a session whose password was right but 2FA isn't done yet.


@router.post("/2fa/setup")
def two_factor_setup(session: PasswordLogin, db: DbSession) -> TwoFactorSetupResponse:
    setup = service.start_two_factor_setup(db, session_id=session.session_id)
    return TwoFactorSetupResponse(setup_uri=setup.setup_uri, secret=setup.secret)


@router.post("/2fa/confirm", response_model=RecoveryCodesResponse)
def two_factor_confirm(
    body: TwoFactorCodeRequest,
    session: PasswordLogin,
    db: DbSession,
    now: Now,
    response: Response,
) -> RecoveryCodesResponse | JSONResponse:
    outcome = service.confirm_two_factor_setup(
        db, session_id=session.session_id, code=body.code, now=now
    )
    if isinstance(outcome, service.TwoFactorFailed):
        return _two_factor_failed(outcome)
    _set_session_cookie(response, outcome.new_token)
    assert outcome.recovery_codes is not None
    return RecoveryCodesResponse(recovery_codes=outcome.recovery_codes)


@router.post("/2fa/verify", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def two_factor_verify(
    body: TwoFactorCodeRequest,
    session: PasswordLogin,
    db: DbSession,
    now: Now,
    response: Response,
) -> JSONResponse | None:
    outcome = service.verify_two_factor(
        db, session_id=session.session_id, code=body.code, now=now
    )
    if isinstance(outcome, service.TwoFactorFailed):
        return _two_factor_failed(outcome)
    _set_session_cookie(response, outcome.new_token)
    return None


@router.post("/2fa/recover", response_model=RecoveryCodeUsedResponse)
def two_factor_recover(
    body: TwoFactorCodeRequest,
    session: PasswordLogin,
    db: DbSession,
    now: Now,
    response: Response,
) -> RecoveryCodeUsedResponse | JSONResponse:
    outcome = service.use_recovery_code(
        db, session_id=session.session_id, code=body.code, now=now
    )
    if isinstance(outcome, service.TwoFactorFailed):
        return _two_factor_failed(outcome)
    _set_session_cookie(response, outcome.new_token)
    assert outcome.remaining_recovery_codes is not None
    return RecoveryCodeUsedResponse(
        remaining_recovery_codes=outcome.remaining_recovery_codes
    )


# --- Firm invite ---
# Always the firm from the session: there's no firm id in the request that
# someone could change to reach another firm.


@firm_router.get("/invite")
def get_invite(user: CurrentAdviser, db: DbSession) -> InviteCodeResponse:
    return InviteCodeResponse(
        invite_code=service.get_invite_code(db, firm_id=user.firm_id)
    )


@firm_router.post("/invite/regenerate")
def regenerate_invite(
    user: CurrentAdviser, db: DbSession, now: Now
) -> InviteCodeResponse:
    return InviteCodeResponse(
        invite_code=service.regenerate_invite_code(db, firm_id=user.firm_id, now=now)
    )


# --- Helpers ---


def _two_factor_failed(outcome: service.TwoFactorFailed) -> JSONResponse:
    # Returned rather than raised, so the failed-code count is committed.
    if outcome.session_ended:
        failed = JSONResponse(status_code=401, content={"detail": outcome.message})
        _clear_session_cookie(failed)
        return failed
    return JSONResponse(status_code=400, content={"detail": outcome.message})


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=int(service.SESSION_MAX_LENGTH.total_seconds()),
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        path="/",
    )
