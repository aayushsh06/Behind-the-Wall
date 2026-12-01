"""Document persistence, room boundaries, permissions, and upload validation."""

from io import BytesIO

from fastapi.testclient import TestClient

from tests.conftest import TEST_HOMEOWNER, wall_payload


def pdf_bytes() -> bytes:
    from reportlab.pdfgen.canvas import Canvas

    stream = BytesIO()
    canvas = Canvas(stream)
    canvas.drawString(40, 800, "Inspection record")
    canvas.save()
    return stream.getvalue()


def upload(client: TestClient, wall_id: str, scope: str = "wall", **overrides):
    fields = {
        "title": "Kitchen inspection",
        "kind": "inspection",
        "document_date": "2026-11-20",
        "scope": scope,
    }
    fields.update(overrides)
    return client.post(
        f"/api/walls/{wall_id}/documents",
        data=fields,
        files={"file": ("inspection.pdf", pdf_bytes(), "application/pdf")},
    )


def test_wall_documents_permissions_and_original_file(
    client, homeowner_client, anon_client, account
):
    wall_id = client.post("/api/walls", json=wall_payload()).json()["id"]
    response = upload(homeowner_client, wall_id)
    assert response.status_code == 201, response.text
    document = response.json()
    assert document["can_delete"]
    assert "data" not in document
    document_id = document["id"]
    listing = client.get(f"/api/walls/{wall_id}/documents").json()
    assert listing[0]["id"] == document_id
    assert not listing[0]["can_delete"]  # A tradesperson cannot remove a homeowner's upload.

    file_url = f"/api/documents/{document_id}/file"
    file = client.get(file_url)
    assert file.status_code == 200
    assert file.content.startswith(b"%PDF")
    assert file.headers["content-type"] == "application/pdf"
    assert "inline" in file.headers["content-disposition"]
    assert "attachment" in client.get(file_url + "?download=true").headers["content-disposition"]
    assert anon_client.get(file_url).status_code == 401
    stranger = account("document-stranger@example.com", "homeowner")
    assert stranger.get(file_url).status_code == 404
    assert stranger.get(f"/api/walls/{wall_id}/documents").status_code == 404
    assert upload(stranger, wall_id).status_code == 404
    assert client.delete(f"/api/documents/{document_id}").status_code == 403
    assert homeowner_client.delete(f"/api/documents/{document_id}").status_code == 204
    assert client.get(file_url).status_code == 404


def test_room_documents_shared_across_walls_but_isolated_by_home(client, homeowner_client, account):
    first = client.post("/api/walls", json=wall_payload()).json()["id"]
    second = client.post("/api/walls", json=wall_payload(label="Window wall")).json()["id"]
    bedroom = client.post("/api/walls", json=wall_payload(room="Bedroom")).json()["id"]
    result = upload(client, first, "room", kind="invoice")
    assert result.status_code == 201, result.text
    document_id = result.json()["id"]
    endpoint = f"/api/walls/{second}/documents?scope=room"
    assert homeowner_client.get(endpoint).json()[0]["id"] == document_id
    assert client.get(f"/api/walls/{first}/documents").json() == []
    assert client.get(f"/api/walls/{bedroom}/documents?scope=room").json() == []

    other = account("other-doc-home@example.com", "homeowner")
    other_wall = client.post(
        "/api/walls", json=wall_payload(homeowner_email="other-doc-home@example.com")
    ).json()["id"]
    assert client.get(f"/api/walls/{other_wall}/documents?scope=room").json() == []
    assert other.get(f"/api/documents/{document_id}/file").status_code == 404

    # Removing the wall used to upload a room file keeps the room's document intact.
    assert client.delete(f"/api/walls/{first}").status_code == 204
    assert homeowner_client.get(endpoint).json()[0]["id"] == document_id
    assert homeowner_client.get(f"/api/documents/{document_id}/file").status_code == 200
    assert homeowner_client.delete(f"/api/documents/{document_id}").status_code == 204


def test_pending_room_documents_follow_homeowner_signup(client, account):
    email = "document-invite@example.com"
    wall_id = client.post(
        "/api/walls", json=wall_payload(homeowner_email=email, invite=True)
    ).json()["id"]
    document = upload(client, wall_id, "room").json()
    owner = account(email, "homeowner")
    listing = owner.get(f"/api/walls/{wall_id}/documents?scope=room").json()
    assert listing[0]["id"] == document["id"]
    assert listing[0]["can_delete"]
    assert owner.get(f"/api/documents/{document['id']}/file").status_code == 200


def test_document_validation_and_wall_deletion(client, jpeg_bytes):
    wall_id = client.post("/api/walls", json=wall_payload()).json()["id"]
    endpoint = f"/api/walls/{wall_id}/documents"
    for fields in (
        {"title": "   "},
        {"kind": "unknown"},
        {"scope": "home"},
        {"document_date": "bad date"},
    ):
        assert upload(client, wall_id, **fields).status_code == 422
    fields = {"title": "Invoice", "kind": "invoice", "document_date": "2026-11-20"}
    for raw, status in (
        (b"", 422),
        (b"<html>fake PDF</html>", 422),
        (b"x" * (4 * 1024 * 1024 + 1), 413),
    ):
        response = client.post(
            endpoint, data=fields, files={"file": ("invoice.pdf", raw, "application/pdf")}
        )
        assert response.status_code == status
    response = client.post(
        endpoint, data=fields, files={"file": ("receipt.jpg", jpeg_bytes, "image/jpeg")}
    )
    assert response.status_code == 201
    document_id = response.json()["id"]
    assert client.get(f"/api/documents/{document_id}/file").content == jpeg_bytes
    assert client.delete(f"/api/walls/{wall_id}").status_code == 204
    assert client.get(f"/api/documents/{document_id}/file").status_code == 404


def test_room_document_access_tracks_approved_access(client, homeowner_client, account):
    wall_id = client.post("/api/walls", json=wall_payload()).json()["id"]
    document = upload(client, wall_id, "room").json()
    worker = account("document-worker@example.com", "tradesperson")
    response = worker.post(
        "/api/access-requests", json={"homeowner_email": TEST_HOMEOWNER["email"]}
    )
    assert response.status_code == 201, response.text
    request_id = response.json()["id"]
    assert (
        homeowner_client.post(
            f"/api/access-requests/{request_id}/decision", json={"decision": "approve"}
        ).status_code
        == 200
    )
    assert worker.get(f"/api/documents/{document['id']}/file").status_code == 200
    assert (
        homeowner_client.post(
            f"/api/access-requests/{request_id}/decision", json={"decision": "revoke"}
        ).status_code
        == 200
    )
    assert worker.get(f"/api/documents/{document['id']}/file").status_code == 404
