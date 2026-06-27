# Design Decisions

## Architecture Overview

```
Merchant → Payment Gateway (port 8000) → Bank Simulator (port 8080)
```

The gateway sits between the merchant and the acquiring bank. It validates
requests, forwards valid ones to the bank, stores outcomes, and returns a
clean response to the merchant.

## Three-Status Model

![Activity diagram](images/payment_gateway_activity_diagram.png)

| Status | Who decides | HTTP response |
|---|---|---|
| Rejected | Gateway | 422 - invalid input, bank never called |
| Authorized | Bank | 200 - bank approved |
| Declined | Bank | 200 - bank declined |

The key distinction: **Rejected is a gateway decision. Declined is a bank
decision.** They happen at completely different layers. A rejected payment
never reaches the bank.

## Key Design Decisions

### 502 vs 503 for bank unavailability
When the bank returns 503, the gateway returns **502 Bad Gateway** to the
merchant. 503 means "I am unavailable." 502 means "my upstream failed." The
gateway itself is running fine; the bank is the one that is down. 502 is
the semantically correct response.

### Separate PaymentRequest, PaymentResponse, and StoredPayment models
Each model has one responsibility (Single Responsibility Principle):
- `PaymentRequest` - validates merchant input
- `PaymentResponse` - defines what the merchant sees
- `StoredPayment` - internal storage, includes `authorization_code`

The `authorization_code` from the bank is stored internally but never
returned to the merchant. Storage concerns and API concerns are kept
separate.

### expiry_month and expiry_year as separate fields
The merchant API accepts `expiry_month` (int, 1-12) and `expiry_year` (int)
as separate fields, validated independently and as a combination. The bank
simulator expects a combined `MM/YYYY` string; this conversion happens
inside `bank_client.py`, not in the models.

### In-memory storage
A plain Python dict keyed by UUID. The spec explicitly states no real
database is needed. The store lives at module level and persists for the
lifetime of the process.

### UUID4 for payment IDs
Simple, standard, no coordination required.

### Dependency injection for BankClient
The bank client is injected into the route via FastAPI's `Depends()` rather
than instantiated directly. This decouples the route from the HTTP client
implementation and makes testing clean; tests override the dependency
without touching route code. This is the Dependency Inversion Principle in
practice.

### Invalid requests are rejected at the gateway layer
Pydantic validates all fields before the route handler executes. The bank's
own 400 validation response is therefore unreachable in normal operation;
our gateway catches bad input first.

## SOLID Principles Applied

- **Single Responsibility Principle** - each file has one job: `models.py`
  defines data shapes, `bank_client.py` handles bank communication,
  `app.py` handles routing and orchestration.
- **Open/Closed Principle** - adding a new supported currency requires
  adding one string to `SUPPORTED_CURRENCIES`. No existing code changes.
- **Liskov Substitution Principle** - `PaymentStatus(str, Enum)` is
  substitutable as a plain string anywhere a string is expected.
- **Interface Segregation Principle** - `PaymentRequest` and
  `PaymentResponse` are separate. The merchant only sees fields relevant
  to them.
- **Dependency Inversion Principle** - routes depend on an injected
  abstraction, not a hardcoded `BankClient` instance.

## Observability

- Structured logging on every incoming payment request
- Structured logging on every bank response
- Log fields: `payment_id`, `last_four_card_digits`, `currency`, `amount`, `status`
- `/health` endpoint returns `{"status": "ok"}` for liveness checks
- Logging configured at `INFO` level in `main.py`

## What I Would Add in Production

### Idempotency key
Accept an `Idempotency-Key` header on `POST /payments` and return cached
results for duplicate requests. This prevents double-charging when merchants
retry after a network failure.

```python
@app.post("/payments", response_model=PaymentResponse)
async def process_payment(
    request: PaymentRequest,
    idempotency_key: str | None = Header(default=None),
    bank_client: BankClient = Depends(get_bank_client),
):
    if idempotency_key and idempotency_key in idempotency_store:
        return idempotency_store[idempotency_key]
    # ... process payment as normal
    idempotency_store[idempotency_key] = response
    return response
```

### Atomic transaction between bank call and storage
In the current implementation, if the bank approves a payment but the
storage write fails, the merchant receives no response and may retry,
risking a duplicate charge. In production this would be solved via an
outbox pattern: write a pending record before calling the bank, then
update it on the bank response. This guarantees no approved payment is
lost even if the process crashes mid-flight.

```python
async def process_payment(request, bank_client):
    payment_id = str(uuid.uuid4())

    # Write pending record BEFORE calling the bank
    payments_store[payment_id] = StoredPayment(
        id=payment_id,
        status=PaymentStatus.PENDING,
        ...
    )

    # Call the bank
    bank_response = await bank_client.process_payment(...)

    # Update the record with the final status
    payments_store[payment_id].status = (
        PaymentStatus.AUTHORIZED
        if bank_response["authorized"]
        else PaymentStatus.DECLINED
    )
```

If the process crashes between the bank call and the status update, the
pending record acts as a recovery signal. A background job can detect
stale pending records and reconcile them against the bank.

### Persistent storage
Replace the in-memory dict with a real database (PostgreSQL). In-memory
storage is lost on every restart.

```python
class Payment(Base):
    __tablename__ = "payments"
    id = Column(String, primary_key=True)
    status = Column(String, nullable=False)
    last_four_card_digits = Column(String, nullable=False)
    expiry_month = Column(Integer, nullable=False)
    expiry_year = Column(Integer, nullable=False)
    currency = Column(String, nullable=False)
    amount = Column(Integer, nullable=False)
    authorization_code = Column(String, nullable=True)
```

### Retry with exponential backoff and jitter
Retry transient bank failures before returning 502, rather than failing
immediately on the first 503.

Plain exponential backoff waits a fixed amount between retries (1s, 2s, 4s).
The problem: if many merchants hit the bank simultaneously and it goes down,
they all retry at exactly the same intervals, slamming the bank in a
synchronised wave. This is the thundering herd problem.

Jitter adds a small random component to each wait, spreading retries out
over time so the bank recovers rather than getting hit again immediately.

```python
import asyncio
import random

async def process_payment_with_retry(bank_client, payload, retries=3):
    for attempt in range(retries):
        try:
            return await bank_client.process_payment(**payload)
        except BankUnavailableError:
            if attempt == retries - 1:
                raise
            wait = (2 ** attempt) + random.uniform(0, 1)
            await asyncio.sleep(wait)  # ~1.3s, ~2.7s, ~4.5s
```

### Authentication
API key header to identify and authorise merchants. Every request must
carry a valid key.

```python
from fastapi.security.api_key import APIKeyHeader

api_key_header = APIKeyHeader(name="X-API-Key")

async def verify_api_key(api_key: str = Depends(api_key_header)):
    if api_key not in VALID_API_KEYS:
        raise HTTPException(status_code=401, detail="Invalid API key")
```

### Rate limiting
Prevent abuse and protect the bank from request floods.

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@app.post("/payments")
@limiter.limit("100/minute")
async def process_payment(request: Request, ...):
    ...
```

### Custom error responses
Strip the `input` field from 422 responses so card data is never echoed
back to the caller. Prevents information leakage.

```python
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={"detail": [
            {"field": e["loc"][-1], "message": e["msg"]}
            for e in exc.errors()
        ]},
    )
```

### Metrics
Expose a `/metrics` endpoint (Prometheus) tracking request counts, latency,
and bank response rates. Metrics only matter if they answer a specific
question about system health.

```python
from prometheus_fastapi_instrumentator import Instrumentator

Instrumentator().instrument(app).expose(app)
```

### Containerisation
The API itself is not yet containerised. In production a `Dockerfile`
would wrap the FastAPI app and gunicorn, allowing deployment to any
container platform (AWS ECS, Kubernetes, Railway, Render).

The API already uses `host="0.0.0.0"` in `main.py`, which is a prerequisite
for container deployment; it accepts connections from any network interface,
not just localhost.

```dockerfile
FROM python:3.13-slim
WORKDIR /app
COPY . .
RUN pip install poetry && poetry install --no-dev
CMD ["gunicorn", "payment_gateway_api.app:app", \
     "--workers", "4", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--bind", "0.0.0.0:8000"]
```

In production, `workers` would be tuned based on available CPU cores.
A common starting point is `(2 x CPU cores) + 1`. The `UvicornWorker`
class is required because FastAPI is async; gunicorn alone uses sync
workers which are incompatible with async route handlers.

---

For test projections of each production feature above, see
[TESTING_PRODUCTION.md](TESTING_PRODUCTION.md).