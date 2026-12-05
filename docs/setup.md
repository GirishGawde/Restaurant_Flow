# Local Setup

## Prerequisites
- Git
- Python 3.10 or newer
- Node.js 18 or newer
- VS Code
- Access to the shared Supabase project (accepted invite)

## 1. Clone
```bash
git clone https://github.com/GirishGawde/Restaurant_Flow.git
cd Restaurant_Order_Flow
```

## 2. Database
Run the files in `sql/` (`01` through `09`) in numeric order in the Supabase SQL Editor.

Before the staff seed in `01_admin_base.sql` runs, create the login users in Supabase Authentication (`@resto.test` emails listed in `01_admin_base.sql`).

## 3. Backend
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1      # Windows PowerShell
# source venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
copy .env.example .env           # cp .env.example .env on macOS / Linux
```
Run the Flask server from the repository root (`PYTHONPATH=backend`):
```powershell
$env:PYTHONPATH="backend"; .\backend\venv\Scripts\python backend/run.py
```
The API runs at `http://localhost:5000` (health check: `GET /health`).

`backend/.env`
```
DATABASE_URL=postgresql://postgres.<project-ref>:<db-password>@<region>.pooler.supabase.com:5432/postgres
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_ANON_KEY=<anon key>
SUPABASE_SERVICE_ROLE_KEY=<service role key>
FLASK_ENV=development
FLASK_SECRET_KEY=<any long random string>
ALLOWED_ORIGINS=https://restaurant-flow-six.vercel.app
```
Use the session pooler on port `5432` (Supabase, Connect). The concurrency demos use `SET` commands such as isolation levels, which need a session connection, not the transaction pooler on `6543`.

## 4. Frontend
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```
The app runs at `http://localhost:5173`.

`frontend/.env`
```
VITE_SUPABASE_URL=https://<project-ref>.supabase.co
VITE_SUPABASE_ANON_KEY=<anon key>
VITE_API_URL=http://localhost:5000
VITE_USE_MOCKS=false
```
Set `VITE_USE_MOCKS=false` to connect to the Flask backend + Supabase PostgreSQL (`true` enables offline mock mode).

## 5. Test Accounts & Automated Tests
Seeded accounts from `01_admin_base.sql`: `jlee` (admin), `asmith` and `mchen` (waiters), `krao` (chef), `mrossi` (cashier). Emails are `<username>@resto.test` and default password is `password123` (demo alias `test` is also supported on `/auth/login`).

Run the `27` backend unit & integration tests from the repository root:
```powershell
.\backend\venv\Scripts\python -m pytest backend/tests
```

## 6. Production Deployment (Vercel + Render)
- **Frontend (Vercel):** Deployed from `frontend/` with `frontend/vercel.json` SPA rewrites (`VITE_API_URL` pointing to Render, `VITE_USE_MOCKS=false`). Live URL: `https://restaurant-flow-six.vercel.app`
- **Backend (Render):** Deployed from `backend/` using Gunicorn:
  ```bash
  gunicorn "app:create_app()" --workers 1 --threads 8 --bind 0.0.0.0:$PORT
  ```
  Set `ALLOWED_ORIGINS` on Render to the deployed Vercel URL.

## Secrets
- Never commit `.env`, database passwords or the `service_role` key.
- The `service_role` key is for Flask only. React uses only the project URL and the anon key.
- If a secret is committed by mistake, tell the team and reset it in Supabase.
- Share real values only in a private message.

## Troubleshooting
| Problem | Likely cause |
|---|---|
| `relation does not exist` when running SQL | An earlier file was not run first (see the order in database.md) |
| `column ... does not exist` after a table was created earlier | An old table with the same name exists; check its columns, and drop it only if nothing depends on it |
| Backend cannot connect | Wrong password in `DATABASE_URL`, or the free project is paused (open the dashboard and restart it) |
| React gets a CORS error | `flask-cors` not enabled in `create_app` |
| Free Supabase project paused | Free projects pause after about a week of inactivity; open the project to resume |
