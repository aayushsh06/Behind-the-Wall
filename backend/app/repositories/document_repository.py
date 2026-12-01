"""Document storage with the same account and room boundaries as wall records."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ids import new_id
from app.models import Document, Wall
from app.repositories.wall_repository import Viewer, _visible_to


def room_target(wall: Wall):
    # Pending invitations from different tradespeople remain private until claimed.
    if wall.owner_id:
        return (Document.owner_id == wall.owner_id, Document.room == wall.room)
    return (
        Document.pending_owner_email == wall.pending_owner_email,
        Document.uploaded_by_id == wall.created_by_id,
        Document.room == wall.room,
    )


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list(self, wall: Wall, scope: str) -> list[Document]:
        target = (Document.wall_id == wall.id,) if scope == "wall" else room_target(wall)
        return list(
            self._session.scalars(
                select(Document)
                .where(*target)
                .order_by(Document.document_date.desc(), Document.created_at.desc())
            )
        )

    def get(self, document_id: str, viewer: Viewer) -> Document | None:
        document = self._session.get(Document, document_id)
        if document is None:
            return None
        if document.wall_id:
            wall = self._session.get(Wall, document.wall_id)
            return document if wall is not None and viewer.reaches(wall) else None
        # The homeowner can still reach room documents after the room's last wall is removed.
        if document.owner_id == viewer.user_id:
            return document
        target = [Wall.room == document.room, _visible_to(viewer)]
        if document.owner_id:
            target.append(Wall.owner_id == document.owner_id)
        else:
            target.extend(
                [
                    Wall.pending_owner_email == document.pending_owner_email,
                    Wall.created_by_id == document.uploaded_by_id,
                ]
            )
        visible = self._session.scalar(select(Wall.id).where(*target).limit(1))
        return document if visible else None

    def create(self, wall: Wall, scope: str, **values) -> Document:
        target = (
            {"wall_id": wall.id}
            if scope == "wall"
            else {
                "room": wall.room,
                "owner_id": wall.owner_id,
                "pending_owner_email": wall.pending_owner_email,
            }
        )
        document = Document(id=new_id(), **target, **values)
        self._session.add(document)
        self._session.commit()
        self._session.refresh(document)
        return document

    def delete(self, document: Document) -> None:
        self._session.delete(document)
        self._session.commit()
