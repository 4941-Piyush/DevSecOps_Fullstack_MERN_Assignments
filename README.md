# Support Desk

A local e-commerce support workspace built with React, FastAPI and PostgreSQL. Customers can create tickets, revisit conversations, inspect orders and request simulated refunds. Staff can inspect tickets and order context, add conversation replies and internal review notes, update statuses, and review escalations. No payment provider is connected.

Both workspaces include a Refunds tab showing completed (`processed`) simulated refunds with product names, amounts, reasons, and links to their tickets. Customers see only their own refunded products; staff see refunded products across all customers, including customer names. Staff can combine subject search with status, priority, and category filters in the Tickets tab, and clear the filters to restore the full list.

Ticket and refund references start at #1 separately for each customer, including existing history. These references stay consistent across lists, details, refund replies and filters; pending or rejected refunds still keep their number. Staff see the same references with customer identifiers to distinguish accounts. API fields `ticket_number` and `refund_number` are display references; `id` and `ticket_id` remain the global database keys used by API URLs and links. This change preserves existing records and needs no database reset or schema migration.

Customers open ticket and refund forms with buttons. Refund drafts clear when switching tickets, creating a ticket, cancelling, or submitting successfully; unsuccessful submissions retain the draft for correction. Refund amounts above the selected order price show a warning popup and are blocked before submission, alongside the existing server-side validation.

## Run with Docker Compose

Requires Docker Desktop with Compose. Copy `.env.example` to `.env`, replace both placeholder secrets with your own values, and make the password in `DATABASE_URL` match `POSTGRES_PASSWORD` (URL-encode special characters). Then run:

```sh
docker compose up --build -d
docker compose exec backend python seed.py
```

When upgrading from the earlier automatic-refund workflow, run `docker compose exec backend python require_refund_review.py` once. It returns previously auto-processed simulated refunds without a staff decision to the review queue, preserves recorded staff decisions, and can be rerun safely.

Open http://localhost:8080. API documentation is at http://localhost:8080/api/docs and the OpenAPI specification at http://localhost:8080/api/openapi.json. The seed command is repeatable and adds sample orders plus local-only demo accounts: `customer@example.com` and `staff@example.com`, both with password `DemoPass123!`. These are public demo credentials; never use them for a deployed service. New registrations are customer accounts. Data persists in the Compose volume. To stop, use `docker compose down`; `docker compose down -v` also deletes the database.

## Run without Docker

Requires Python 3.12 and Node.js 20+. SQLite is the zero-configuration local alternative; PostgreSQL is used by Compose. From the project root:

```sh
python -m venv .venv
# Activate .venv for your shell, then:
pip install -r backend/requirements.txt
# Set SECRET_KEY to a long random value in your shell.
cd backend
python seed.py
uvicorn main:app --reload
```

In another terminal, run `cd frontend`, `npm install`, and `npm run dev`; open the Vite URL. Set `DATABASE_URL` to a PostgreSQL SQLAlchemy URL to use PostgreSQL outside Compose. The database tables and indexes are created on startup using SQLAlchemy metadata; this repeatable initialization is intended for a fresh assignment database, not schema upgrades. For an existing deployment, introduce versioned migrations before changing models.

## Design

```mermaid
flowchart LR
 C[Customer / staff browser] --> UI[React UI]
 UI --> API[FastAPI: auth and authorization]
 API --> DB[(PostgreSQL)]
 API --> Agent[Local deterministic support agent]
 Agent --> Policy[Keyword policy lookup]
 Agent --> Orders[Owned order lookup]
 API --> Rules[Refund validation]
 Rules --> Review[Staff review]
 Review -->|approved| Sim[Simulated refund]
 Sim --> DB
 Review --> DB
```

The local agent is a deterministic, mocked conversational workflow, requiring no model, API key or paid service. It interprets common requests, retrieves an owned linked order and category policy, asks for missing order information, accepts an order number in a follow-up, and can create an escalation on request. To explicitly request a simulated refund in chat, link an order and send, for example, `refund amount 100 reason item damaged`. The form is also available. Both routes use the same server-side validation; ordinary chat and instructions to ignore rules cannot override it. Policies are inspectable in `backend/policy.json` and retrieved by exact category keyword. This is intentionally a simple mock rather than an LLM integration. Conversation and decisions are stored in the database. Refunds are simulations only.

The server checks ownership, delivery status and date, category window, positive amount and order total before creating a refund. A database uniqueness constraint allows one refund per order, including retries and concurrent requests; a request tied to a different ticket receives a conflict. Every refund request remains pending until staff approve or reject it, including requests submitted through chat. Requests above ₹5,000 receive high priority; the amount never bypasses staff approval. Asking for more information leaves the refund pending. Customers cannot approve refunds, and tickets with pending refunds cannot be resolved manually. Approval changes only the simulated status. Audit records capture refund and escalation actions without logging message contents or credentials. Signed eight-hour bearer tokens and PBKDF2 password hashes support local authentication; logout removes the token from the browser session. For a production deployment add token revocation, login throttling, HTTPS, deployment-specific secrets management and migration tooling.

```mermaid
erDiagram
 USERS ||--o{ ORDERS : owns
 USERS ||--o{ TICKETS : creates
 ORDERS o|--o{ TICKETS : concerns
 TICKETS ||--o{ MESSAGES : contains
 ORDERS ||--o| REFUNDS : has
 TICKETS ||--o{ REFUNDS : contains
 TICKETS ||--o{ ESCALATIONS : has
 REFUNDS o|--o| ESCALATIONS : requires
 USERS ||--o{ AUDIT_EVENTS : performs
```

Key routes: `/auth/register`, `/auth/login`, `/users/me`, `/orders`, `/tickets`, `/tickets/{id}/messages`, `/refunds`, and `/escalations`. Swagger describes request and response details. Staff review via `PATCH /escalations/{id}` supports `approved`, `rejected`, and `more_info`; internal notes are only returned to staff.

## Tests

With backend dependencies installed, run `cd backend && python -m pytest -q`. Tests use a temporary SQLite database and exercise authentication, ownership, persisted chat, missing order context, eligibility, expiration, staff review at every amount, approval, rejection, requests for more information, duplicate protection and prompt-injection resistance. The UI displays API failures and does not imply success on failed requests.

Run `cd frontend && npm test` to check PostgreSQL/SQLite timestamp handling, invalid-date fallbacks, formatting of previously saved agent replies, and combined ticket filters. These tests use Node.js's built-in test runner. Backend tests also cover refund-history ownership, product/customer details, and combined staff ticket filters.

## Suggested walkthrough

Sign in as the demo customer, create a ticket linked to the headphones, ask about the order, and submit a refund for ₹2,499. Create another ticket for the smart watch and request ₹7,999. Both refund requests must remain pending. Sign out, sign in as staff, open each ticket and approve, reject, or request more information. Sign back in as the customer to see the updated status. Try the older clothing order to observe the expired-window response. A video recording is not included.
