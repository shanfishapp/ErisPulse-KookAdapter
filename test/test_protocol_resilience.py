"""协议健壮性：429 退避序列与文本超长分片（离线桩，无真实网络）。"""

import asyncio
from types import SimpleNamespace

import pytest

from KookAdapter import CallApi as callapi_module
from KookAdapter.CallApi import CallApi
from KookAdapter.Core import KookAdapter


class _NullLogger:
    def debug(self, *args, **kwargs):
        pass

    def info(self, *args, **kwargs):
        pass

    def warning(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        pass


class _StubResponse:
    def __init__(self, status, payload, headers=None):
        self.status = status
        self._payload = payload
        self.headers = headers or {}

    async def json(self):
        return self._payload


def _make_adapter():
    a = KookAdapter.__new__(KookAdapter)
    a._platform = None
    a._accounts_data = {"main": SimpleNamespace(enabled=True, token="test-token")}
    a.logger = _NullLogger()
    return a


@pytest.fixture
def sleeps(monkeypatch):
    recorded = []

    async def fake_sleep(seconds):
        recorded.append(seconds)

    monkeypatch.setattr(callapi_module.asyncio, "sleep", fake_sleep)
    return recorded


def test_send_message_retries_on_429(monkeypatch, sleeps):
    """429 按 Retry-After 头退避重试，成功后返回 ok。"""
    api = CallApi(_make_adapter(), token="test-token")
    responses = [
        _StubResponse(429, {"code": 429, "message": "rate limited"}, {"Retry-After": "0.5"}),
        _StubResponse(429, {"code": 429, "message": "rate limited"}, {"Retry-After": "0.25"}),
        _StubResponse(200, {"code": 0, "data": {"msg_id": "m1"}}),
    ]
    calls = []

    async def fake_post(url, **kwargs):
        calls.append(url)
        return responses[len(calls) - 1]

    monkeypatch.setattr(callapi_module.client, "post", fake_post)

    resp = asyncio.run(api.send_message("t1", 1, "hello"))

    assert resp["status"] == "ok"
    assert resp["message_id"] == "m1"
    assert len(calls) == 3
    assert sleeps == [0.5, 0.25]


def test_send_message_429_retry_exhaustion(monkeypatch, sleeps):
    """429 重试达上限后按平台失败透传，不再无限重试。"""
    api = CallApi(_make_adapter(), token="test-token")
    calls = []

    async def fake_post(url, **kwargs):
        calls.append(url)
        return _StubResponse(429, {"code": 429, "message": "rate limited"}, {"Retry-After": "0.1"})

    monkeypatch.setattr(callapi_module.client, "post", fake_post)

    resp = asyncio.run(api.send_message("t1", 1, "hello"))

    assert resp["status"] == "failed"
    assert len(calls) == api.RATE_LIMIT_MAX_RETRIES + 1
    assert len(sleeps) == api.RATE_LIMIT_MAX_RETRIES


def test_429_wait_capped_and_default(monkeypatch, sleeps):
    """Retry-After 超过上限被钳制；缺失时用默认等待。"""
    api = CallApi(_make_adapter(), token="test-token")
    responses = [
        _StubResponse(429, {}, {"Retry-After": "120"}),
        _StubResponse(429, {}, {}),
        _StubResponse(200, {"code": 0, "data": {"msg_id": "m1"}}),
    ]
    calls = []

    async def fake_post(url, **kwargs):
        calls.append(url)
        return responses[len(calls) - 1]

    monkeypatch.setattr(callapi_module.client, "post", fake_post)

    resp = asyncio.run(api.send_direct_message("t1", 1, "hello"))

    assert resp["status"] == "ok"
    assert sleeps == [api.RATE_LIMIT_MAX_WAIT, api.RATE_LIMIT_DEFAULT_WAIT]


def test_generic_request_retries_on_429(monkeypatch, sleeps):
    """通用 request（Api DSL 路径）同样受 429 退避约束。"""
    api = CallApi(_make_adapter(), token="test-token")
    responses = [
        _StubResponse(429, {}, {"Retry-After": "0.1"}),
        _StubResponse(200, {"code": 0, "data": {"id": "u1"}}),
    ]
    calls = []

    async def fake_get(url, **kwargs):
        calls.append(url)
        return responses[len(calls) - 1]

    monkeypatch.setattr(callapi_module.client, "get", fake_get)

    resp = asyncio.run(api.request("GET", "/users/@me"))

    assert resp["status"] == "ok"
    assert len(calls) == 2
    assert sleeps == [0.1]


def _make_send(calls):
    adapter = _make_adapter()

    async def fake_call_api(endpoint, **params):
        calls.append({"endpoint": endpoint, **params})
        return {"status": "ok", "retcode": 0, "message_id": f"m{len(calls)}"}

    adapter.call_api = fake_call_api
    return KookAdapter.Send(adapter, "group", "t1", "main")


@pytest.mark.asyncio
async def test_text_over_threshold_is_chunked():
    """超过 TEXT_CHUNK_THRESHOLD 的文本按阈值顺序分片发送。"""
    calls = []
    send = _make_send(calls)
    threshold = KookAdapter.TEXT_CHUNK_THRESHOLD
    text = "a" * (threshold + 1)

    await send.Raw_ob12([{"type": "text", "data": {"text": text}}])

    assert [c["content"] for c in calls] == ["a" * threshold, "a"]
    assert all(c["type"] == 1 for c in calls)


@pytest.mark.asyncio
async def test_text_at_threshold_not_chunked():
    """恰好等于阈值的文本单条发送。"""
    calls = []
    send = _make_send(calls)
    threshold = KookAdapter.TEXT_CHUNK_THRESHOLD

    await send.Raw_ob12([{"type": "text", "data": {"text": "a" * threshold}}])

    assert len(calls) == 1
    assert calls[0]["content"] == "a" * threshold


@pytest.mark.asyncio
async def test_markdown_chunked_with_modifiers_on_first_only():
    """markdown 超长分片；quote 等修饰仅作用于首片。"""
    calls = []
    send = _make_send(calls)
    threshold = KookAdapter.TEXT_CHUNK_THRESHOLD
    send._reply_message_id = "q1"

    await send.Raw_ob12([{"type": "markdown", "data": {"markdown": "b" * (threshold * 2 + 1)}}])

    assert [len(c["content"]) for c in calls] == [threshold, threshold, 1]
    assert all(c["type"] == 9 for c in calls)
    assert calls[0].get("quote") == "q1"
    assert "quote" not in calls[1] and "quote" not in calls[2]


@pytest.mark.asyncio
async def test_card_json_not_chunked():
    """卡片 JSON 内容不分片（分片会破坏 JSON 结构）。"""
    calls = []
    send = _make_send(calls)
    threshold = KookAdapter.TEXT_CHUNK_THRESHOLD
    card = [{"type": "card", "modules": [{"type": "section", "text": {"type": "plain-text", "content": "c" * threshold}}]}]

    await send.Raw_ob12([{"type": "kook_card", "data": {"card": card}}])

    assert len(calls) == 1
    assert calls[0]["type"] == 10