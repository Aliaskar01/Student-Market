# Student Market (Student Marketplace)

A responsive university student marketplace web application built for buying and selling secondhand textbooks, electronics, furniture, clothes, and campus essentials — featuring **Keycloak Authentication**, **6-digit Email OTP Verification**, **Clear Field-Level Validation**, and **Peer-to-Peer Buyer–Seller Chat**.

> **Scope Discipline:** Built strictly as a peer-to-peer student classifieds platform. No shopping carts, checkout flows, payment gateways, or delivery orders.

## Tech Stack

- **Frontend:** React 19, TypeScript, Vite 8, Tailwind CSS v4 (`@tailwindcss/vite`), React Router v7, Lucide Icons
- **Backend:** Python 3.14, FastAPI, SQLAlchemy 2.0, Pydantic V2, PyJWT (RS256 JWKS + HS256), bcrypt, cryptography, httpx, WebSockets
- **Identity Provider:** Keycloak 26.0 (auto-imported realm `student-marketplace` & client `student-market-app`)
- **Email Service:** Mailpit in local dev (`http://localhost:8025`) with plug-and-play `STARTTLS` / `SSL` SMTP support for live production servers
- **Database:** PostgreSQL 16 with Alembic migrations + automatic resilient startup initialization (`init_database`)
- **Reverse Proxy:** Nginx single entry point routing `/`, `/api` (HTTP + WebSockets), and `/uploads` (`client_max_body_size 15M`)

## Approved Core Features

- **Keycloak Authentication, Email OTP Registration & Password Reset (`/login`, `/register`, `/forgot-password`):**
  - Strict university email validation (`@kbtu.kz`, `@nu.edu.kz`, `@sdu.edu.kz`, `@kaznu.kz`, `@satbayev.university`, `@iitu.edu.kz`, `@astanait.edu.kz`, `@narxoz.kz`, `@kimep.kz`, `@kimap.kz`, plus `.edu` and `.edu.kz` domains) with instant typo detection (e.g., `@kbta.kz` -> suggests `@kbtu.kz`) and field-level error messages.
  - 6-digit email verification code (`POST /api/auth/register/request-code`, `/verify-code`, `/resend-code`) with 10-minute expiration, 5-attempt limit, and resend cooldown.
  - Self-service 6-digit email **Password Reset** (`POST /api/auth/password-reset/request-code`, `/resend-code`, `/confirm`) that updates credentials in Keycloak (or local DB) and revokes active sessions.
  - Verified accounts are provisioned in **Keycloak** (`emailVerified: true`) and linked to local PostgreSQL `student` profiles (`keycloak_sub`, `email_verified=True`).
  - Login, token refresh, logout, and protected endpoint verification authenticate against Keycloak OIDC + JWKS (`401 Unauthorized` on unauthenticated protected calls).
- **Peer-to-Peer Buyer–Seller Chat (`/chats`):**
  - Strictly isolated 1-to-1 conversations per pair of students (`POST /api/chats/start`, `GET /api/chats`, `GET/POST /api/chats/{id}/messages`).
  - Real-time delivery via authenticated WebSockets (`WS /api/ws/chats`) with graceful polling fallback.
  - Clicking **Contact seller** on any listing opens the conversation with a clickable **Referenced Product Card** (thumbnail/swatch, title, price in `₸`, and link back to `/product/:id`).
  - Fully responsive: two-column desktop view and single-pane mobile view (`375px+`) with back navigation and unread count badges.
- **Marketplace Listings & Discovery:**
  - Auto-seeded categories (`Books`, `Electronics`, `Furniture`, `Clothes`, `Other`), keyword search, price/condition filtering, and sorting (`newest`, `price_asc`, `price_desc`).
  - Listing creation & editing with real multi-photo uploads (`/api/listings/{id}/photos`), status management (`Active`, `Draft`, `Sold`), saved favorites (`/favorites`), listing reports, and active session management (`/profile`).

## Database Tables (Auto-Initialized & Alembic-Migrated)

1. `student` — Student profiles, `keycloak_sub`, `email_verified`, contact info (`telegram_handle`, `phone_number`), and auth metadata.
2. `email_verification` — Pending 6-digit OTP registration codes, expiry, attempt counters, and encrypted pending credentials.
3. `category` — Marketplace categories (auto-seeded if empty).
4. `listing` — Product listings (`Active`, `Draft`, `Sold`).
5. `listing_photo` — Ordered photos attached to listings (`(listing_id, position)` unique).
6. `conversation` — Strictly unique 1-to-1 chat threads per pair of students (`(user1_id, user2_id)` unique with canonical ordering).
7. `message` — Chronological chat messages with optional `listing_id` product reference and `is_read` tracking.
8. `user_session` — Active refresh-token sessions for device tracking and revocation.
9. `favorite` — Saved listings per student (`(student_id, listing_id)` unique).
10. `listing_report` — Moderation reports submitted by authenticated students.

## Quick Start (Local Development)

No `.env` file is required for local development — all environment variables use safe defaults:

```bash
docker compose up -d --build
```

Services available immediately:
- **Student Market App (via Nginx):** `http://localhost` (or `http://localhost:3000` direct Vite dev server)
- **Mailpit Web Inbox (Inspect 6-digit OTP codes):** `http://localhost:8025`
- **Keycloak Admin Console:** `http://localhost:8080` (default `admin` / `admin`, realm `student-marketplace` auto-imported)
- **Backend API & Swagger Docs:** `http://localhost:8000/docs`

## Deploying to a Live Server

The entire stack is environment-driven and ready for a Linux server (IP address or HTTPS domain) with zero code changes:

1. **Create your production environment file:**
   ```bash
   cp .env.example .env
   ```
2. **Edit `.env` with your server settings:**
   - Set `APP_PUBLIC_URL` (e.g., `https://market.yourcampus.kz` or `http://<server-ip>`) and `KC_HOSTNAME` (e.g., `market.yourcampus.kz` or `<server-ip>`).
   - Generate a strong random `SECRET_KEY` and change `POSTGRES_PASSWORD` and `KEYCLOAK_ADMIN_PASSWORD`.
   - Set `CORS_ORIGINS` to your public origin (e.g., `https://market.yourcampus.kz`).
   - Configure real SMTP credentials so students receive 6-digit verification codes in their real inboxes:
     ```env
     SMTP_HOST=smtp.gmail.com        # or smtp-relay.brevo.com / university SMTP
     SMTP_PORT=587                   # 587 for STARTTLS, 465 for SSL
     SMTP_USER=your-smtp-user@domain.com
     SMTP_PASSWORD=your-app-password
     SMTP_FROM=Student Market <noreply@yourdomain.com>
     SMTP_TLS=true
     ```
3. **Launch all services with persistent Docker volumes:**
   ```bash
   docker compose up -d --build
   ```
   - All services run with `restart: unless-stopped`.
   - PostgreSQL data (`postgres_data`) and uploaded listing photos (`uploads_data`) persist across container rebuilds.
   - Nginx serves the app on port `${APP_PORT:-80}` with `15M` upload limits, proxying `/api` (including WebSocket `/api/ws/chats`) and `/uploads` cleanly over relative URLs.
   - If terminating TLS in front of Nginx (e.g., Caddy, Traefik, Cloudflare, or host Nginx with Let's Encrypt), forward `X-Forwarded-Proto: https` and `X-Forwarded-For`; Keycloak (`KC_PROXY_HEADERS=xforwarded`) and frontend WebSockets (`wss://`) adapt automatically.

## Running Tests & Verification

Backend test suite (university email validation, OTP flow, Keycloak integration, listings, and buyer–seller chat isolation):

```bash
docker compose exec backend python -m pytest tests/test_api.py -v
```

Frontend TypeScript check & production bundle build:

```bash
cd frontend
npm run build
```

## Team & AI Disclosure

- **Team (Group 4):** Yeszhanov Aliaskar (PM), Zhakanov Bolat (DEV), Khamitov Aibar (UX), Madeniyetov Azamat (QA).
- **AI Disclosure:** Generative AI assisted with code scaffolding, infrastructure configuration, and documentation wording; all architectural decisions and scope boundaries follow the approved course guidelines.
