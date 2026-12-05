# File Structure

```
Restaurant_Order_Flow/
├── README.md
├── database.sql
├── .gitignore
├── Report/                       final project report & live screenshots
│   ├── Final_Project_Report.md
│   └── images/                   wireframe.png + 01_login.png .. 09_cashier_bills.png
├── docs/                         project documents (this folder)
│   ├── project.md  module.md  phases.md  filestructure.md
│   ├── database.md  api.md  screens.md  setup.md
│   ├── github-workflow.md  decisions.md
│   ├── Team_Work_Plan_and_Implementation_Guide.docx
│   └── figma/                    exported Figma wireframes
│
├── sql/                          database scripts, run in numeric order
│   ├── 01_admin_base.sql         Girish
│   ├── 02_stations.sql           Diya
│   ├── 03_menu_admin.sql         Girish
│   ├── 04_orders_waiter.sql      Ayush
│   ├── 05_kitchen_tickets.sql    Diya
│   ├── 06_billing_cashier.sql    Sakshi
│   ├── 07_security_rls.sql       Girish
│   ├── 08_audit.sql              Girish
│   ├── 09_reports.sql            Girish
│   └── demos/                    concurrency demo scripts
│       ├── 04_concurrency_demos.sql
│       ├── diya_dirty_read.py
│       └── diya_double_update.py
│
├── backend/                      Flask API (deployed on Render)
│   ├── run.py                    starts the app locally
│   ├── requirements.txt          Flask, psycopg2-binary, gunicorn, etc.
│   ├── .env.example
│   ├── app/
│   │   ├── __init__.py           create_app(), dynamic CORS, registers blueprints
│   │   ├── config.py             loads backend/.env
│   │   ├── db.py                 ThreadedConnectionPool, get_connection(), run_in_transaction()
│   │   ├── auth.py               token verification cache, @require_role(...)
│   │   ├── errors.py             409 conflict, 422 validation, error format
│   │   ├── routes/
│   │   │   ├── auth_admin.py     Girish
│   │   │   ├── waiter.py         Ayush
│   │   │   ├── kitchen.py        Diya
│   │   │   └── cashier.py        Sakshi
│   │   └── services/             business logic called by routes
│   │       ├── admin_service.py
│   │       ├── waiter_service.py
│   │       ├── kitchen_service.py
│   │       └── cashier_service.py
│   └── tests/                    27 pytest tests (health, auth_admin, waiter, kitchen, cashier)
│
└── frontend/                     React + Vite SPA (deployed on Vercel)
    ├── package.json
    ├── vite.config.js
    ├── vercel.json               SPA fallback rewrite to /index.html
    ├── .env.example
    ├── index.html
    ├── cashier/                  Module 4 Cashier UI (Sakshi)
    │   ├── CashierApp.jsx  OpenBills.jsx  BillPayment.jsx  SplitBill.jsx
    │   ├── PaymentConfirmation.jsx  cashierApi.js  cashier.css  mockData.js
    └── src/
        ├── main.jsx
        ├── App.jsx               routes across all 4 modules
        ├── api/                  client.js + auth.js  admin.js  waiter.js  kitchen.js  cashier.js
        ├── auth/                 AuthContext.jsx  ProtectedRoute.jsx  roles.js
        ├── components/           TopBar.jsx  Button.jsx  Card.jsx  StatusPill.jsx
        │                         DataTable.jsx  Modal.jsx  Toast.jsx  FormField.jsx
        ├── layouts/              RoleLayout.jsx  WaiterLayout.jsx
        ├── pages/
        │   ├── auth/             Login, ForgotPassword, ResetPassword, Profile
        │   ├── admin/            Dashboard, MenuManagement, StaffManagement, Reports, AuditLog
        │   ├── waiter/           TableMap, OpenNewOrder, MenuBrowser, OrderPanel, MyOrders,
        │   │                     components/ (ApplyDiscountModal, ConflictModal, LockWaitModal)
        │   └── kitchen/          KitchenDisplay, TicketDetail, StationsManagement, KitchenConcurrencyDemo
        ├── hooks/                usePolling.js  useApi.js
        ├── mocks/                mockApi.js  waiterMockStore.js  data/*.json
        ├── styles/               tokens.css  global.css
        └── utils/                format.js (INR ₹ formatting, time)
```

## Ownership rules

| Area | Owner | Rule |
|---|---|---|
| `sql/` files | The person named in the filename | Only the owner edits; others open an issue |
| `backend/app/routes/` and `services/` | One file per person | Each person edits only their own files |
| `backend/app/db.py`, `auth.py`, `errors.py`, `config.py` | Girish | Others request changes through an issue |
| `frontend/src/pages/<role>/` | Matching module owner | admin = Girish, waiter = Ayush, kitchen = Diya, cashier = Sakshi |
| `frontend/src/components/`, `auth/`, `layouts/`, `api/client.js`, `styles/` | Girish | Shared. Small additions are fine; tell the group |
| `frontend/src/api/<module>.js` and `mocks/data/` | Matching module owner | One file each |
| `docs/` | Everyone | Update the file that matches your change |

## Naming conventions
- SQL: lowercase `snake_case` tables and columns, files `NN_name.sql`
- Python: `snake_case` files and functions
- React: `PascalCase.jsx` for components, `camelCase.js` for everything else
- Branches: `feature/<name>-<task>` (see github-workflow.md)

## Git and empty folders
Git does not track empty folders. Keep a `.gitkeep` file in any folder that has nothing else yet.
