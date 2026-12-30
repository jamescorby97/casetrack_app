"""The current time, as a FastAPI dependency.

Service functions take `now` as an argument instead of reading the clock, so
tests can pass any time they like. Routes get it from `Now`, and API tests can
swap the clock with `app.dependency_overrides[utcnow]` - no mocking needed.
"""

from datetime import UTC, date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends


def utcnow() -> datetime:
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(utcnow)]

# We store UTC but advisers work on UK dates (see CLAUDE.md).
UK = ZoneInfo("Europe/London")


def uk_date(now: datetime) -> date:
    """The date in the UK at this moment, e.g. 00:30 on 1 June BST is 1 June,
    even though it's still 31 May in UTC."""
    return now.astimezone(UK).date()
