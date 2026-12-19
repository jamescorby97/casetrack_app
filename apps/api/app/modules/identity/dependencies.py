"""Requiring a login. This is how other modules' routes know who is asking.

    @router.get("/cases")
    def list_cases(user: CurrentAdviser, db: DbSession) -> ...:
        # user.adviser_id and user.firm_id are always set here

Any request without a valid, fully logged-in session gets a 401 before the
route runs.
"""

from typing import Annotated

from fastapi import Depends, Request

from app.core.clock import Now
from app.core.database import DbSession
from app.core.errors import Unauthorized
from app.modules.identity import service
from app.modules.identity.service import SessionContext

SESSION_COOKIE = "casetrack_session"


def require_password_login(request: Request, db: DbSession, now: Now) -> SessionContext:
    """A valid session whose password was right; 2FA may not be done yet.

    Only for the 2FA endpoints themselves. Everything else uses CurrentAdviser.
    """
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise Unauthorized("Please log in.")
    session = service.get_session(db, token=token, now=now)
    if session is None:
        raise Unauthorized("Your session has ended. Please log in again.")
    return session


PasswordLogin = Annotated[SessionContext, Depends(require_password_login)]


def require_login(session: PasswordLogin) -> SessionContext:
    """A fully logged-in session: password and 2FA both done."""
    if not session.two_factor_completed:
        raise Unauthorized("Two-factor authentication required.")
    return session


CurrentAdviser = Annotated[SessionContext, Depends(require_login)]
