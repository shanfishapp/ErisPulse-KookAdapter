"""Kook 标准查询动作的参数与响应契约。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from KookAdapter.Core import KookAdapter


@pytest.fixture
def api_runtime():
    request = AsyncMock(return_value={
        "status": "ok", "retcode": 0, "data": {"items": [{"id": "c1", "name": "general"}]},
    })
    runtime = SimpleNamespace(request=request)
    adapter = KookAdapter.__new__(KookAdapter)
    adapter._platform = "kook"
    accounts = []

    def resolve_account(account_id):
        accounts.append(account_id)
        return account_id or "default", None

    adapter._resolve_account = resolve_account
    adapter._get_runtime = lambda name: {"api": runtime}
    return KookAdapter.Api(adapter), request, accounts


@pytest.mark.asyncio
async def test_channel_list_accepts_standard_default(api_runtime):
    api, request, accounts = api_runtime

    result = await api.Using("bot2").get_channel_list("g1", joined_only=False)

    assert result["data"] == [{"channel_id": "c1", "channel_name": "general"}]
    request.assert_awaited_once_with("POST", "/channel/list", {"guild_id": "g1", "page": 1, "page_size": 50})
    assert accounts == ["bot2"]


@pytest.mark.asyncio
async def test_joined_only_is_explicitly_unsupported(api_runtime):
    api, request, accounts = api_runtime

    result = await api.get_channel_list("g1", joined_only=True)

    assert result["status"] == "failed"
    assert result["retcode"] == 10004
    assert "joined_only" in result["message"]
    request.assert_not_called()
    assert accounts == []


@pytest.mark.asyncio
async def test_channel_list_keeps_pagination(api_runtime):
    api, request, _ = api_runtime

    await api.get_channel_list("g1", 2, 10)

    request.assert_awaited_once_with("POST", "/channel/list", {"guild_id": "g1", "page": 2, "page_size": 10})


@pytest.mark.asyncio
async def test_channel_list_returns_platform_failure(api_runtime):
    api, request, _ = api_runtime
    failure = {"status": "failed", "retcode": 34100, "data": None, "message": "denied"}
    request.return_value = failure

    assert await api.get_channel_list("g1", joined_only=False) is failure


@pytest.mark.asyncio
async def test_channel_list_handles_empty_page(api_runtime):
    api, request, _ = api_runtime
    request.return_value = {"status": "ok", "data": {"items": []}}

    assert (await api.get_channel_list("g1", joined_only=False))["data"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("user", [{"id": "u1", "username": "alice", "nickname": "display"}, {}])
async def test_user_info_contains_empty_remark(api_runtime, user):
    api, request, _ = api_runtime
    request.return_value = {"status": "ok", "data": user}

    result = await api.get_user_info("u1")

    assert result["data"]["user_id"] == "u1"
    assert result["data"]["user_remark"] == ""
    assert set(result["data"]) >= {"user_id", "user_name", "user_displayname", "user_remark"}


@pytest.mark.asyncio
async def test_user_info_returns_platform_failure(api_runtime):
    api, request, _ = api_runtime
    failure = {"status": "failed", "retcode": 34100, "data": None}
    request.return_value = failure

    assert await api.get_user_info("u1") is failure
