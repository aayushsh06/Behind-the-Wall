"""Public metadata for invoices and inspection records."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

DocumentKind = Literal["invoice", "inspection"]
DocumentScope = Literal["wall", "room"]


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: DocumentKind
    title: str
    document_date: date
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime
    can_delete: bool = False
