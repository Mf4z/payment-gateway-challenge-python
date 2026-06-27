# Payment Gateway API

A payment gateway API built with FastAPI that sits between a merchant and an acquiring bank.

## Demo
![Demo](docs/images/gateway-demo.gif)
## Tests passing
![Tests passing](docs/images/tests.png)

## Routes
![Tests passing](docs/images/routes.png)
## Architecture

```
Merchant → Payment Gateway (port 8000) → Bank Simulator (port 8080)
```

![Sequence diagram](docs/images/sequence_diagram.svg)

Three outcomes:
- **Authorized** - bank approved the payment
- **Declined** - bank declined the payment
- **Rejected** - gateway rejected before calling the bank (invalid input)

## Project Structure

```
├── main.py                        # Entry point - boots uvicorn with logging
├── Makefile                       # Dual targets: Poetry (reviewer) + venv (local)
├── pyproject.toml                 # Poetry dependencies
├── requirements.txt               # pip/venv dependencies
├── docker-compose.yml             # Starts Mountebank bank simulator
├── imposters/                     # Bank simulator config - do not modify
├── docs/
│   ├── images/
│   │   ├── sequence_diagram.svg   # Architecture sequence diagram
│   │   ├── activity_diagram.png   # UML activity diagram
│   │   ├── routes.png             # Routes
│   │   ├── tests.png              # Test suite run
│   │   └── gateway-demo.gif       # Live curl demo
│   ├── DESIGN.md                  # Architecture and design decisions
│   ├── USAGE.md                   # Curl examples and practical usage guide
│   └── TESTING_PRODUCTION.md      # Test projections for production features
├── payment_gateway_api/
│   ├── app.py                     # Routes - POST /payments, GET /payments/{id}
│   ├── models.py                  # Pydantic models and validation
│   └── bank_client.py             # HTTP client for bank simulator
└── tests/
    └── test_payments.py           # Full test suite - 8 scenarios
```

## Running the project

### Prerequisites
- Docker (for bank simulator)
- Python 3.11+

### Start the bank simulator
```bash
docker-compose up
```

### Install dependencies and run the API

**With Poetry (recommended for reviewers):**
```bash
make install
make run
```

**With venv (macOS Catalina 10.15 only):**
```bash
make install-venv
make run-venv
```

> Note: venv path required only on macOS Catalina where Poetry incorrectly
> resolves Python 2.7. On all other systems use the Poetry commands above.

API available at: `http://localhost:8000`
Interactive docs at: `http://localhost:8000/docs`

## Running tests

Tests run without Docker. The bank is fully mocked via `app.dependency_overrides`.

```bash
make test        # Poetry
make test-venv   # venv
```

## Endpoints

| Method | Path | Description |
|---|---|---|
| POST | /payments | Process a payment |
| GET | /payments/{id} | Retrieve a previously processed payment |
| GET | /health | Liveness check |

For full curl examples and test cards see [USAGE.md](docs/USAGE.md).

## Bank simulator test cards

| Last digit | Outcome |
|---|---|
| 1, 3, 5, 7, 9 (odd) | Authorized |
| 2, 4, 6, 8 (even) | Declined |
| 0 | 502 Bank unavailable |

## Amount format

All amounts in minor currency units. `1000` = £10.00, `100` = £1.00.

## Further reading

- [DESIGN.md](docs/DESIGN.md) - architecture decisions, SOLID principles, diagrams, and what would be added in production
- [USAGE.md](docs/USAGE.md) - practical usage guide with curl examples
- [TESTING_PRODUCTION.md](docs/TESTING_PRODUCTION.md) - test projections for production features