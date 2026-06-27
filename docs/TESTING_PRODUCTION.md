# Production Feature Test Projections

These are not implemented tests. They are projections of how each production
feature described in [DESIGN.md](DESIGN.md) would be tested if implemented. Useful for
review preparation and understanding the testability of each feature.

---

## Idempotency Key

The goal: the same payment request sent twice with the same
`Idempotency-Key` header should return the same result and only call the
bank once.

```python
def test_idempotency_key_returns_cached_result():
    app.dependency_overrides[get_bank_client] = lambda: mock_bank(
        authorized=True, authorization_code="abc-123"
    )

    # First request
    response_1 = client.post(
        "/payments",
        json=valid_payload(),
        headers={"Idempotency-Key": "unique-key-abc"},
    )

    # Second request with same key
    response_2 = client.post(
        "/payments",
        json=valid_payload(),
        headers={"Idempotency-Key": "unique-key-abc"},
    )

    app.dependency_overrides.clear()

    # Same result returned
    assert response_1.json()["id"] == response_2.json()["id"]
    assert response_1.json()["status"] == response_2.json()["status"]


def test_idempotency_key_bank_called_only_once():
    mock = mock_bank(authorized=True, authorization_code="abc-123")
    app.dependency_overrides[get_bank_client] = lambda: mock

    client.post(
        "/payments",
        json=valid_payload(),
        headers={"Idempotency-Key": "unique-key-xyz"},
    )
    client.post(
        "/payments",
        json=valid_payload(),
        headers={"Idempotency-Key": "unique-key-xyz"},
    )

    app.dependency_overrides.clear()

    # Bank was only called once despite two requests
    mock.process_payment.assert_called_once()
```

---

## Authentication (API Key)

The goal: requests without a valid `X-API-Key` header are rejected with
401 before any processing happens.

```python
def test_missing_api_key_returns_401():
    response = client.post("/payments", json=valid_payload())
    # No X-API-Key header sent
    assert response.status_code == 401


def test_invalid_api_key_returns_401():
    response = client.post(
        "/payments",
        json=valid_payload(),
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401


def test_valid_api_key_passes_through():
    app.dependency_overrides[get_bank_client] = lambda: mock_bank(
        authorized=True, authorization_code="abc-123"
    )
    response = client.post(
        "/payments",
        json=valid_payload(),
        headers={"X-API-Key": "valid-key"},
    )
    app.dependency_overrides.clear()
    assert response.status_code == 200
```

---

## Custom Error Responses (No card data leakage)

The goal: 422 responses never echo back sensitive input fields like
`card_number`. Prevents information leakage.

```python
def test_422_does_not_echo_card_number():
    response = client.post(
        "/payments",
        json=valid_payload(card_number="ABC"),  # invalid
    )
    assert response.status_code == 422

    # Card input must never appear in the error response
    response_text = response.text
    assert "ABC" not in response_text


def test_422_returns_clean_error_structure():
    response = client.post(
        "/payments",
        json=valid_payload(cvv="1"),  # invalid CVV
    )
    assert response.status_code == 422

    error = response.json()
    # Each error has field and message only, no raw input
    assert "field" in error["detail"][0]
    assert "message" in error["detail"][0]
    assert "input" not in error["detail"][0]
```

---

## Rate Limiting

The goal: a single client cannot flood the API beyond a defined threshold.

```python
def test_rate_limit_returns_429_after_threshold():
    app.dependency_overrides[get_bank_client] = lambda: mock_bank(
        authorized=True, authorization_code="abc-123"
    )

    responses = [
        client.post("/payments", json=valid_payload())
        for _ in range(101)  # limit is 100/minute
    ]

    app.dependency_overrides.clear()

    status_codes = [r.status_code for r in responses]
    assert 429 in status_codes  # at least one request was rate limited
```

---

## Retry with Exponential Backoff and Jitter

The goal: the gateway retries transient bank failures before returning 502.
The bank should be called more than once before giving up.

```python
def test_retry_calls_bank_multiple_times_before_502():
    mock = mock_bank_unavailable()
    app.dependency_overrides[get_bank_client] = lambda: mock

    response = client.post("/payments", json=valid_payload())

    app.dependency_overrides.clear()

    assert response.status_code == 502
    # Bank was called 3 times (retries=3) before giving up
    assert mock.process_payment.call_count == 3


def test_retry_succeeds_on_second_attempt():
    # Bank fails once then succeeds
    mock = AsyncMock()
    mock.process_payment = AsyncMock(
        side_effect=[
            BankUnavailableError(),  # first attempt fails
            {"authorized": True, "authorization_code": "abc-123"},  # second succeeds
        ]
    )
    app.dependency_overrides[get_bank_client] = lambda: mock

    response = client.post("/payments", json=valid_payload())

    app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["status"] == "Authorized"
    assert mock.process_payment.call_count == 2
```

---

## Persistent Storage (PostgreSQL)

The goal: payments survive a server restart. Tests would use a real test
database or an in-memory SQLite equivalent.

```python
# Using pytest fixtures with a test database session

@pytest.fixture
def db_session():
    # Create an in-memory SQLite DB for tests
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = Session(engine)
    yield session
    session.close()


def test_payment_persists_after_restart(db_session):
    # Save a payment
    payment = Payment(
        id="test-uuid",
        status="Authorized",
        last_four_card_digits="1111",
        expiry_month=12,
        expiry_year=2026,
        currency="GBP",
        amount=1000,
    )
    db_session.add(payment)
    db_session.commit()

    # Retrieve it
    stored = db_session.get(Payment, "test-uuid")
    assert stored.status == "Authorized"
    assert stored.last_four_card_digits == "1111"
```

---

## Key testing principle across all features

Every test above follows the same pattern as the existing test suite:

- Test at the HTTP boundary where possible
- Mock external dependencies (bank, database) so tests are self-contained
- Assert observable behaviour, not internal implementation details
- Each test covers one specific scenario