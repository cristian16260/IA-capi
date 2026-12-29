"""Tests for Excel/DB catalog switching, cart calculations, and sales chat flow."""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path: Path, source: str = "excel") -> TestClient:
    settings = Settings(
        catalog_source=source,
        excel_catalog_path=str(tmp_path / "catalogo.xlsx"),
        database_url=f"sqlite:///{(tmp_path / 'catalogo.db').as_posix()}",
        ai_provider="mock",
    )
    app = create_app(settings)
    return TestClient(app)


def test_health_and_dual_catalog_source_switch(tmp_path: Path) -> None:
    client = _make_client(tmp_path, "excel")

    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["catalog_source"] == "excel"
    assert body["product_count"] == 8
    assert body["ai_provider"] == "mock"

    # Switch dynamically to database
    sw = client.post("/api/catalog/source", json={"source": "database"})
    assert sw.status_code == 200
    assert sw.json()["catalog_source"] == "database"
    assert sw.json()["product_count"] == 8

    # Sync Excel -> DB
    sync = client.post("/api/catalog/sync-to-db")
    assert sync.status_code == 200
    assert sync.json()["synced_products"] == 8


def test_conversational_multi_product_order_and_exact_totals(tmp_path: Path) -> None:
    client = _make_client(tmp_path, "excel")
    sid = "cliente-test-1"

    # 1. Customer asks about multiple products
    r1 = client.post("/api/chat", json={"session_id": sid, "message": "muéstrame el catálogo"})
    assert r1.status_code == 200
    assert len(r1.json()["referenced_products"]) >= 6

    # 2. Customer chooses 2 of one and 1 of another by ordinal or name
    r2 = client.post(
        "/api/chat",
        json={"session_id": sid, "message": "dame 2 del segundo y 1 del primero"},
    )
    assert r2.status_code == 200
    cart = r2.json()["cart"]
    assert cart["total_items"] == 3
    # P002 (65.0) * 2 + P001 (35.0) * 1 = 165.0
    assert cart["total_amount"] == 165.0
    assert r2.json()["avatar_state"] == "happy"

    # 3. Customer asks how much they owe
    r3 = client.post("/api/chat", json={"session_id": sid, "message": "cuanto llevo en mi pedido?"})
    assert r3.status_code == 200
    assert "165.00" in r3.json()["reply_text"]

    # 4. Customer confirms order
    r4 = client.post("/api/chat", json={"session_id": sid, "message": "si, confirmar y pagar"})
    assert r4.status_code == 200
    confirmed_cart = r4.json()["cart"]
    assert confirmed_cart["status"] == "confirmed"
    assert confirmed_cart["order_code"].startswith("CAP-")
    assert confirmed_cart["total_amount"] == 165.0


@pytest.mark.parametrize("source", ["excel", "database"])
def test_search_understands_plurals_and_accents(tmp_path: Path, source: str) -> None:
    client = _make_client(tmp_path, source)
    for query, expected in [
        ("llaveros", "P003"),
        ("peluches", "P002"),
        ("tazas para café", "P001"),
        ("lamparas", "P008"),
        ("CAP-006", "P006"),
    ]:
        found = client.get("/api/catalog", params={"q": query}).json()
        assert found and found[0]["id"] == expected, query
    assert client.get("/api/catalog", params={"q": "zapatillas"}).json() == []
    only_keyring = client.get("/api/catalog", params={"q": "llavero capibara"}).json()
    assert [p["id"] for p in only_keyring] == ["P003"]
    assert len(client.get("/api/catalog", params={"q": "capibara"}).json()) == 8


def test_ai_failure_returns_friendly_error(tmp_path: Path) -> None:
    client = _make_client(tmp_path, "excel")

    async def broken(*_args: object) -> None:
        raise RuntimeError("clave secreta 123")

    client.app.state.container.ai.generate_reply = broken
    res = client.post("/api/chat", json={"session_id": "x", "message": "hola"})
    assert res.status_code == 503
    assert "Capi no pudo responder" in res.json()["detail"]
    assert "secreta" not in res.text
