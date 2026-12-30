import pytest


@pytest.mark.django_db
def test_validation_errors_are_plain_spanish(client):
    r = client.post(
        "/api/auth/signup",
        {"company": "Acme", "name": "Ana", "email": "no-es-correo", "password": "Clave-larga-9"},
        content_type="application/json",
    )
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, str) and "orreo" in detail and "data." not in detail


@pytest.mark.django_db
def test_public_docs_render(client):
    assert client.get("/api/v1/docs").status_code == 200
    assert "/api/v1/events" in client.get("/api/v1/openapi.json").json()["paths"]


@pytest.mark.django_db
def test_malformed_json_is_explained_in_spanish(client):
    r = client.post("/api/auth/login", "{no es json", content_type="application/json")
    assert r.status_code == 400
    assert r.json() == {"detail": "El cuerpo no es un JSON válido"}
