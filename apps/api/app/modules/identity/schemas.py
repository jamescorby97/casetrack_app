"""Request and response shapes for the identity module's endpoints."""

import uuid
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from app.modules.identity.models import Adviser

# A password exactly as typed. Spaces at either end are part of it, so it is
# never trimmed, even in a model that trims its other text fields: sign-up and
# login must see the same characters, or the adviser can't log in.
Password = Annotated[
    str,
    StringConstraints(strip_whitespace=False),
    Field(json_schema_extra={"format": "password"}),
]


class SignupRequest(BaseModel):
    """Sign up as an adviser. Without an invite_code this creates the adviser's
    own firm, named firm_name if given, else after the adviser. With an
    invite_code it joins that firm instead."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        # Validation errors must never echo the request back: it holds the password.
        hide_input_in_errors=True,
    )

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    # Length and strength rules are checked in the service (app/core/passwords.py).
    password: Password
    firm_name: str | None = Field(default=None, min_length=1, max_length=200)
    invite_code: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def not_both_firm_name_and_invite_code(self) -> Self:
        if self.firm_name is not None and self.invite_code is not None:
            raise ValueError(
                "Send firm_name (to name a new firm) or invite_code "
                "(to join one), not both."
            )
        return self


class SignupResponse(BaseModel):
    adviser_id: uuid.UUID
    email: str
    full_name: str
    firm_id: uuid.UUID
    firm_name: str

    @classmethod
    def from_adviser(cls, adviser: Adviser) -> Self:
        return cls(
            adviser_id=adviser.id,
            email=adviser.email,
            full_name=adviser.full_name,
            firm_id=adviser.firm.id,
            firm_name=adviser.firm.name,
        )


class LoginRequest(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    email: EmailStr
    password: Password


class LoginResponse(BaseModel):
    adviser_id: uuid.UUID
    full_name: str
    # What the adviser must do next: set up 2FA, or enter a code.
    two_factor: Literal["setup_required", "code_required"]


class MeResponse(BaseModel):
    adviser_id: uuid.UUID
    email: str
    full_name: str
    firm_id: uuid.UUID
    firm_name: str

    @classmethod
    def from_adviser(cls, adviser: Adviser) -> Self:
        return cls(
            adviser_id=adviser.id,
            email=adviser.email,
            full_name=adviser.full_name,
            firm_id=adviser.firm.id,
            firm_name=adviser.firm.name,
        )


class TwoFactorSetupResponse(BaseModel):
    # Shown as a QR code by the frontend for the authenticator app to scan.
    setup_uri: str
    # The same secret as text, for typing in by hand if scanning fails.
    secret: str


class TwoFactorCodeRequest(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    code: str = Field(min_length=1, max_length=32)


class RecoveryCodesResponse(BaseModel):
    # Shown once. Each works once, if the adviser loses their phone.
    recovery_codes: list[str]


class RecoveryCodeUsedResponse(BaseModel):
    remaining_recovery_codes: int


class InviteCodeResponse(BaseModel):
    # Shared with new advisers so they can join this firm when signing up.
    invite_code: str
