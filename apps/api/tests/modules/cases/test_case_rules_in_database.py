"""The database's own rules for cases (safety nets under the service).

Alembic doesn't compare CHECK constraints, so these also catch an enum value
added in Python without a migration updating the database's allowed list.
"""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.cases.models import (
    MONEY_COLUMNS,
    Case,
    MortgageType,
    NotProceedingReason,
    Stage,
)
from tests.factories import make_adviser, make_case, make_client, make_firm


@pytest.fixture
def case(db: Session) -> Case:
    return make_case(db, make_client(db, make_adviser(db, make_firm(db))))


@pytest.mark.parametrize("stage", list(Stage))
def test_every_stage_is_allowed(db: Session, case: Case, stage: Stage) -> None:
    case.stage = stage
    db.flush()


@pytest.mark.parametrize("mortgage_type", list(MortgageType))
def test_every_mortgage_type_is_allowed(
    db: Session, case: Case, mortgage_type: MortgageType
) -> None:
    case.mortgage_type = mortgage_type
    db.flush()


@pytest.mark.parametrize("reason", list(NotProceedingReason))
def test_every_reason_is_allowed(
    db: Session, case: Case, reason: NotProceedingReason
) -> None:
    case.not_proceeding_reason = reason
    case.not_proceeding_at = case.created_at
    db.flush()


@pytest.mark.parametrize(
    ("column", "value", "constraint"),
    [
        ("stage", "approved", "ck_cases_stage_valid"),
        ("mortgage_type", "car_loan", "ck_cases_type_valid"),
        ("not_proceeding_reason", "bored", "ck_cases_reason_valid"),
        ("actual_proc_fee_pence", 100, "ck_cases_actual_fee_only_when_complete"),
        *[(c, -1, f"ck_cases_{c}_not_negative") for c in MONEY_COLUMNS],
    ],
)
def test_database_rejects_bad_values(
    db: Session,
    case: Case,
    column: str,
    value: object,
    constraint: str,
) -> None:
    if column == "actual_proc_fee_pence" and value == -1:
        case.stage = "complete"  # so only the not-negative rule applies
    if column == "not_proceeding_reason":
        case.not_proceeding_at = case.created_at
    setattr(case, column, value)

    with pytest.raises(IntegrityError, match=constraint):
        db.flush()


def test_reason_and_date_go_together(db: Session, case: Case) -> None:
    case.not_proceeding_reason = "declined"  # without not_proceeding_at

    with pytest.raises(IntegrityError, match="ck_cases_not_proceeding_complete"):
        db.flush()
