"""Tests for RBAC enforcement across all roles."""

import pytest
from httpx import AsyncClient

from tests.conftest import create_user_via_api, login_via_api, promote_user
from app.models.role import RoleName

pytestmark = pytest.mark.asyncio


async def test_user_cannot_list_all_users(client: AsyncClient):
    await create_user_via_api(client, "rbac_user@example.com")
    token = await login_via_api(client, "rbac_user@example.com")
    resp = await client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


async def test_manager_cannot_list_all_users(client: AsyncClient, session_factory):
    mgr = await create_user_via_api(client, "rbac_mgr@example.com")
    await promote_user(session_factory, mgr["id"], RoleName.MANAGER)
    token = await login_via_api(client, "rbac_mgr@example.com")
    resp = await client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


async def test_admin_can_list_all_users(client: AsyncClient, session_factory):
    admin = await create_user_via_api(client, "rbac_admin@example.com")
    await promote_user(session_factory, admin["id"], RoleName.ADMIN)
    token = await login_via_api(client, "rbac_admin@example.com")
    resp = await client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200


async def test_user_cannot_delete_task(client: AsyncClient, session_factory):
    mgr = await create_user_via_api(client, "rbac_mgr_del@example.com")
    await promote_user(session_factory, mgr["id"], RoleName.MANAGER)
    mgr_token = await login_via_api(client, "rbac_mgr_del@example.com")

    task_resp = await client.post(
        "/api/v1/tasks",
        json={"title": "Protected task"},
        headers={"Authorization": f"Bearer {mgr_token}"},
    )
    task_id = task_resp.json()["id"]

    regular = await create_user_via_api(client, "rbac_user_del@example.com")
    user_token = await login_via_api(client, "rbac_user_del@example.com")

    resp = await client.delete(
        f"/api/v1/tasks/{task_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 403


async def test_user_can_only_update_status_of_own_task(client: AsyncClient, session_factory):
    mgr = await create_user_via_api(client, "rbac_mgr_status@example.com")
    await promote_user(session_factory, mgr["id"], RoleName.MANAGER)
    mgr_token = await login_via_api(client, "rbac_mgr_status@example.com")

    user = await create_user_via_api(client, "rbac_user_status@example.com")
    user_token = await login_via_api(client, "rbac_user_status@example.com")

    task_resp = await client.post(
        "/api/v1/tasks",
        json={"title": "User task", "assigned_to": user["id"]},
        headers={"Authorization": f"Bearer {mgr_token}"},
    )
    task_id = task_resp.json()["id"]

    # Allowed: update status
    resp = await client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"status": "IN_PROGRESS"},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "IN_PROGRESS"

    # Not allowed: update title
    resp = await client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"title": "Hacked title"},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 403


async def test_manager_cannot_see_other_managers_tasks(client: AsyncClient, session_factory):
    mgr1 = await create_user_via_api(client, "rbac_mgr1@example.com")
    await promote_user(session_factory, mgr1["id"], RoleName.MANAGER)
    mgr1_token = await login_via_api(client, "rbac_mgr1@example.com")

    mgr2 = await create_user_via_api(client, "rbac_mgr2@example.com")
    await promote_user(session_factory, mgr2["id"], RoleName.MANAGER)
    mgr2_token = await login_via_api(client, "rbac_mgr2@example.com")

    task_resp = await client.post(
        "/api/v1/tasks",
        json={"title": "MGR1 private task"},
        headers={"Authorization": f"Bearer {mgr1_token}"},
    )
    task_id = task_resp.json()["id"]

    # Manager 2 should NOT see Manager 1's task
    resp = await client.get(
        f"/api/v1/tasks/{task_id}",
        headers={"Authorization": f"Bearer {mgr2_token}"},
    )
    assert resp.status_code == 404
