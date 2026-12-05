# Phases and Progress

Two tracks ran in parallel: the **database track** (SQL) and the **website track** (Flask and React), now fully integrated and deployed.

Legend: [x] done, [ ] to do

## Phase 0: Setup (done)
- [x] Project idea, synopsis, requirement analysis document
- [x] Team plan document and module split
- [x] GitHub repo, `.gitignore`, folder structure
- [x] Supabase organisation and project
- [x] Figma wireframes: 20 screens + 3 state variants

## Phase 1: Database foundation (done)
- [x] `01_admin_base.sql` (Girish): staff, restaurant_table, audit_log, app_setting
- [x] `02_stations.sql` (Diya, drafted by Girish)
- [x] `03_menu_admin.sql` (Girish): menu_item + seed data
- [x] `04_orders_waiter.sql` (Ayush): orders, order_item
- [x] `05_kitchen_tickets.sql` (Diya): kitchen_ticket
- [x] `06_billing_cashier.sql` (Sakshi): bill, payment, promotion
- [x] Tested all schema scripts on Supabase PostgreSQL

## Phase 2: Website skeleton (done)
- [x] Flask app: `create_app`, config, `db.py` (`ThreadedConnectionPool`), error format
- [x] Test route `/test/menu` and `/health` proving database connectivity
- [x] Auth: username login, role check, `@require_role`, keep-alive verification cache
- [x] React app (Vite), router, `AuthContext`, `ProtectedRoute`
- [x] Shared components and design tokens from Figma
- [x] Mock mode (`VITE_USE_MOCKS=true`) and live backend mode (`VITE_USE_MOCKS=false`)
- [x] Login screens 1, 2, 2.1, 3 with role-based redirect

## Phase 3: Module logic and screens (done)
- [x] SQL functions, triggers and views (see `docs/module.md`)
- [x] Flask routes and services across all 4 modules
- [x] React screens wired to live Flask REST API:
  - Girish: screens 16-20, menu and staff management
  - Ayush: screens 4-10
  - Diya: screens 11-12, Stations Management, Kitchen Concurrency Demo
  - Sakshi: screens 13, 14, 14.1, 15, 15.1, Open Bills list

## Phase 4: Integration (done)
- [x] All SQL files (`01`–`09`) deployed in order on shared Supabase database
- [x] Tested every cross-module handoff (open order, add item, send to kitchen, serve, bill, pay, table cleaned)
- [x] Connected all screens (`Admin`, `Waiter`, `Kitchen`, `Cashier`) to live API endpoints (`VITE_USE_MOCKS=false`)
- [x] Resolved response shape, status, currency (`₹` INR), and OCC versioning mismatches

## Phase 5: Security, audit and reports (done)
- [x] `07_security_rls.sql`: policies per role
- [x] `08_audit.sql`: audit triggers on all tables, SHA-256 hash chain, `verify_audit_chain()`
- [x] `09_reports.sql`: dashboard and report views wired to `/dashboard` and `/reports`
- [x] Role checks enforced in Flask (`@require_role`) and PostgreSQL RLS

## Phase 6: Concurrency demos (done)
- [x] Demo scripts in `sql/demos/` (`04_concurrency_demos.sql`, `diya_dirty_read.py`, `diya_double_update.py`)
- [x] Interactive two-waiter concurrency demo screen (`KitchenConcurrencyDemo.jsx`)
- [x] OCC `VERSION_CONFLICT`, `LOCK_TIMEOUT`, and `ALREADY_PAID` handling verified

## Phase 7: Performance and testing (done)
- [x] PostgreSQL `ThreadedConnectionPool` + Supabase Auth token cache (`~7x` faster API responses)
- [x] Automated `pytest` suite (`27` tests passing across health, auth/admin, waiter, kitchen, cashier)
- [x] Production Vite build verified (`0` errors) and deployed live on **Vercel** + **Render**

## Phase 8: Documentation and final delivery (done)
- [x] Final project report with Figma wireframe & live screenshots (`Report/Final_Project_Report.md`)
- [x] Updated README and `docs/` documentation matching the completed codebase
- [x] Live deployment verified (`https://restaurant-flow-six.vercel.app`)
