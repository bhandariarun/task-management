"""Tests for task CRUD operations."""

import pytest
from httpx import AsyncClient

from tests.conftest import create_user_via_api, login_via_api, promote_user
from app.models.role import RoleName

pytestmark = pytest.mark.asyncio


async def test_manager_can_create_task(client: AsyncClient, session_factory):
    user = await create_user_via_api(client, "mgr_task@example.com")
    await promote_user(session_factory, user["id"], RoleName.MANAGER)
    token = await login_via_api(client, "mgr_task@example.com")

    resp = await client.post(
        "/api/v1/tasks",
        json={"title": "Fix login bug", "description": "Urgent fix needed"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "Fix login bug"
    assert data["status"] == "PENDING"


async def test_user_cannot_create_task(client: AsyncClient):
    await create_user_via_api(client, "user_no_create@example.com")
    token = await login_via_api(client, "user_no_create@example.com")

    resp = await client.post(
        "/api/v1/tasks",
        json={"title": "Unauthorized task"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


async def test_admin_can_see_all_tasks(client: AsyncClient, session_factory):
    # Create admin + manager, manager creates a task
    admin = await create_user_via_api(client, "admin_view@example.com")
    await promote_user(session_factory, admin["id"], RoleName.ADMIN)

    mgr = await create_user_via_api(client, "mgr_view@example.com")
    await promote_user(session_factory, mgr["id"], RoleName.MANAGER)
    mgr_token = await login_via_api(client, "mgr_view@example.com")

    await client.post(
        "/api/v1/tasks",
        json={"title": "Manager task"},
        headers={"Authorization": f"Bearer {mgr_token}"},
    )

    admin_token = await login_via_api(client, "admin_view@example.com")
    resp = await client.get(
        "/api/v1/tasks",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1


async def test_user_sees_only_assigned_tasks(client: AsyncClient, session_factory):
    mgr = await create_user_via_api(client, "mgr_assign@example.com")
    await promote_user(session_factory, mgr["id"], RoleName.MANAGER)
    mgr_token = await login_via_api(client, "mgr_assign@example.com")

    regular = await create_user_via_api(client, "regular_assign@example.com")
    user_token = await login_via_api(client, "regular_assign@example.com")

    # Manager creates task and assigns to user
    task_resp = await client.post(
        "/api/v1/tasks",
        json={"title": "Assigned task", "assigned_to": regular["id"]},
        headers={"Authorization": f"Bearer {mgr_token}"},
    )
    assert task_resp.status_code == 201

    # Manager creates unassigned task (user should NOT see this)
    await client.post(
        "/api/v1/tasks",
        json={"title": "Unassigned task"},
        headers={"Authorization": f"Bearer {mgr_token}"},
    )

    resp = await client.get(
        "/api/v1/tasks",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert all(t["assigned_to"] == regular["id"] for t in items)


async def test_status_workflow_completed_to_pending_rejected(client: AsyncClient, session_factory):
    mgr = await create_user_via_api(client, "mgr_wf@example.com")
    await promote_user(session_factory, mgr["id"], RoleName.MANAGER)
    mgr_token = await login_via_api(client, "mgr_wf@example.com")

    # Create and move to COMPLETED
    task_resp = await client.post(
        "/api/v1/tasks",
        json={"title": "Workflow task"},
        headers={"Authorization": f"Bearer {mgr_token}"},
    )
    task_id = task_resp.json()["id"]

    await client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"status": "COMPLETED"},
        headers={"Authorization": f"Bearer {mgr_token}"},
    )

    # Attempt to move back to PENDING — must fail
    resp = await client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"status": "PENDING"},
        headers={"Authorization": f"Bearer {mgr_token}"},
    )
    assert resp.status_code == 422


async def test_admin_can_delete_task(client: AsyncClient, session_factory):
    admin = await create_user_via_api(client, "admin_del@example.com")
    await promote_user(session_factory, admin["id"], RoleName.ADMIN)
    admin_token = await login_via_api(client, "admin_del@example.com")

    task_resp = await client.post(
        "/api/v1/tasks",
        json={"title": "Task to delete"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    task_id = task_resp.json()["id"]

    del_resp = await client.delete(
        f"/api/v1/tasks/{task_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert del_resp.status_code == 204

    get_resp = await client.get(
        f"/api/v1/tasks/{task_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert get_resp.status_code == 404


async def test_search_filter(client: AsyncClient, session_factory):
    mgr = await create_user_via_api(client, "mgr_search@example.com")
    await promote_user(session_factory, mgr["id"], RoleName.MANAGER)
    token = await login_via_api(client, "mgr_search@example.com")

    await client.post("/api/v1/tasks", json={"title": "Unique XYZ task"}, headers={"Authorization": f"Bearer {token}"})
    await client.post("/api/v1/tasks", json={"title": "Other task"}, headers={"Authorization": f"Bearer {token}"})

    resp = await client.get("/api/v1/tasks?search=XYZ", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert all("XYZ" in t["title"] for t in resp.json()["items"])
