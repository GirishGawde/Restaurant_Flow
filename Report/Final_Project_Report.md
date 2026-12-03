# Restaurant Table & Kitchen Order Flow Simulator
## A Concurrency-Driven Restaurant Order, Kitchen & Billing Management System

**Course:** Database Management Systems (DBMS) Lab — Semester 5  
**Project Title:** Restaurant Table & Kitchen Order Flow Simulator  
**Team Members & Module Ownership:**
- **Girish** — Module 1: Admin, Authentication, Security (RLS), Audit Trail & Reporting
- **Ayush** — Module 2: Waiter Floor Map, Order Lifecycle & Optimistic/Pessimistic Concurrency
- **Diya** — Module 3: Kitchen Stations, Kitchen Display System (KDS) & Ticket Workflow
- **Sakshi** — Module 4: Cashier Billing, Promotions, Split Payments & Double-Close Prevention

---

## Table of Contents
1. [Executive Summary](#1-executive-summary)
2. [Problem Statement & Objectives](#2-problem-statement--objectives)
3. [Technology Stack](#3-technology-stack)
4. [System Architecture & Module Design](#4-system-architecture--module-design)
5. [Database Design, Schema & Security](#5-database-design-schema--security)
6. [Concurrency Control & Transaction Isolation](#6-concurrency-control--transaction-isolation)
7. [UI/UX Wireframe (Figma)](#7-uiux-wireframe-figma)
8. [Application Screenshots (Live System)](#8-application-screenshots-live-system)
9. [Verification, Testing & Performance Engineering](#9-verification-testing--performance-engineering)
10. [Conclusion & Future Enhancements](#10-conclusion--future-enhancements)

---

## 1. Executive Summary

The **Restaurant Table & Kitchen Order Flow Simulator** is a full-stack, database-centric web application modeling the complete dine-in restaurant lifecycle: seating guests at tables, building and editing draft orders, dispatching items to kitchen stations, tracking preparation stages, generating bills with promotions, processing single or split payments, and maintaining a tamper-evident audit trail for management.

Unlike typical CRUD applications that rely solely on application-level validation, this project solves real-world **multi-user database concurrency anomalies** directly inside **PostgreSQL** using explicit transaction isolation levels (`READ COMMITTED`, `REPEATABLE READ`, `SERIALIZABLE`), row-level locking (`SELECT ... FOR UPDATE`, `NOWAIT`, lock timeouts), optimistic concurrency versioning (`version` column), database triggers, and a cryptographic SHA-256 hash-chained `audit_log`.

---

## 2. Problem Statement & Objectives

### 2.1 Problem Statement
In a busy dine-in restaurant, multiple waiters, chefs, cashiers, and managers operate concurrently on shared database records. Naive or uncoordinated applications suffer from critical database anomalies:
- **Lost Update:** Two waiters simultaneously add or modify items on the same table's order, causing one waiter's changes to overwrite the other's.
- **Dirty Read:** The kitchen begins preparing an unconfirmed or rolled-back draft order item.
- **Non-Repeatable Read:** A promotion/discount calculation reads an order subtotal that changes mid-transaction.
- **Phantom Read:** A manager's sales report observes inconsistent counts while concurrent orders close mid-report.
- **Deadlock:** Two sessions acquire locks on two orders in opposite sequences (e.g., merging orders).
- **Double Close / Double Payment:** Two cashiers attempt to settle and close the same bill at the same time.

### 2.2 Project Objectives
1. Design a normalised relational schema (`11` core tables across `4` modules) enforcing strict referential integrity and state transitions.
2. Implement database-level concurrency controls (Optimistic Concurrency Control, pessimistic row locks, lock ordering, and strict SQL isolation levels).
3. Automate cross-module state handoffs using PostgreSQL PL/pgSQL triggers and stored procedures.
4. Enforce role-based security via both Supabase Row Level Security (RLS) policies and Flask `@require_role` middleware.
5. Provide real-time operational views (Manager Dashboard, Reports, Kitchen Board, Waiter Table Map, Cashier Open Bills) and a verifiable SHA-256 audit log.

---

## 3. Technology Stack

| Layer | Technology / Library | Purpose & Architectural Justification |
|---|---|---|
| **Frontend** | **React `18.3` + Vite `6.0` + React Router `6.28`** | Modular Single Page Application (SPA) with role-protected routes (`Admin`, `Waiter`, `Chef`, `Cashier`), live polling (`10s` interval), and custom responsive CSS tokens matching the Figma design system. |
| **Backend API** | **Python Flask `3.x` + Flask-CORS** | Lightweight REST API layer enforcing role-based authorization (`@require_role`), input validation, structured error responses (`409 Conflict`, `422 Validation`), and transaction orchestration. |
| **Database Driver & Pooling** | **`psycopg2-binary` (`ThreadedConnectionPool`)** | **Key Architectural Choice:** Standard HTTP REST clients (like Supabase JS) cannot span multi-statement transactions or set per-transaction SQL isolation levels (`REPEATABLE READ` / `SERIALIZABLE`) or hold `FOR UPDATE` row locks. Using `psycopg2` over Supabase's Session Pooler (port `5432`) with a thread-safe connection pool provides full ACID transaction control and low-latency connection reuse. |
| **Database Engine** | **Supabase (PostgreSQL)** | Hosts normalised tables, PL/pgSQL triggers/functions, analytical views, Row Level Security (RLS) policies, and `pgcrypto` SHA-256 hashing. |
| **Authentication** | **Supabase Auth (JWT Bearer Tokens)** | Secure password storage & JWT issuance (`/auth/v1/token`), paired with username-to-email lookup in `staff` and a keep-alive verification cache on Flask. |
| **Design & Prototyping** | **Figma** | `20` numbered UI screens plus `3` concurrency/conflict state variants. |
| **Testing & VCS** | **`pytest` + Git / GitHub** | `27` automated unit/integration tests covering health, auth, waiter OCC, kitchen transitions, and cashier settlement. |

---

## 4. System Architecture & Module Design

### 4.1 High-Level Architecture

```mermaid
flowchart LR
    B["React SPA Browser\n(Admin · Waiter · Chef · Cashier)"] -->|"HTTPS JSON + Bearer JWT"| F["Flask REST API\n(Routes + @require_role)"]
    F -->|"HTTPS Keep-Alive"| SA["Supabase Auth\n(JWT Verification)"]
    F -->|"psycopg2 ThreadedConnectionPool\n(Port 5432 · Isolation & Row Locks)"| PG["Supabase PostgreSQL\n(Tables · Triggers · Views · RLS · Audit)"]
```

### 4.2 Module Ownership & Handoff Pipeline

| Module | Owner | Owned Tables | Core Capabilities |
|---|---|---|---|
| **Module 1: Admin, Auth & Security** | Girish | `staff`, `restaurant_table`, `menu_item`, `audit_log`, `app_setting` | Staff & menu management, role-based access, live Manager Dashboard, Sales Reports, SHA-256 hash-chained Audit Log & verification. |
| **Module 2: Waiter & Orders** | Ayush | `orders`, `order_item` | Table floor map, seating guests, draft cart, Send to Kitchen, OCC version checks, pessimistic order locks (`FOR UPDATE`), order merging, Mark Table Clean. |
| **Module 3: Kitchen** | Diya | `station`, `kitchen_ticket` | Station routing (`Grill`, `Cold`, `Oven`, `Bar`), KDS board columns (`New`, `Preparing`, `Ready`, `Done`), single-step status state machine, issue reporting. |
| **Module 4: Cashier & Billing** | Sakshi | `bill`, `payment`, `promotion` | Open bills queue, automatic subtotal recalculation, promo validation (`STAFF10`, `WELCOME5`), single & split payments, printable receipts, double-close lock. |

#### Automated Cross-Module Database Handoffs
1. **Order Opened $\rightarrow$ Bill Created:** Opening an order in Module 2 triggers `bill` row creation in Module 4; any draft item quantity update automatically recalculates `bill.subtotal` and `bill.total_amount`.
2. **Send to Kitchen $\rightarrow$ Station Tickets:** Transitioning `order_item.status` from `draft` to `sent` fires `trg_create_ticket_for_item`, automatically inserting a `kitchen_ticket` routed to the dish's `station_id`.
3. **All Tickets Served $\rightarrow$ Order Served:** Marking the final ticket `served` triggers `check_order_all_served`, updating `orders.status = 'served'` so the waiter can request the bill.
4. **Bill Paid $\rightarrow$ Order Closed & Cleaning Alert:** Full payment sets `bill.status = 'paid'`, firing `trg_close_order_on_paid` to set `orders.status = 'closed'` and `restaurant_table.status = 'needs_cleaning'`.

---

## 5. Database Design, Schema & Security

### 5.1 Entity-Relationship Diagram

```mermaid
erDiagram
    staff ||--o{ orders : "waiter_id"
    staff ||--o{ payment : "received_by"
    staff ||--o{ audit_log : "changed_by"
    restaurant_table ||--o{ orders : "table_id"
    station ||--o{ menu_item : "station_id"
    station ||--o{ kitchen_ticket : "station_id"
    orders ||--|{ order_item : "order_id"
    menu_item ||--o{ order_item : "item_id"
    order_item ||--o| kitchen_ticket : "order_item_id"
    orders ||--|| bill : "order_id"
    promotion ||--o{ bill : "promo_id"
    bill ||--o{ payment : "bill_id"
```

### 5.2 SQL Migration Pipeline (`sql/`)
All schema objects are reproducible by executing the numbered scripts in `sql/` sequentially:
- `01_admin_base.sql` — `staff`, `restaurant_table`, `audit_log`, `app_setting`, `current_staff_role()`.
- `02_stations.sql` — `station` table (`Grill`, `Cold`, `Oven`, `Bar`) with target prep times.
- `03_menu_admin.sql` — `menu_item` catalogue with `active`, `sold_out`, and `inactive` states.
- `04_orders_waiter.sql` — `orders`, `order_item`, `version`-checked mutations, `v_table_map`, `v_my_orders`.
- `05_kitchen_tickets.sql` — `kitchen_ticket`, triggers (`create_ticket_for_item`, `cancel_ticket_for_item`), `v_kitchen_board`, `v_kitchen_load`.
- `06_billing_cashier.sql` — `bill`, `payment`, `promotion`, `record_payment`, `confirm_split_payment`, `close_order_on_paid` trigger.
- `07_security_rls.sql` — PostgreSQL Row Level Security policies scoped by `current_staff_role()`.
- `08_audit.sql` — `audit_trigger_fn()` across all tables + `verify_audit_chain()` cryptographic SHA-256 verification.
- `09_reports.sql` — Analytical views (`v_table_status`, `v_active_orders`, `v_sales_by_day`, `v_best_sellers`, `v_waiter_performance`, `v_table_turnover`, `v_order_history`).

---

## 6. Concurrency Control & Transaction Isolation

Concurrency control is the centerpiece of this DBMS implementation. Each anomaly is demonstrated and resolved in `sql/demos/` and enforced in live API endpoints:

| Anomaly / Scenario | Concurrency Mechanism & Fix | Behavior Observed |
|---|---|---|
| **Lost Update** (Two waiters editing one order) | **Optimistic Concurrency Control (`orders.version`)** + **`SELECT ... FOR UPDATE`** | Every mutation passes `expected_version`. If another waiter modified the order first, PostgreSQL rejects the stale update and Flask returns **HTTP `409 VERSION_CONFLICT`**, prompting a refresh. |
| **Pessimistic Lock Wait** (Long edit protection) | **`SET LOCAL lock_timeout = '30s'` + `FOR UPDATE NOWAIT`** | Acquiring an explicit lock blocks conflicting writers or raises `LOCK_TIMEOUT` cleanly. |
| **Dirty Read** (Kitchen seeing draft items) | **`READ COMMITTED`** isolation + `draft` $\rightarrow$ `sent` boundary | Kitchen views (`v_kitchen_board`) only see committed tickets created upon `Send to Kitchen`; uncommitted drafts never reach chefs. |
| **Non-Repeatable Read** (Promo calculation race) | **`REPEATABLE READ`** isolation | Ensures bill subtotal and promotion math evaluate a consistent point-in-time snapshot. |
| **Phantom Read** (Reports during live billing) | **`SERIALIZABLE`** isolation | Prevents new concurrent closed orders from skewing summary totals mid-report. |
| **Deadlock** (Merging two active tables/orders) | **Canonical Lock Ordering (`LEAST` / `GREATEST` `order_id` first)** | Locks lower `order_id` before higher `order_id` so circular wait conditions cannot occur. |
| **Double Close / Double Pay** (Two cashiers billing same order) | **`SELECT ... FOR UPDATE` on `bill` + status check (`BL001`) + `audit_log`** | Second cashier is blocked with **HTTP `409 ALREADY_PAID`**, and the rejected attempt is recorded in a separate audit transaction so it persists even though the payment rolls back. |

---

## 7. UI/UX Wireframe (Figma)

The visual layout and interaction states were designed first in Figma across 20 numbered screens and 3 state variants. Below is the core **Waiter Order Flow & Concurrency Conflict Wireframe** (covering Table Map, Open New Order, Menu Browser, Conflict & Lock Wait Dialogs, Apply Discount, and My Orders):

![Figma Wireframe — Waiter Order Flow and Concurrency States](images/wireframe.png)

---

## 8. Application Screenshots (Live System)

The screenshots below were captured directly from the live React + Flask + Supabase PostgreSQL application.

### 8.1 Authentication & Role Selection (Module 1)
Role-based sign-in screen validating username, role tile match (`Admin`, `Cashier`, `Waiter`, `Kitchen Staff`), and Supabase JWT authentication:

![Screen 01 — Staff Sign In](images/01_login.png)

### 8.2 Manager Dashboard, Menu Management, Reports & Audit Log (Module 1)
Live Manager Dashboard connected to `v_table_status`, `v_active_orders`, and `v_kitchen_load` showing real-time floor counts (`18` tables) and zero-delay status updates:

![Screen 16 — Manager Dashboard](images/02_admin_dashboard.png)

Menu Management screen displaying dishes, kitchen station routing (`Cold`, `Oven`, `Grill`, `Bar`), prices in INR (`₹`), and availability status (`Active`, `Inactive`):

![Screen 17 — Menu Management](images/03_admin_menu.png)

Sales & Performance Reports querying `v_sales_by_day`, `v_best_sellers`, and `v_waiter_performance` with SVG visualization and CSV export:

![Screen 19 — Sales & Performance Reports](images/04_admin_reports.png)

Tamper-evident Audit Log showing live `INSERT`/`UPDATE` triggers (`payment`, `bill`, `orders`, `restaurant_table`) with `Old Value` / `New Value` JSON snapshots and SHA-256 chain verification:

![Screen 20 — Order Change History & Audit Log](images/05_admin_audit.png)

### 8.3 Waiter Floor Operations & Menu Browser (Module 2)
Waiter Table Map showing live table states (`Free`, `Occupied`, `Needs Cleaning`) across `Main Hall`, `Terrace`, `Private Room`, and `Bar`:

![Screen 04 — Waiter Table Map](images/06_waiter_tables.png)

Waiter Menu Browser allowing category filtering, keyword search, INR (`₹`) pricing, and draft order building before dispatching to the kitchen:

![Screen 06 — Waiter Menu Browser](images/07_waiter_menu.png)

### 8.4 Kitchen Display System (Module 3)
Kitchen Display Board grouped into `New`, `Preparing`, `Ready to serve`, and `Done` columns with station filters and 10-second live refresh:

![Screen 11 — Kitchen Display Board](images/08_kitchen_board.png)

### 8.5 Cashier Billing & Settlement (Module 4)
Cashier Open Bills queue connected to `/bills/open`, ready for single-payer or split-bill checkout, promotions, and receipt printing:

![Cashier — Open Bills List](images/09_cashier_bills.png)

---

## 9. Verification, Testing & Performance Engineering

### 9.1 Automated Test Suite (`pytest`)
All `27` backend unit and integration tests pass against the live Flask + PostgreSQL stack (`12.79s`):
- `test_health.py` (`2` tests) — Health check and DB connectivity.
- `test_auth_admin.py` (`3` tests) — Validation and auth enforcement on password recovery & menu routes.
- `test_waiter.py` (`10` tests) — Auth enforcement, OCC `expected_version` rejection, order opening & dispatch validation.
- `test_kitchen.py` (`3` tests) — Kitchen board, station, and ticket transition state-machine guards.
- `test_cashier.py` (`9` tests) — Promo checks, open bills listing, payment method/amount/cash validation, empty split checks, and daily summary.

### 9.2 Frontend Production Build
Verified with `npm --prefix frontend run build` (`vite build`): **`91` modules transformed cleanly with `0` build errors**.

### 9.3 Connection & Latency Optimization
Because Supabase hosts PostgreSQL remotely, opening a new TCP/TLS connection and querying Supabase Auth over HTTPS on every single button click initially caused `~2.5s–5s` latency per action. Two key optimizations were engineered:
1. **`psycopg2.pool.ThreadedConnectionPool`** in `backend/app/db.py` with TCP keepalives and stale-socket recovery, eliminating repeated `~760ms` TLS handshakes while preserving per-transaction isolation levels and `rollback()` cleanup.
2. **HTTP Keep-Alive (`requests.Session`) + Short-Lived Token Cache** in `backend/app/auth.py` with automatic cache invalidation on staff role/status edits, reducing repeated `GET /tables` latency from **`2,773 ms` down to `376–402 ms`** (**~7× faster**).

### 9.4 Cryptographic Audit Chain Verification
Executing `verify_audit_chain()` via `/audit-log/verify` recomputes every SHA-256 hash sequentially (`GENESIS` $\rightarrow$ latest `log_id`) and verified **`237` audit rows** intact with zero tampering detected.

---

## 10. Conclusion & Future Enhancements

### Conclusion
The **Restaurant Table & Kitchen Order Flow Simulator** successfully demonstrates how relational database theory translates into reliable multi-user software. By placing concurrency control, state-machine validation, cross-module triggers, row-level security, and cryptographic auditing inside PostgreSQL while coordinating transactions through Flask and `psycopg2`, the system prevents lost updates, dirty reads, deadlocks, and double payments across all four operational roles.

### Future Enhancements
- Replace 10-second polling on the Kitchen Display and Manager Dashboard with **Supabase Realtime / WebSockets** for sub-second push updates.
- Add a dedicated **Promotion Management** screen for Admins to create/expire discount codes dynamically.
- Integrate real-time inventory deduction triggers when dishes are marked `sent` in the kitchen.
