"""Clients: a household of up to two applicants, owned by one adviser."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# The four fields each applicant has, in the order the API shows them.
APPLICANT_FIELDS = ("first_name", "last_name", "email", "phone")


class Client(Base):
    __tablename__ = "clients"
    __table_args__ = (
        # A client reference is unique within each adviser's own clients, but
        # many clients may have none yet (new leads not in Finplan).
        Index(
            "uq_clients_adviser_id_client_reference",
            "adviser_id",
            "client_reference",
            unique=True,
            postgresql_where=text("client_reference IS NOT NULL"),
        ),
        # Lets other tables link to a client AND its adviser together, so the
        # database itself refuses e.g. a case whose adviser doesn't own the client.
        UniqueConstraint("id", "adviser_id", name="uq_clients_id_adviser_id"),
        # Stored trimmed and in capitals, so "cla000123 " matches CLA000123.
        CheckConstraint(
            "client_reference = upper(btrim(client_reference))",
            name="client_reference_normalised",
        ),
        # A second applicant is either absent, or has at least both names.
        CheckConstraint(
            "(second_applicant_first_name IS NULL"
            " AND second_applicant_last_name IS NULL"
            " AND second_applicant_email IS NULL"
            " AND second_applicant_phone IS NULL)"
            " OR (second_applicant_first_name IS NOT NULL"
            " AND second_applicant_last_name IS NOT NULL)",
            name="second_applicant_named",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    firm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("firms.id", ondelete="RESTRICT"), index=True
    )
    adviser_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisers.id", ondelete="RESTRICT"), index=True
    )
    # Finplan's reference, e.g. CLA000123. Optional.
    client_reference: Mapped[str | None] = mapped_column(String(32))

    first_applicant_first_name: Mapped[str] = mapped_column(String(100))
    first_applicant_last_name: Mapped[str] = mapped_column(String(100))
    first_applicant_email: Mapped[str | None] = mapped_column(String(320))
    first_applicant_phone: Mapped[str | None] = mapped_column(String(32))

    second_applicant_first_name: Mapped[str | None] = mapped_column(String(100))
    second_applicant_last_name: Mapped[str | None] = mapped_column(String(100))
    second_applicant_email: Mapped[str | None] = mapped_column(String(320))
    second_applicant_phone: Mapped[str | None] = mapped_column(String(32))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
