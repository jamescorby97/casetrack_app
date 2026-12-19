"""The current time, as a FastAPI dependency.

Service functions take `now` as an argument instead of reading the clock, so
tests can pass any time they like. Routes get it from `Now`, and API tests can
swap the clock with `app.dependency_overrides[utcnow]` - no mocking needed.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends


def utcnow() -> datetime:
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(utcnow)]
