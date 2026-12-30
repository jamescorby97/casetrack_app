"""Request and response shapes for cases.

Money is whole pence in the API too: 25000000 means £250,000.00. The frontend
formats it as pounds. Requests reject unknown fields ("extra": "forbid"), so a
typo or a field that isn't allowed yet (like actual_proc_fee_pence on create)
is an error rather than silently ignored.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.cases.models import (
    NOTE_MAX_LENGTH,
    Case,
    CaseNote,
    MortgageType,
    NotProceedingReason,
    Stage,
    StageEvent,
)

# Up to £10 billion: far above any real mortgage, well within the database type.
Pence = Annotated[int, Field(ge=0, le=1_000_000_000_000)]


def _blank_to_none(value: Any) -> Any:
    if isinstance(value, str) and not value.strip():
        return None
    return value


class CaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mortgage_type: MortgageType
    lender: str | None = Field(default=None, max_length=100)
    loan_amount_pence: Pence | None = None
    property_value_pence: Pence | None = None
    expected_proc_fee_pence: Pence | None = None
    next_contact_date: date | None = None

    _blank_lender = field_validator("lender", mode="before")(_blank_to_none)

    def to_columns(self) -> dict[str, Any]:
        return self.model_dump()


class CaseUpdate(BaseModel):
    """Only the fields sent are changed; send null to clear an optional one."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mortgage_type: MortgageType | None = None
    lender: str | None = Field(default=None, max_length=100)
    loan_amount_pence: Pence | None = None
    property_value_pence: Pence | None = None
    expected_proc_fee_pence: Pence | None = None
    # Only allowed once the case is complete (checked by the service).
    actual_proc_fee_pence: Pence | None = None
    next_contact_date: date | None = None

    _blank_lender = field_validator("lender", mode="before")(_blank_to_none)

    @model_validator(mode="after")
    def mortgage_type_cannot_be_cleared(self) -> Self:
        if "mortgage_type" in self.model_fields_set and self.mortgage_type is None:
            raise ValueError("mortgage_type can be changed but not removed.")
        return self

    def to_column_changes(self) -> dict[str, Any]:
        return self.model_dump(include=self.model_fields_set)


class StageChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: Stage


class NotProceedingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: NotProceedingReason


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    body: str = Field(min_length=1, max_length=NOTE_MAX_LENGTH)


class NoteResponse(BaseModel):
    id: uuid.UUID
    body: str
    created_at: datetime

    @classmethod
    def from_note(cls, note: CaseNote) -> Self:
        return cls.model_validate(note, from_attributes=True)


class CaseResponse(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    mortgage_type: MortgageType
    stage: Stage
    lender: str | None
    loan_amount_pence: int | None
    property_value_pence: int | None
    expected_proc_fee_pence: int | None
    actual_proc_fee_pence: int | None
    next_contact_date: date | None
    not_proceeding_reason: NotProceedingReason | None
    not_proceeding_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_case(cls, case: Case) -> Self:
        return cls.model_validate(case, from_attributes=True)


class StageEventResponse(BaseModel):
    from_stage: Stage | None
    to_stage: Stage
    changed_at: datetime

    @classmethod
    def from_event(cls, event: StageEvent) -> Self:
        return cls.model_validate(event, from_attributes=True)


class CaseDetailResponse(CaseResponse):
    # Oldest first: the case's timeline.
    stage_history: list[StageEventResponse]
    # Newest first.
    notes: list[NoteResponse]


class CaseListResponse(BaseModel):
    cases: list[CaseResponse]
