"""Telling Postgres which firm and adviser the current request is acting for.

Row-level security policies compare every row against these values, so once
they're set, queries can only see and change that adviser's own rows - even if
a query forgets to filter. They're transaction-local (`set_config(..., true)`):
they vanish when the request's transaction ends, so a pooled connection can't
carry one adviser's identity into the next request.

Normally only the identity module calls set_context (when it checks the
session). Background jobs and scripts must call it themselves before touching
firm data.
"""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

_SET = text(
    "SELECT set_config('app.firm_id', :firm_id, true), "
    "set_config('app.adviser_id', :adviser_id, true)"
)


def set_context(
    db: Session, *, firm_id: uuid.UUID, adviser_id: uuid.UUID | None
) -> None:
    db.execute(
        _SET,
        {
            "firm_id": str(firm_id),
            "adviser_id": str(adviser_id) if adviser_id else "",
        },
    )


def clear_context(db: Session) -> None:
    """Act for nobody: every protected table looks empty."""
    db.execute(_SET, {"firm_id": "", "adviser_id": ""})
