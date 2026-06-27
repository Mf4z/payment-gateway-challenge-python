from fastapi.testclient import TestClient
from unittest.mock import AsyncMock
from payment_gateway_api.app import app, get_bank_client
from payment_gateway_api.bank_client import BankUnavailableError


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


def mock_bank(authorized: bool, authorization_code: str | None = None):
    """Returns a fake BankClient whose process_payment returns instantly."""
    response: dict[str, bool | str] = {"authorized": authorized}
    if authorization_code:
        response["authorization_code"] = authorization_code
    mock = AsyncMock()
    mock.process_payment = AsyncMock(return_value=response)
    return mock


def mock_bank_unavailable():
    """Returns a fake BankClient that raises BankUnavailableError."""
    mock = AsyncMock()
    mock.process_payment = AsyncMock(side_effect=BankUnavailableError())
    return mock


def test_authorization_payment():
    app.dependency_overrides[get_bank_client] = lambda: mock_bank(
        authorized=True, authorization_code="abc-123"
    )
    response = client.post("/payments", json=valid_payload())
    app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["status"] == "Authorized"


def test_declined_payment():
    app.dependency_overrides[get_bank_client] = lambda: mock_bank(authorized=False)
    response = client.post(
        "/payments", json=valid_payload(card_number="4111111111111112")
    )
    app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["status"] == "Declined"


def test_bank_unavailable_returns_502():
    app.dependency_overrides[get_bank_client] = lambda: mock_bank_unavailable()
    response = client.post(
        "/payments", json=valid_payload(card_number="4111111111111110")
    )
    app.dependency_overrides.clear()
    assert response.status_code == 502


def test_missing_card_number_rejected():
    payload = valid_payload()
    del payload["card_number"]
    response = client.post("/payments", json=payload)
    assert response.status_code == 422


def test_get_existing_payment():
    app.dependency_overrides[get_bank_client] = lambda: mock_bank(
        authorized=True, authorization_code="abc-123"
    )
    post_response = client.post("/payments", json=valid_payload())
    app.dependency_overrides.clear()

    payment_id = post_response.json()["id"]
    get_response = client.get(f"/payments/{payment_id}")

    assert get_response.status_code == 200
    assert get_response.json()["id"] == payment_id
    assert get_response.json()["status"] == "Authorized"
    assert get_response.json()["last_four_card_digits"] == "1111"


def test_get_nonexistent_payment_returns_404():
    response = client.get("/payments/nonexistent-id")
    assert response.status_code == 404


def test_invalid_cvv_rejected():
    response = client.post("/payments", json=valid_payload(cvv="12"))
    assert response.status_code == 422


def test_expired_card_rejected():
    response = client.post(
        "/payments", json=valid_payload(expiry_month=1, expiry_year=2020)
    )
    assert response.status_code == 422
