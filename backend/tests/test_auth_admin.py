"""
tests/test_auth_admin.py
Unit tests verifying endpoint registrations, input validation, and error structures for Module 1.
"""

from app import create_app


def test_forgot_password_validation():
    app = create_app()
    client = app.test_client()

    # Missing email should return 422
    res = client.post("/auth/forgot-password", json={})
    assert res.status_code == 422
    data = res.get_json()
    assert "error" in data
    assert data["error"]["code"] == "VALIDATION_ERROR"

    # Valid email format returns generic 200
    res = client.post("/auth/forgot-password", json={"email": "jlee@resto.test"})
    assert res.status_code == 200
    assert "message" in res.get_json()


def test_reset_password_validation():
    app = create_app()
    client = app.test_client()

    # Short password (< 8 chars) should return 422
    res = client.post(
        "/auth/reset-password",
        json={"access_token": "some-token", "new_password": "short"},
    )
    assert res.status_code == 422
    data = res.get_json()
    assert data["error"]["code"] == "VALIDATION_ERROR"


def test_menu_items_input_validation():
    app = create_app()
    client = app.test_client()

    # Unauthenticated POST should return 401
    res = client.post("/menu-items", json={"name": "Test"})
    assert res.status_code == 401
    assert res.get_json()["error"]["code"] == "UNAUTHORIZED"


def test_demo_account_protection(monkeypatch):
    from contextlib import contextmanager
    from app.services import admin_service

    app = create_app()
    client = app.test_client()

    # 1. PATCH /staff/<id> rejects editing/deactivating a permanent demo account (403)
    class FakeCursor:
        def execute(self, *args, **kwargs):
            pass

        def fetchone(self):
            return {
                "staff_id": "00000000-0000-0000-0000-000000000002",
                "username": "asmith",
                "name": "A. Smith",
                "email": "asmith@resto.test",
                "phone": None,
                "role": "waiter",
                "is_active": True,
            }

    @contextmanager
    def fake_tx():
        yield FakeCursor()

    monkeypatch.setattr(admin_service, "run_in_transaction", fake_tx)

    res = client.patch(
        "/staff/00000000-0000-0000-0000-000000000002",
        headers={"Authorization": "Bearer test-admin-token"},
        json={"is_active": False},
    )
    assert res.status_code == 403
    assert res.get_json()["error"]["code"] == "DEMO_ACCOUNT_PROTECTED"

    # 2. POST /auth/change-password rejects changing demo account password (403)
    res_pw = client.post(
        "/auth/change-password",
        headers={"Authorization": "Bearer test-waiter-token"},
        json={"current_password": "password123", "new_password": "newpassword123"},
    )
    assert res_pw.status_code == 403
    assert res_pw.get_json()["error"]["code"] == "DEMO_ACCOUNT_PROTECTED"
