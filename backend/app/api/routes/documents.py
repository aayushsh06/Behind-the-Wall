"""Authenticated invoice and inspection uploads for walls and named rooms."""

from datetime import date
from io import BytesIO
from pathlib import PurePath
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile
from PIL import Image, UnidentifiedImageError

from app.api.access import wall_or_404
from app.api.deps import CurrentUserDep, SessionDep, ViewerDep, WallRepoDep
from app.models import Document, User
from app.repositories.document_repository import DocumentRepository
from app.schemas.document import DocumentKind, DocumentRead, DocumentScope

router = APIRouter(tags=["documents"])
# Fits Vercel's existing request limit, including multipart metadata.
MAX_DOCUMENT_BYTES = 4 * 1024 * 1024


def metadata(document: Document, user: User, owner_id: str | None) -> DocumentRead:
    return DocumentRead.model_validate(document).model_copy(
        update={
            "can_delete": user.id in (document.uploaded_by_id, owner_id),
        }
    )


def file_type(raw: bytes) -> str:
    if raw.startswith(b"%PDF-") and b"%%EOF" in raw[-1024:]:
        return "application/pdf"
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format not in ("JPEG", "PNG"):
                raise ValueError
            image.verify()
            return "image/jpeg" if image.format == "JPEG" else "image/png"
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Choose a PDF, JPEG, or PNG file.") from exc


@router.get("/walls/{wall_id}/documents", response_model=list[DocumentRead])
def list_documents(
    wall_id: str,
    walls: WallRepoDep,
    viewer: ViewerDep,
    user: CurrentUserDep,
    session: SessionDep,
    scope: DocumentScope = "wall",
) -> list[DocumentRead]:
    wall = wall_or_404(walls, wall_id, viewer)
    return [
        metadata(document, user, wall.owner_id)
        for document in DocumentRepository(session).list(wall, scope)
    ]


@router.post("/walls/{wall_id}/documents", response_model=DocumentRead, status_code=201)
async def upload_document(
    wall_id: str,
    file: UploadFile,
    walls: WallRepoDep,
    viewer: ViewerDep,
    user: CurrentUserDep,
    session: SessionDep,
    kind: Annotated[DocumentKind, Form()],
    title: Annotated[str, Form(min_length=1, max_length=160)],
    document_date: Annotated[date, Form()],
    scope: Annotated[DocumentScope, Form()] = "wall",
) -> DocumentRead:
    wall = wall_or_404(walls, wall_id, viewer)
    title = title.strip()
    if not title:
        raise HTTPException(422, "Enter a document title.")
    raw = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, "Document must be 4 MB or smaller.")
    if not raw:
        raise HTTPException(422, "Choose a file with content.")
    content_type = file_type(raw)
    # Keep only a basename and exclude control characters from download headers.
    filename = PurePath((file.filename or "document").replace("\\", "/")).name
    filename = "".join(c for c in filename if c.isprintable())[:255] or "document"
    document = DocumentRepository(session).create(
        wall,
        scope,
        kind=kind,
        title=title,
        document_date=document_date,
        filename=filename,
        content_type=content_type,
        data=raw,
        size_bytes=len(raw),
        uploaded_by_id=user.id,
    )
    return metadata(document, user, wall.owner_id)


def document_or_404(repository: DocumentRepository, document_id: str, viewer) -> Document:
    document = repository.get(document_id, viewer)
    if document is None:
        raise HTTPException(404, "Document not found")
    return document


@router.get("/documents/{document_id}/file")
def read_document(
    document_id: str,
    viewer: ViewerDep,
    session: SessionDep,
    download: bool = False,
) -> Response:
    document = document_or_404(DocumentRepository(session), document_id, viewer)
    disposition = "attachment" if download else "inline"
    filename = quote(document.filename, safe="")
    return Response(
        document.data,
        media_type=document.content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{filename}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(
    document_id: str,
    viewer: ViewerDep,
    user: CurrentUserDep,
    session: SessionDep,
    walls: WallRepoDep,
) -> None:
    repository = DocumentRepository(session)
    document = document_or_404(repository, document_id, viewer)
    owner_id = document.owner_id
    if document.wall_id:
        owner_id = wall_or_404(walls, document.wall_id, viewer).owner_id
    if user.id not in (document.uploaded_by_id, owner_id):
        raise HTTPException(403, "Only the uploader or homeowner can delete this document.")
    repository.delete(document)
