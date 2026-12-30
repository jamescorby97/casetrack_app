"""Cases (one mortgage for a client) and their stage history."""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Stage(StrEnum):
    """Fixed by the platform, in order. Cases may skip or go back (see CLAUDE.md)."""

    NEW_LEAD = "new_lead"
    MEETING_COMPLETED = "meeting_completed"
    DOCS_OUTSTANDING = "docs_outstanding"
    FACT_FIND = "fact_find"
    RECOMMENDATION = "recommendation"
    APPLICATION = "application"
    OFFERED = "offered"
    COMPLETE = "complete"


class MortgageType(StrEnum):
    FTB = "ftb"  # first-time buyer
    HOME_MOVER = "home_mover"
    REMORTGAGE = "remortgage"
    FURTHER_ADVANCE = "further_advance"
    BTL_PURCHASE = "btl_purchase"  # buy-to-let
    BTL_REMORTGAGE = "btl_remortgage"


class NotProceedingReason(StrEnum):
    WITHDRAWN = "withdrawn"
    DECLINED = "declined"
    WENT_ELSEWHERE = "went_elsewhere"
    OTHER = "other"


def _one_of(column: str, values: type[StrEnum]) -> str:
    """SQL check that a column holds one of an enum's values."""
    allowed = ", ".join(f"'{v.value}'" for v in values)
    return f"{column} IN ({allowed})"


MONEY_COLUMNS = (
    "loan_amount_pence",
    "property_value_pence",
    "expected_proc_fee_pence",
    "actual_proc_fee_pence",
)


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        # The client must belong to the same adviser as the case: enforced by
        # the database, not just the service.
        ForeignKeyConstraint(
            ["client_id", "adviser_id"],
            ["clients.id", "clients.adviser_id"],
            name="fk_cases_client_same_adviser",
            ondelete="RESTRICT",
        ),
        # Lets stage_events link to a case AND its adviser together.
        UniqueConstraint("id", "adviser_id", name="uq_cases_id_adviser_id"),
        # The "needs action" list: one adviser's cases by next contact date.
        Index(
            "ix_cases_adviser_id_next_contact_date", "adviser_id", "next_contact_date"
        ),
        CheckConstraint(_one_of("stage", Stage), name="stage_valid"),
        CheckConstraint(_one_of("mortgage_type", MortgageType), name="type_valid"),
        CheckConstraint(
            "not_proceeding_reason IS NULL OR "
            + _one_of("not_proceeding_reason", NotProceedingReason),
            name="reason_valid",
        ),
        # The reason and the date are set and cleared together.
        CheckConstraint(
            "(not_proceeding_reason IS NULL) = (not_proceeding_at IS NULL)",
            name="not_proceeding_complete",
        ),
        # The actual proc fee is only known once the case completes.
        CheckConstraint(
            "actual_proc_fee_pence IS NULL OR stage = 'complete'",
            name="actual_fee_only_when_complete",
        ),
        *(
            CheckConstraint(f"{column} >= 0", name=f"{column}_not_negative")
            for column in MONEY_COLUMNS
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    firm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("firms.id", ondelete="RESTRICT"), index=True
    )
    adviser_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisers.id", ondelete="RESTRICT"), index=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(index=True)

    mortgage_type: Mapped[str] = mapped_column(String(32))
    stage: Mapped[str] = mapped_column(String(32))
    lender: Mapped[str | None] = mapped_column(String(100))

    # Money is always whole pence, never floats (see CLAUDE.md).
    loan_amount_pence: Mapped[int | None] = mapped_column(BigInteger)
    property_value_pence: Mapped[int | None] = mapped_column(BigInteger)
    expected_proc_fee_pence: Mapped[int | None] = mapped_column(BigInteger)
    actual_proc_fee_pence: Mapped[int | None] = mapped_column(BigInteger)

    # Drives the "needs action" list: due on or before today.
    next_contact_date: Mapped[date | None] = mapped_column(Date)

    # Set when a case falls through; the stage is kept to show where.
    not_proceeding_reason: Mapped[str | None] = mapped_column(String(32))
    not_proceeding_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StageEvent(Base):
    """One stage move on a case: the timeline advisers see on the case page."""

    __tablename__ = "stage_events"
    __table_args__ = (
        # The case must belong to the same adviser as the event.
        ForeignKeyConstraint(
            ["case_id", "adviser_id"],
            ["cases.id", "cases.adviser_id"],
            name="fk_stage_events_case_same_adviser",
            ondelete="CASCADE",
        ),
        CheckConstraint(_one_of("to_stage", Stage), name="to_stage_valid"),
        CheckConstraint(
            "from_stage IS NULL OR " + _one_of("from_stage", Stage),
            name="from_stage_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    firm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("firms.id", ondelete="RESTRICT"), index=True
    )
    # Who moved it (always the case's own adviser, for now).
    adviser_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisers.id", ondelete="RESTRICT"), index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(index=True)
    # Empty for the first event, when the case is created.
    from_stage: Mapped[str | None] = mapped_column(String(32))
    to_stage: Mapped[str] = mapped_column(String(32))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


NOTE_MAX_LENGTH = 5000


class CaseNote(Base):
    """A dated note on a case. Fixed once written: the app can add notes but
    never edit or delete them (its database role has no UPDATE or DELETE)."""

    __tablename__ = "case_notes"
    __table_args__ = (
        # The case must belong to the same adviser as the note.
        ForeignKeyConstraint(
            ["case_id", "adviser_id"],
            ["cases.id", "cases.adviser_id"],
            name="fk_case_notes_case_same_adviser",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            f"char_length(btrim(body)) BETWEEN 1 AND {NOTE_MAX_LENGTH}",
            name="body_length",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    firm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("firms.id", ondelete="RESTRICT"), index=True
    )
    # The author (always the case's own adviser, for now).
    adviser_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisers.id", ondelete="RESTRICT"), index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
