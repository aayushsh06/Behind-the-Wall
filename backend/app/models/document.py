"""Invoices and inspection files attached to a wall or a homeowner's named room."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("kind IN ('invoice', 'inspection')", name="document_kind"),
        CheckConstraint(
            "(wall_id IS NOT NULL AND room IS NULL) OR "
            "(wall_id IS NULL AND room IS NOT NULL AND "
            "((owner_id IS NOT NULL AND pending_owner_email IS NULL) OR "
            "(owner_id IS NULL AND pending_owner_email IS NOT NULL)))",
            name="document_target",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    wall_id: Mapped[str | None] = mapped_column(
        ForeignKey("walls.id", ondelete="CASCADE"), index=True
    )
    # Rooms are currently named groups of walls within a homeowner's account.
    room: Mapped[str | None] = mapped_column(String(120))
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    pending_owner_email: Mapped[str | None] = mapped_column(String(254), index=True)
    uploaded_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(160))
    document_date: Mapped[date] = mapped_column(Date)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(64))
    # Deferred so listing metadata never loads the attached files.
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    size_bytes: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
