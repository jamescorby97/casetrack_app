"""Request and response shapes for clients.

The API shows each applicant as a nested object; the database stores them as
flat columns (first_applicant_email, ...). `to_columns` converts between them.
"""

import uuid
from datetime import datetime
from typing import Any, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.modules.clients.models import APPLICANT_FIELDS, Client

ColumnValues = dict[str, str | None]


def _blank_to_none(value: Any) -> Any:
    """Treat "" (or spaces) as "not given", so optional fields can be cleared."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


class Applicant(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr | None = Field(default=None, max_length=320)
    # Free text: UK numbers are written in many ways.
    phone: str | None = Field(default=None, max_length=32)

    _blanks = field_validator("email", "phone", mode="before")(_blank_to_none)

    def to_columns(self, prefix: str) -> ColumnValues:
        return {f"{prefix}_{field}": getattr(self, field) for field in APPLICANT_FIELDS}


def _empty_applicant(prefix: str) -> ColumnValues:
    return dict.fromkeys((f"{prefix}_{field}" for field in APPLICANT_FIELDS), None)


def _normalise_reference(value: Any) -> Any:
    value = _blank_to_none(value)
    return value.strip().upper() if isinstance(value, str) else value


class ClientCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # Finplan's reference, e.g. CLA000123. Optional; stored in capitals.
    client_reference: str | None = Field(
        default=None, max_length=32, pattern=r"^[A-Z0-9-]+$"
    )
    first_applicant: Applicant
    second_applicant: Applicant | None = None

    _reference = field_validator("client_reference", mode="before")(
        _normalise_reference
    )

    def to_columns(self) -> ColumnValues:
        return {
            "client_reference": self.client_reference,
            **self.first_applicant.to_columns("first_applicant"),
            **(
                self.second_applicant.to_columns("second_applicant")
                if self.second_applicant
                else _empty_applicant("second_applicant")
            ),
        }


class ClientUpdate(BaseModel):
    """Only the fields sent are changed. An applicant is replaced as a whole;
    send `"second_applicant": null` to remove the second applicant."""

    model_config = ConfigDict(str_strip_whitespace=True)

    client_reference: str | None = Field(
        default=None, max_length=32, pattern=r"^[A-Z0-9-]+$"
    )
    first_applicant: Applicant | None = None
    second_applicant: Applicant | None = None

    _reference = field_validator("client_reference", mode="before")(
        _normalise_reference
    )

    @model_validator(mode="after")
    def first_applicant_cannot_be_removed(self) -> Self:
        if "first_applicant" in self.model_fields_set and self.first_applicant is None:
            raise ValueError("first_applicant can be changed but not removed.")
        return self

    def to_column_changes(self) -> ColumnValues:
        changes: ColumnValues = {}
        sent = self.model_fields_set
        if "client_reference" in sent:
            changes["client_reference"] = self.client_reference
        if "first_applicant" in sent and self.first_applicant is not None:
            changes |= self.first_applicant.to_columns("first_applicant")
        if "second_applicant" in sent:
            changes |= (
                self.second_applicant.to_columns("second_applicant")
                if self.second_applicant
                else _empty_applicant("second_applicant")
            )
        return changes


class ApplicantResponse(BaseModel):
    first_name: str
    last_name: str
    email: str | None
    phone: str | None


class ClientResponse(BaseModel):
    id: uuid.UUID
    client_reference: str | None
    first_applicant: ApplicantResponse
    second_applicant: ApplicantResponse | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_client(cls, client: Client) -> Self:
        def applicant(prefix: str) -> ApplicantResponse | None:
            values = {f: getattr(client, f"{prefix}_{f}") for f in APPLICANT_FIELDS}
            if values["first_name"] is None:
                return None
            return ApplicantResponse(**values)

        first = applicant("first_applicant")
        assert first is not None  # required by the database
        return cls(
            id=client.id,
            client_reference=client.client_reference,
            first_applicant=first,
            second_applicant=applicant("second_applicant"),
            created_at=client.created_at,
            updated_at=client.updated_at,
        )


class ClientListResponse(BaseModel):
    clients: list[ClientResponse]
