# TerraFix (TaskEasy Clone)

A backend-only property-maintenance marketplace built with **Django 5.1**, **Django REST Framework**, **MySQL 8.0**, **JWT (`simplejwt`)**, **httpx**, **AWS S3 (`boto3`)**, **Nginx API Gateway**, and **Docker**.

---

## Architecture

```text
Client
  │
  ▼
api_gateway (Nginx :8000, rate-limited)
  ├── /api/v1/auth/*, /api/v1/contractors/*  ──► contractor_service (:8001) ──► contractor_db (MySQL 8.0)
  └── /api/v1/bookings/*, /customers/*, /properties/* ──► booking_service (:8002) ──► booking_db (MySQL 8.0)
                                                               │
                                                               └──HTTP (httpx + X-Service-Token)──► contractor_service
```

### Key Engineering Highlights
- **Microservice isolation:** Separate Django projects, virtual environments, and MySQL databases. Bookings store `assigned_contractor_id` as a plain integer (no cross-service DB foreign keys).
- **Hybrid duplicate-booking prevention (MySQL 8.0):** Stored `GeneratedField` (`active_lock`: `1` when active, `NULL` when `CANCELLED`) paired with `UniqueConstraint(property, service_type, scheduled_date, active_lock)` plus serializer/service validation—blocking concurrent duplicates while permitting unlimited cancellations and rebooking.
- **Concurrency-safe assignment:** `assign_contractor` uses `transaction.atomic()` + `select_for_update()` to lock the booking row, reserves the top contractor via `ContractorClient`, logs `BookingStatusHistory`, and executes a compensating availability release on failure.
- **Status state machine:** Enforces valid transitions (`PENDING → ASSIGNED → CONTRACTOR_EN_ROUTE → IN_PROGRESS → COMPLETED`, with `CANCELLED` permitted before work starts) with full audit history.
- **Server-side pricing:** Computes `base_price × size_multiplier` (`SMALL=1.0`, `MEDIUM=1.5`, `LARGE=2.0`) on the backend so clients cannot tamper with prices.
- **Media uploads:** Validates extensions (`.pdf`, `.jpg`, `.jpeg`, `.png`) and file size (≤ 5 MB), generating collision-free UUID S3 keys via `boto3`.
- **Service-to-service security:** Public endpoints use Bearer JWT (`simplejwt`), while internal contractor lookup/availability endpoints accept constant-time `X-Service-Token`.

---

## Project Structure

```text
taskeasy/
├── api_gateway/            # Nginx reverse proxy & rate limiting (:8000)
├── contractor_service/     # Contractors, availability, auth, S3 media (:8001)
├── booking_service/        # Customers, properties, bookings, state machine, httpx client (:8002)
├── docker-compose.yml      # Full 5-container stack (gateway + 2 services + 2 MySQL DBs)
└── README.md
```

---

## Quick Start (Docker Compose)

```powershell
docker compose up --build
```

Gateway runs at `http://localhost:8000` (health check: `GET /health`).

---

## Local Development Setup (Windows PowerShell)

Each service uses its own virtual environment and MySQL database (`contractor_db` and `booking_db`).

```powershell
# 1. Contractor Service
cd contractor_service
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements\local.txt
copy .env.example .env   # Fill SECRET_KEY, DB_PASSWORD, INTERNAL_SERVICE_TOKEN
python manage.py migrate
pytest
python manage.py runserver 8001

# 2. Booking Service (new terminal)
cd booking_service
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements\local.txt
copy .env.example .env   # Use matching SECRET_KEY & INTERNAL_SERVICE_TOKEN
python manage.py migrate
pytest
python manage.py runserver 8002
```

---

## API Endpoints (`/api/v1/`)

### Auth (Both Services)
| Method | Endpoint | Description | Auth |
|---|---|---|---|
| `POST` | `/api/v1/auth/register/` | Register user & return JWT tokens | Public |
| `POST` | `/api/v1/auth/login/` | Obtain access + refresh JWT tokens | Public |
| `POST` | `/api/v1/auth/refresh/` | Refresh access JWT token | Public |

### Contractor Service
| Method | Endpoint | Description | Auth |
|---|---|---|---|
| `GET/POST` | `/api/v1/contractors/` | List (paginated) or create contractor | Bearer JWT |
| `GET/PUT/PATCH/DELETE` | `/api/v1/contractors/{id}/` | Retrieve, update, or delete contractor | Bearer JWT |
| `GET` | `/api/v1/contractors/available/?city=&service_type=` | Lookup active available contractors | JWT or `X-Service-Token` |
| `PATCH` | `/api/v1/contractors/{id}/availability/` | Toggle `is_available` | JWT or `X-Service-Token` |
| `POST` | `/api/v1/contractors/{id}/documents/` | Upload document to S3 | Bearer JWT |
| `POST` | `/api/v1/contractors/{id}/photos/` | Upload work photo to S3 | Bearer JWT |
| `GET` | `/health/` | Service health check | Public |

### Booking Service
| Method | Endpoint | Description | Auth |
|---|---|---|---|
| `GET/POST` | `/api/v1/customers/` | List or create customers | Bearer JWT |
| `GET` | `/api/v1/customers/{id}/bookings/` | Customer booking history | Bearer JWT |
| `GET/POST` | `/api/v1/properties/` | List or create properties | Bearer JWT |
| `GET/POST` | `/api/v1/bookings/` | List (paginated) or create booking | Bearer JWT |
| `GET` | `/api/v1/bookings/{id}/` | Retrieve booking + status history | Bearer JWT |
| `POST` | `/api/v1/bookings/{id}/assign/` | Atomically assign available contractor | Bearer JWT |
| `PATCH` | `/api/v1/bookings/{id}/status/` | Transition booking status | Bearer JWT |
| `POST` | `/api/v1/bookings/{id}/cancel/` | Cancel booking & release contractor | Bearer JWT |
| `GET` | `/health/` | Service health check | Public |
