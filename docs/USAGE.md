# Usage Guide

A practical guide to running and testing the Payment Gateway API.

## Prerequisites

- Docker (for the bank simulator)
- Python 3.11+
- Poetry or venv

## Starting the stack

**Terminal 1 - Bank simulator:**
```bash
docker-compose up
```

**Terminal 2 - API:**
```bash
make run        # Poetry
make run-venv   # venv
```

The API is now available at `http://localhost:8000`.
Interactive docs (Swagger UI) at `http://localhost:8000/docs`.

---

## Endpoints

### Health check

```bash
curl http://localhost:8000/health
```

Response:
```json
{"status": "ok"}
```

---

### POST /payments - Process a payment

**Request fields:**

| Field | Type | Rules |
|---|---|---|
| card_number | string | 14-19 digits, numeric only |
| expiry_month | integer | 1-12 |
| expiry_year | integer | must be in the future |
| currency | string | GBP, USD, or EUR |
| amount | integer | positive integer, minor units (100 = £1.00) |
| cvv | string | 3-4 digits, numeric only |

**Authorized payment (card ending in odd digit):**
```bash
curl -X POST http://localhost:8000/payments \
  -H "Content-Type: application/json" \
  -d '{
    "card_number": "4111111111111111",
    "expiry_month": 12,
    "expiry_year": 2026,
    "currency": "GBP",
    "amount": 1000,
    "cvv": "123"
  }'
```

Response:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "Authorized",
  "last_four_card_digits": "1111",
  "expiry_month": 12,
  "expiry_year": 2026,
  "currency": "GBP",
  "amount": 1000
}
```

**Declined payment (card ending in even digit):**
```bash
curl -X POST http://localhost:8000/payments \
  -H "Content-Type: application/json" \
  -d '{
    "card_number": "4111111111111112",
    "expiry_month": 12,
    "expiry_year": 2026,
    "currency": "GBP",
    "amount": 1000,
    "cvv": "123"
  }'
```

Response:
```json
{
  "id": "7f3b1c2d-e89b-12d3-a456-426614174000",
  "status": "Declined",
  "last_four_card_digits": "1112",
  "expiry_month": 12,
  "expiry_year": 2026,
  "currency": "GBP",
  "amount": 1000
}
```

**Bank unavailable (card ending in 0):**
```bash
curl -X POST http://localhost:8000/payments \
  -H "Content-Type: application/json" \
  -d '{
    "card_number": "4111111111111110",
    "expiry_month": 12,
    "expiry_year": 2026,
    "currency": "GBP",
    "amount": 1000,
    "cvv": "123"
  }'
```

Response (HTTP 502):
```json
{"detail": "Bank unavailable"}
```

**Rejected - invalid input (card number too short):**
```bash
curl -X POST http://localhost:8000/payments \
  -H "Content-Type: application/json" \
  -d '{
    "card_number": "123",
    "expiry_month": 12,
    "expiry_year": 2026,
    "currency": "GBP",
    "amount": 1000,
    "cvv": "123"
  }'
```

Response (HTTP 422):
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "card_number"],
      "msg": "Value error, Card number must be between 14 and 19 digits"
    }
  ]
}
```

---

### GET /payments/{id} - Retrieve a payment

Use the `id` from the POST response:

```bash
curl http://localhost:8000/payments/550e8400-e29b-41d4-a716-446655440000
```

Response:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "Authorized",
  "last_four_card_digits": "1111",
  "expiry_month": 12,
  "expiry_year": 2026,
  "currency": "GBP",
  "amount": 1000
}
```

**Payment not found (HTTP 404):**
```bash
curl http://localhost:8000/payments/nonexistent-id
```

Response:
```json
{"detail": "Payment not found"}
```

---

## Bank simulator test cards

The simulator behaviour is determined by the last digit of the card number:

| Last digit | Outcome | Gateway response |
|---|---|---|
| 1, 3, 5, 7, 9 (odd) | Authorized | 200 Authorized |
| 2, 4, 6, 8 (even) | Declined | 200 Declined |
| 0 | Bank unavailable | 502 |

---

## Running tests

Tests run without Docker. The bank is fully mocked via
`app.dependency_overrides`.

```bash
make test        # Poetry
make test-venv   # venv
```

Expected output:
```
tests/test_example.py::test_example PASSED
tests/test_payments.py::test_authorized_payment PASSED
tests/test_payments.py::test_declined_payment PASSED
tests/test_payments.py::test_bank_unavailable_returns_502 PASSED
tests/test_payments.py::test_missing_card_number_rejected PASSED
tests/test_payments.py::test_get_existing_payment PASSED
tests/test_payments.py::test_get_nonexistent_payment_returns_404 PASSED
tests/test_payments.py::test_invalid_cvv_rejected PASSED
tests/test_payments.py::test_expired_card_rejected PASSED
9 passed
```

---

## Amount format

All amounts are in **minor currency units** (no decimals):

| Amount value | GBP | USD | EUR |
|---|---|---|---|
| 1 | £0.01 | $0.01 | €0.01 |
| 100 | £1.00 | $1.00 | €1.00 |
| 1050 | £10.50 | $10.50 | €10.50 |
| 10000 | £100.00 | $100.00 | €100.00 |