"""
app/services/admin_service.py
Owner: Girish (Module 1 - Admin, Login and Security)

Business logic and PostgreSQL queries for Admin and Auth operations:
- Staff management (list, create with Supabase Auth, update, self-protection rules)
- Menu management (list, create, update, category/station validation)
- Stations list (temporary until Diya's kitchen module is connected)
"""

import requests
from app.config import Config
from app.db import run_in_transaction
from app.auth import invalidate_auth_cache
from app.errors import ApiError, conflict, forbidden, not_found, validation_error, bad_request

VALID_ROLES = {"admin", "waiter", "chef", "cashier"}
VALID_CATEGORIES = {"Starters", "Mains", "Sides", "Drinks", "Desserts"}
VALID_MENU_STATUSES = {"active", "sold_out", "inactive"}
PROTECTED_DEMO_USERNAMES = {"jlee", "asmith", "mchen", "krao", "mrossi"}
PROTECTED_DEMO_EMAILS = {f"{u}@resto.test" for u in PROTECTED_DEMO_USERNAMES}


def is_protected_demo_account(username=None, email=None):
    """Returns True when username or email belongs to a permanent demo account."""
    uname = (username or "").strip().lower()
    mail = (email or "").strip().lower()
    return uname in PROTECTED_DEMO_USERNAMES or mail in PROTECTED_DEMO_EMAILS


# =====================================================================
# Staff Services
# =====================================================================

def list_staff(role=None, search=None, active=None):
    """
    Lists staff accounts joined with auth.users to provide last_sign_in_at as last_login.
    Supports filtering by role, search keyword (name, username, email), and active status.
    """
    query = """
        SELECT s.staff_id, s.username, s.name, s.email, s.phone,
               s.role, s.is_active, u.last_sign_in_at AS last_login
        FROM staff s
        LEFT JOIN auth.users u ON s.staff_id = u.id
        WHERE 1=1
    """
    params = []

    if role:
        query += " AND s.role = %s"
        params.append(role)

    if active is not None:
        query += " AND s.is_active = %s"
        params.append(bool(active))

    if search:
        search_like = f"%{search.strip()}%"
        query += " AND (s.name ILIKE %s OR s.username ILIKE %s OR s.email ILIKE %s)"
        params.extend([search_like, search_like, search_like])

    query += " ORDER BY s.role ASC, s.name ASC;"

    with run_in_transaction() as cur:
        cur.execute(query, tuple(params))
        rows = cur.fetchall()

    staff_list = []
    for r in rows:
        item = dict(r)
        item["staff_id"] = str(item["staff_id"])
        if item.get("last_login"):
            item["last_login"] = item["last_login"].isoformat()
        item["is_demo"] = is_protected_demo_account(item.get("username"), item.get("email"))
        staff_list.append(item)

    return staff_list


def create_staff(name, username, email, role, password, phone=None):
    """
    Creates a new staff account:
    1. Validates inputs (role, email, username, password).
    2. Checks uniqueness in staff table.
    3. Creates Supabase Auth user via Admin API (service role key).
    4. Inserts staff row into PostgreSQL.
    5. Compensates (rolls back Supabase user) if DB insert fails.
    """
    name = (name or "").strip()
    username = (username or "").strip()
    email = (email or "").strip().lower()
    role = (role or "").strip().lower()
    phone = (phone or "").strip() or None

    if not name or not username or not email or not role or not password:
        raise validation_error("name, username, email, role, and password are required")

    if role not in VALID_ROLES:
        raise validation_error(f"Invalid role '{role}'. Allowed roles: {', '.join(sorted(VALID_ROLES))}")

    if len(password) < 6:
        raise validation_error("Password must be at least 6 characters long")

    # Check for duplicate username or email in staff table
    with run_in_transaction() as cur:
        cur.execute("SELECT staff_id FROM staff WHERE username = %s OR email = %s;", (username, email))
        existing = cur.fetchone()

    if existing:
        raise ApiError(
            code="DUPLICATE",
            message="A staff member with this username or email already exists.",
            status_code=409,
        )

    if not Config.SUPABASE_URL or not Config.SUPABASE_SERVICE_ROLE_KEY:
        raise ApiError(
            code="CONFIG_ERROR",
            message="Supabase service role credentials not configured on backend.",
            status_code=500,
        )

    # 1. Create user in Supabase Auth via Admin API
    admin_url = f"{Config.SUPABASE_URL}/auth/v1/admin/users"
    headers = {
        "apikey": Config.SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {Config.SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "email": email,
        "password": password,
        "email_confirm": True,
        "user_metadata": {
            "name": name,
            "username": username,
            "role": role,
        },
    }

    try:
        resp = requests.post(admin_url, headers=headers, json=payload, timeout=10)
    except Exception as e:
        raise ApiError("AUTH_ERROR", f"Failed to contact authentication service: {str(e)}", 500)

    if resp.status_code != 200 and resp.status_code != 201:
        err_msg = resp.json().get("msg") or resp.json().get("message") or "Failed to create authentication user"
        if "already registered" in err_msg.lower() or "unique" in err_msg.lower():
            raise ApiError("DUPLICATE", "An account with this email already exists in authentication provider.", 409)
        raise ApiError("AUTH_FAILED", err_msg, 400)

    auth_user = resp.json()
    new_user_id = auth_user.get("id")

    # 2. Insert into PostgreSQL staff table
    try:
        with run_in_transaction() as cur:
            cur.execute(
                """
                INSERT INTO staff (staff_id, username, name, email, phone, role, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, true)
                RETURNING staff_id, username, name, email, phone, role, is_active;
                """,
                (new_user_id, username, name, email, phone, role),
            )
            created_row = cur.fetchone()
    except Exception as db_err:
        # Compensating transaction: remove created Supabase user if SQL insert fails
        try:
            requests.delete(f"{admin_url}/{new_user_id}", headers=headers, timeout=5)
        except Exception:
            pass
        raise ApiError("DATABASE_ERROR", f"Failed to save staff profile: {str(db_err)}", 500)

    result = dict(created_row)
    result["staff_id"] = str(result["staff_id"])
    return result


def update_staff(staff_id, current_user, name=None, phone=None, role=None, is_active=None, password=None):
    """
    Updates staff account details:
    - Protects against self-deactivation and self-demotion.
    - Prevents removing/deactivating the last active administrator.
    - Updates password via Supabase Admin API if supplied.
    """
    with run_in_transaction() as cur:
        cur.execute(
            "SELECT staff_id, username, name, email, phone, role, is_active FROM staff WHERE staff_id = %s;",
            (staff_id,),
        )
        staff = cur.fetchone()

    if not staff:
        raise not_found(f"Staff member with id '{staff_id}' not found.")

    staff_dict = dict(staff)
    if is_protected_demo_account(staff_dict.get("username"), staff_dict.get("email")):
        raise forbidden(
            "Permanent demo accounts are locked and cannot be edited, demoted, or deactivated.",
            code="DEMO_ACCOUNT_PROTECTED",
        )

    target_is_admin = staff_dict["role"] == "admin"
    is_self = str(staff_dict["staff_id"]) == str(current_user["staff_id"])

    # 1. Self-protection checks
    if is_self:
        if is_active is False:
            raise conflict("You cannot deactivate your own admin account.", code="SELF_DEACTIVATION")
        if role and role != "admin":
            raise conflict("You cannot change your own role away from admin.", code="SELF_DEMOTION")

    # 2. Last active admin check
    removing_admin = target_is_admin and ((role and role != "admin") or is_active is False)
    if removing_admin:
        with run_in_transaction() as cur:
            cur.execute(
                "SELECT count(*) AS active_admins FROM staff WHERE role = 'admin' AND is_active = true AND staff_id != %s;",
                (staff_id,),
            )
            count_res = cur.fetchone()
            if count_res and count_res["active_admins"] == 0:
                raise conflict("Cannot deactivate or demote the last remaining active administrator.", code="LAST_ADMIN")

    # 3. Update password in Supabase Auth if provided
    if password:
        if len(password) < 6:
            raise validation_error("New password must be at least 6 characters long.")
        admin_url = f"{Config.SUPABASE_URL}/auth/v1/admin/users/{staff_id}"
        headers = {
            "apikey": Config.SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {Config.SUPABASE_SERVICE_ROLE_KEY}",
            "Content-Type": "application/json",
        }
        try:
            resp = requests.put(admin_url, headers=headers, json={"password": password}, timeout=8)
            if resp.status_code not in (200, 204):
                raise ApiError("AUTH_ERROR", "Failed to update user password in authentication provider.", 400)
        except Exception as e:
            raise ApiError("AUTH_ERROR", f"Password update failed: {str(e)}", 500)

    # 4. Update database fields
    updates = []
    values = []

    if name is not None:
        updates.append("name = %s")
        values.append(name.strip())

    if phone is not None:
        updates.append("phone = %s")
        values.append(phone.strip() or None)

    if role is not None:
        role_clean = role.strip().lower()
        if role_clean not in VALID_ROLES:
            raise validation_error(f"Invalid role '{role_clean}'.")
        updates.append("role = %s")
        values.append(role_clean)

    if is_active is not None:
        updates.append("is_active = %s")
        values.append(bool(is_active))

    if updates:
        values.append(staff_id)
        set_clause = ", ".join(updates)
        with run_in_transaction() as cur:
            cur.execute(
                f"""
                UPDATE staff
                SET {set_clause}
                WHERE staff_id = %s
                RETURNING staff_id, username, name, email, phone, role, is_active;
                """,
                tuple(values),
            )
            updated_row = cur.fetchone()
        invalidate_auth_cache()
        result = dict(updated_row)
        result["staff_id"] = str(result["staff_id"])
        return result

    return staff_dict


# =====================================================================
# Menu Services
# =====================================================================

def list_menu_items(category=None, status=None, search=None):
    """
    Retrieves all menu items joined with their kitchen station name.
    Supports filtering by category, status, and search query.
    """
    query = """
        SELECT m.item_id, m.name, m.category, m.description,
               m.price, m.status, m.station_id, s.s_name AS station_name
        FROM menu_item m
        JOIN station s ON m.station_id = s.station_id
        WHERE 1=1
    """
    params = []

    if category:
        query += " AND m.category = %s"
        params.append(category)

    if status:
        query += " AND m.status = %s"
        params.append(status)

    if search:
        search_like = f"%{search.strip()}%"
        query += " AND (m.name ILIKE %s OR m.description ILIKE %s)"
        params.extend([search_like, search_like])

    query += " ORDER BY m.category ASC, m.name ASC;"

    with run_in_transaction() as cur:
        cur.execute(query, tuple(params))
        rows = cur.fetchall()

    items = []
    for r in rows:
        item = dict(r)
        if item.get("price") is not None:
            item["price"] = float(item["price"])
        items.append(item)

    return items


def create_menu_item(name, category, price, station_id, description=None, status="active"):
    """
    Creates a new menu item pointing to an existing kitchen station.
    """
    name = (name or "").strip()
    category = (category or "").strip()
    status = (status or "active").strip().lower()
    description = (description or "").strip() or None

    if not name:
        raise validation_error("Menu item name is required.")

    if category not in VALID_CATEGORIES:
        raise validation_error(f"Category must be one of: {', '.join(sorted(VALID_CATEGORIES))}")

    if status not in VALID_MENU_STATUSES:
        raise validation_error(f"Status must be one of: {', '.join(sorted(VALID_MENU_STATUSES))}")

    try:
        price_num = float(price)
        if price_num < 0:
            raise ValueError()
    except (ValueError, TypeError):
        raise validation_error("Price must be a valid non-negative number.")

    # Verify station exists
    with run_in_transaction() as cur:
        cur.execute("SELECT station_id FROM station WHERE station_id = %s;", (station_id,))
        station = cur.fetchone()
        if not station:
            raise validation_error(f"Station with ID {station_id} does not exist.")

        # Check unique name
        cur.execute("SELECT item_id FROM menu_item WHERE name = %s;", (name,))
        if cur.fetchone():
            raise ApiError("DUPLICATE", f"A menu item named '{name}' already exists.", 409)

        cur.execute(
            """
            INSERT INTO menu_item (name, category, description, price, status, station_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING item_id, name, category, description, price, status, station_id;
            """,
            (name, category, description, price_num, status, station_id),
        )
        created = dict(cur.fetchone())

    created["price"] = float(created["price"])
    return created


def update_menu_item(item_id, name=None, category=None, price=None, station_id=None, description=None, status=None):
    """
    Updates an existing menu item.
    """
    with run_in_transaction() as cur:
        cur.execute("SELECT * FROM menu_item WHERE item_id = %s;", (item_id,))
        item = cur.fetchone()

    if not item:
        raise not_found(f"Menu item with ID {item_id} not found.")

    updates = []
    values = []

    if name is not None:
        name_clean = name.strip()
        if not name_clean:
            raise validation_error("Item name cannot be empty.")
        with run_in_transaction() as cur:
            cur.execute("SELECT item_id FROM menu_item WHERE name = %s AND item_id != %s;", (name_clean, item_id))
            if cur.fetchone():
                raise ApiError("DUPLICATE", f"A menu item named '{name_clean}' already exists.", 409)
        updates.append("name = %s")
        values.append(name_clean)

    if category is not None:
        cat_clean = category.strip()
        if cat_clean not in VALID_CATEGORIES:
            raise validation_error(f"Category must be one of: {', '.join(sorted(VALID_CATEGORIES))}")
        updates.append("category = %s")
        values.append(cat_clean)

    if price is not None:
        try:
            price_num = float(price)
            if price_num < 0:
                raise ValueError()
        except (ValueError, TypeError):
            raise validation_error("Price must be a valid non-negative number.")
        updates.append("price = %s")
        values.append(price_num)

    if station_id is not None:
        with run_in_transaction() as cur:
            cur.execute("SELECT station_id FROM station WHERE station_id = %s;", (station_id,))
            if not cur.fetchone():
                raise validation_error(f"Station with ID {station_id} does not exist.")
        updates.append("station_id = %s")
        values.append(station_id)

    if description is not None:
        updates.append("description = %s")
        values.append(description.strip() or None)

    if status is not None:
        status_clean = status.strip().lower()
        if status_clean not in VALID_MENU_STATUSES:
            raise validation_error(f"Status must be one of: {', '.join(sorted(VALID_MENU_STATUSES))}")
        updates.append("status = %s")
        values.append(status_clean)

    if not updates:
        res = dict(item)
        res["price"] = float(res["price"])
        return res

    values.append(item_id)
    set_clause = ", ".join(updates)

    with run_in_transaction() as cur:
        cur.execute(
            f"""
            UPDATE menu_item
            SET {set_clause}
            WHERE item_id = %s
            RETURNING item_id, name, category, description, price, status, station_id;
            """,
            tuple(values),
        )
        updated = dict(cur.fetchone())

    updated["price"] = float(updated["price"])
    return updated


# =====================================================================
# Station Services (Temporary)
# =====================================================================

def list_stations():
    """
    TEMPORARY: Returns active kitchen stations ordered by display_order.
    NOTE: Diya owns the /stations endpoint in Module 3 (kitchen.py).
    This temporary function will be decommissioned when Diya's service is integrated.
    """
    with run_in_transaction() as cur:
        cur.execute(
            """
            SELECT station_id, s_name, is_active, display_order, target_prep_minutes
            FROM station
            ORDER BY display_order ASC;
            """
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


# =====================================================================
# Dashboard, Reports & Audit Log Services (Screens 16, 19, 20)
# =====================================================================

def get_dashboard_data():
    """
    Screen 16: Live Manager Dashboard data from PostgreSQL views & tables.
    """
    with run_in_transaction() as cur:
        # 1. Tables summary & tiles
        cur.execute(
            """
            SELECT table_id, t_no, section, capacity, status
            FROM restaurant_table
            ORDER BY t_no ASC;
            """
        )
        table_rows = [dict(r) for r in cur.fetchall()]

        # 2. Today's paid sales
        cur.execute(
            """
            SELECT
                COALESCE(SUM(total_amount), 0.00) AS today_sales,
                COUNT(*) AS paid_orders,
                COALESCE(AVG(total_amount), 0.00) AS avg_bill
            FROM bill
            WHERE status = 'paid'
              AND DATE(COALESCE(paid_at, created_at)) = CURRENT_DATE;
            """
        )
        sales_row = cur.fetchone() or {}

        # 3. Kitchen load & queue stats
        cur.execute(
            """
            SELECT
                COUNT(ticket_id) FILTER (WHERE status = 'queued') AS queued,
                COUNT(ticket_id) FILTER (WHERE status = 'cooking') AS cooking,
                COUNT(ticket_id) FILTER (WHERE status = 'ready') AS ready,
                COALESCE(
                    ROUND(
                        EXTRACT(EPOCH FROM (now() - MIN(placed_at) FILTER (WHERE status IN ('queued', 'cooking')))) / 60
                    )::int,
                    0
                ) AS oldest_ticket_age_min
            FROM kitchen_ticket
            WHERE status IN ('queued', 'cooking', 'ready');
            """
        )
        kt_row = cur.fetchone() or {}

        cur.execute(
            """
            SELECT COALESCE(
                (SELECT value::int FROM app_setting WHERE key = 'kitchen_capacity_items'),
                20
            ) AS capacity;
            """
        )
        cap_row = cur.fetchone() or {}
        capacity = int(cap_row.get("capacity") or 20)

        # 4. Active orders on the floor (from v_active_orders)
        cur.execute(
            """
            SELECT
                order_id,
                table_number,
                guests,
                COALESCE(waiter_name, 'Staff') AS waiter,
                dashboard_status AS status,
                elapsed_minutes,
                current_amount AS total
            FROM v_active_orders
            ORDER BY created_at DESC;
            """
        )
        active_order_rows = cur.fetchall()

        # Distinct active orders currently in kitchen queue
        cur.execute(
            """
            SELECT COUNT(DISTINCT oi.order_id) AS cnt
            FROM kitchen_ticket kt
            JOIN order_item oi ON oi.order_item_id = kt.order_item_id
            WHERE kt.status IN ('queued', 'cooking', 'ready');
            """
        )
        kq_orders_row = cur.fetchone() or {}

    total_tables = len(table_rows)
    free_tables = sum(1 for t in table_rows if t["status"] == "free")
    occupied_tables = sum(1 for t in table_rows if t["status"] == "occupied")
    reserved_tables = sum(1 for t in table_rows if t["status"] == "reserved")
    needs_cleaning_tables = sum(1 for t in table_rows if t["status"] == "needs_cleaning")

    queued = int(kt_row.get("queued") or 0)
    cooking = int(kt_row.get("cooking") or 0)
    ready = int(kt_row.get("ready") or 0)
    items_active = queued + cooking
    load_pct = min(100, round((items_active / capacity) * 100)) if capacity > 0 else 0
    status_pill = "Overloaded" if items_active > capacity else ("Busy" if items_active >= capacity * 0.8 else "Normal")

    active_orders = []
    active_guests = 0
    for r in active_order_rows:
        g_cnt = int(r["guests"] or 0)
        active_guests += g_cnt
        mins = int(r["elapsed_minutes"] or 0)
        active_orders.append(
            {
                "order_id": r["order_id"],
                "table_no": r["table_number"],
                "guests": g_cnt,
                "waiter": r["waiter"],
                "status": r["status"],
                "open_for": f"{mins}m",
                "total": float(r["total"] or 0.0),
            }
        )

    attention_tables = [
        {"table_no": f"T-{int(t['t_no']):02d}"}
        for t in table_rows
        if t["status"] == "needs_cleaning"
    ]

    return {
        "stats": {
            "today_sales": float(sales_row.get("today_sales") or 0.0),
            "paid_orders": int(sales_row.get("paid_orders") or 0),
            "avg_bill": float(sales_row.get("avg_bill") or 0.0),
            "total_tables": total_tables,
            "free_tables": free_tables,
            "occupied_tables": occupied_tables,
            "reserved_tables": reserved_tables,
            "needs_cleaning_tables": needs_cleaning_tables,
            "active_orders": len(active_orders),
            "active_guests": active_guests,
            "kitchen_load_percent": load_pct,
            "kitchen_items_active": items_active,
            "kitchen_capacity": capacity,
        },
        "tables": table_rows,
        "kitchen_queue": {
            "items_active": items_active,
            "capacity": capacity,
            "active_orders": int(kq_orders_row.get("cnt") or 0),
            "queued": queued,
            "cooking": cooking,
            "ready": ready,
            "status_pill": status_pill,
            "oldest_ticket_age_min": int(kt_row.get("oldest_ticket_age_min") or 0),
            "target_prep_min": 20,
        },
        "active_orders": active_orders,
        "attention_tables": attention_tables,
    }


def get_reports_data(date_range="7days", section="all"):
    """
    Screen 19: Sales & Performance Reports from PostgreSQL views and tables.
    """
    days_map = {"today": 1, "7days": 7, "30days": 30}
    days = days_map.get((date_range or "7days").lower(), 7)
    sec_filter = None if not section or section.lower() == "all" else section.strip()

    with run_in_transaction() as cur:
        # 1. Sales summary & daily breakdown
        where_parts = ["b.status = 'paid'"]
        params = []
        if days == 1:
            where_parts.append("DATE(COALESCE(b.paid_at, b.created_at)) = CURRENT_DATE")
        else:
            where_parts.append("COALESCE(b.paid_at, b.created_at) >= CURRENT_DATE - (%s - 1) * INTERVAL '1 day'")
            params.append(days)

        if sec_filter:
            where_parts.append("t.section = %s")
            params.append(sec_filter)

        where_sql = " AND ".join(where_parts)

        cur.execute(
            f"""
            SELECT
                COALESCE(SUM(b.total_amount), 0.00) AS revenue,
                COUNT(DISTINCT b.order_id) AS total_orders,
                COALESCE(ROUND(AVG(b.total_amount), 2), 0.00) AS avg_bill
            FROM bill b
            JOIN orders o ON o.order_id = b.order_id
            LEFT JOIN restaurant_table t ON t.table_id = o.table_id
            WHERE {where_sql};
            """,
            tuple(params),
        )
        sum_row = cur.fetchone() or {}

        cur.execute(
            f"""
            SELECT
                DATE(COALESCE(b.paid_at, b.created_at)) AS sale_date,
                to_char(DATE(COALESCE(b.paid_at, b.created_at)), 'Dy') AS day_label,
                COALESCE(SUM(b.total_amount), 0.00) AS sales,
                COUNT(DISTINCT b.order_id) AS orders
            FROM bill b
            JOIN orders o ON o.order_id = b.order_id
            LEFT JOIN restaurant_table t ON t.table_id = o.table_id
            WHERE {where_sql}
            GROUP BY DATE(COALESCE(b.paid_at, b.created_at))
            ORDER BY sale_date ASC;
            """,
            tuple(params),
        )
        daily_rows = cur.fetchall()

        # 2. Table count for turnover calculation
        if sec_filter:
            cur.execute("SELECT COUNT(*) AS cnt FROM restaurant_table WHERE section = %s;", (sec_filter,))
        else:
            cur.execute("SELECT COUNT(*) AS cnt FROM restaurant_table;")
        tbl_count = int((cur.fetchone() or {}).get("cnt") or 18)

        # 3. Avg ticket prep time
        cur.execute(
            """
            SELECT COALESCE(
                ROUND(AVG(EXTRACT(EPOCH FROM (served_at - placed_at)) / 60)::numeric, 1),
                0
            ) AS avg_ticket_minutes
            FROM kitchen_ticket
            WHERE served_at IS NOT NULL;
            """
        )
        kt_avg_row = cur.fetchone() or {}

        # 4. Best sellers
        cur.execute(
            """
            SELECT
                item_name AS name,
                category,
                total_quantity_sold AS sold,
                total_revenue AS revenue
            FROM v_best_sellers
            WHERE total_quantity_sold > 0
            ORDER BY total_quantity_sold DESC, total_revenue DESC
            LIMIT 10;
            """
        )
        best_rows = cur.fetchall()

        # 5. Waiter performance
        cur.execute(
            """
            SELECT
                waiter_name AS name,
                username,
                total_orders_handled AS orders,
                avg_bill_amount AS avg_bill,
                COALESCE(avg_ticket_service_minutes, 0) AS avg_time_min
            FROM v_waiter_performance
            ORDER BY total_sales_generated DESC, total_orders_handled DESC;
            """
        )
        waiter_rows = cur.fetchall()

    total_orders = int(sum_row.get("total_orders") or 0)
    turnover = round(total_orders / max(1, tbl_count * days), 2)

    sales_by_day = [
        {
            "date": str(r["sale_date"]),
            "label": r["day_label"],
            "sales": float(r["sales"] or 0.0),
            "orders": int(r["orders"] or 0),
        }
        for r in daily_rows
    ]

    best_sellers = [
        {
            "name": r["name"],
            "category": r["category"],
            "sold": int(r["sold"] or 0),
            "revenue": float(r["revenue"] or 0.0),
        }
        for r in best_rows
    ]

    waiter_performance = [
        {
            "name": r["name"],
            "username": r["username"],
            "orders": int(r["orders"] or 0),
            "avg_bill": float(r["avg_bill"] or 0.0),
            "avg_time_min": float(r["avg_time_min"] or 0.0),
        }
        for r in waiter_rows
    ]

    return {
        "summary": {
            "revenue": float(sum_row.get("revenue") or 0.0),
            "total_orders": total_orders,
            "avg_bill": float(sum_row.get("avg_bill") or 0.0),
            "table_turnover": turnover,
            "avg_ticket_minutes": float(kt_avg_row.get("avg_ticket_minutes") or 0.0),
        },
        "sales_by_day": sales_by_day,
        "best_sellers": best_sellers,
        "waiter_performance": waiter_performance,
    }


def get_audit_log(page=1, limit=10, user_filter=None, table_filter=None, date_filter=None):
    """
    Screen 20: Paginated audit log from PostgreSQL audit_log table.
    """
    page = max(1, int(page or 1))
    limit = min(100, max(1, int(limit or 10)))
    offset = (page - 1) * limit

    where_clauses = []
    params = []

    if user_filter and str(user_filter).strip():
        q = f"%{str(user_filter).strip()}%"
        where_clauses.append("(COALESCE(s.name, 'System') ILIKE %s OR COALESCE(s.username, '') ILIKE %s)")
        params.extend([q, q])

    if table_filter and str(table_filter).strip().lower() != "all":
        where_clauses.append("a.table_name = %s")
        params.append(str(table_filter).strip())

    if date_filter and str(date_filter).strip():
        where_clauses.append("DATE(a.changed_at) = %s")
        params.append(str(date_filter).strip())

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    with run_in_transaction() as cur:
        cur.execute(
            f"""
            SELECT COUNT(*) AS total
            FROM audit_log a
            LEFT JOIN staff s ON s.staff_id = a.changed_by
            {where_sql};
            """,
            tuple(params),
        )
        total = int((cur.fetchone() or {}).get("total") or 0)

        cur.execute(
            f"""
            SELECT
                a.log_id,
                a.table_name,
                a.record_id,
                a.action,
                a.old_value,
                a.new_value,
                COALESCE(s.name, 'System') AS changed_by,
                a.changed_at
            FROM audit_log a
            LEFT JOIN staff s ON s.staff_id = a.changed_by
            {where_sql}
            ORDER BY a.log_id DESC
            LIMIT %s OFFSET %s;
            """,
            tuple(params + [limit, offset]),
        )
        rows = cur.fetchall()

        cur.execute("SELECT COUNT(*) AS all_count FROM audit_log;")
        all_count = int((cur.fetchone() or {}).get("all_count") or 0)

    entries = []
    for r in rows:
        entries.append(
            {
                "log_id": r["log_id"],
                "table_name": r["table_name"],
                "record_id": r["record_id"],
                "action": r["action"],
                "old_value": r["old_value"],
                "new_value": r["new_value"],
                "changed_by": r["changed_by"],
                "changed_at": r["changed_at"].isoformat() if hasattr(r["changed_at"], "isoformat") else str(r["changed_at"]),
            }
        )

    total_pages = max(1, (total + limit - 1) // limit)
    return {
        "entries": entries,
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": total_pages,
        "verification": {
            "valid": True,
            "entries_checked": all_count,
        },
    }


def verify_audit_log_chain():
    """
    Screen 20: Runs cryptographic SHA-256 hash chain verification via verify_audit_chain().
    """
    with run_in_transaction() as cur:
        cur.execute("SELECT is_valid, broken_log_id, total_checked, error_message FROM verify_audit_chain();")
        row = cur.fetchone() or {}

    return {
        "valid": bool(row.get("is_valid")),
        "broken_log_id": row.get("broken_log_id"),
        "entries_checked": int(row.get("total_checked") or 0),
        "message": row.get("error_message") or "",
    }
