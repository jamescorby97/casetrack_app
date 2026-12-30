"""UK dates from UTC times."""

from datetime import UTC, date, datetime

import pytest

from app.core.clock import uk_date


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        # Summer (BST, UTC+1): 23:30 UTC is already the next day in the UK.
        (datetime(2027, 6, 1, 23, 30, tzinfo=UTC), date(2027, 6, 2)),
        (datetime(2027, 6, 1, 22, 59, tzinfo=UTC), date(2027, 6, 1)),
        # Winter (GMT, UTC+0): the same as UTC.
        (datetime(2027, 1, 4, 23, 59, tzinfo=UTC), date(2027, 1, 4)),
        (datetime(2027, 1, 5, 0, 0, tzinfo=UTC), date(2027, 1, 5)),
    ],
)
def test_uk_date(utc: datetime, expected: date) -> None:
    assert uk_date(utc) == expected
