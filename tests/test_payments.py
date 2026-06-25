from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch
from payment_gateway_api.app import app

client = TestClient(app)


def valid_payload(**overrides):
    base = {
        "card_number": "4111111111111111",  # ends in 1 → Authorized
        "expiry_month": 12,
        "expiry_year": 2026,
        "currency": "GBP",
        "amount": 100,
        "cvv": "123",
    }
    return {**base, **overrides}


def test_authorization_payment():
    response = client.post("/payments", json=valid_payload())
    assert response.status_code == 200
    assert response.json()["status"] == "Authorized"


def test_declined_payment():
    response = client.post(
        "/payments", json=valid_payload(card_number="4111111111111112")
    )
    assert response.status_code == 200
    assert response.json()["status"] == "Declined"


def test_bank_unavailable_returns_502():
    response = client.post(
        "/payments", json=valid_payload(card_number="4111111111111110")
    )
    assert response.status_code == 502


def test_missing_card_number_rejected():
    payload = valid_payload()
    del payload["card_number"]
    response = client.post("/payments", json=payload)
    assert response.status_code == 422
