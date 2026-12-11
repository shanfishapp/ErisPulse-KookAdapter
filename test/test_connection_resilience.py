"""连接层健壮性：退避上限与冷却、旧连接关闭、半开判定（离线桩，无真实网络）。"""

import asyncio
from types import SimpleNamespace
from typing import ClassVar

import pytest
from ErisPulse.Core.Bases.websocket import WSMessage

from KookAdapter import Core
from KookAdapter.Core import KookAdapter


class _NullLogger:
    """忽略全部日志输出的日志桩。"""

    def debug(self, *args, **kwargs):
        pass

    def info(self, *args, **kwargs):
        pass

    def warning(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        pass


class _FakeWS:
    """离线 websocket 桩：记录发送次数与关闭状态。"""

    def __init__(self, created=None):
        self.closed = False
        self.sent = []
        self.close_calls = 0
        if created is not None:
            created.append(self)

    async def send_text(self, data: str) -> None:
        self.sent.append(data)

    async def close(self) -> None:
        self.close_calls += 1
        self.closed = True

    async def receive(self):
        await asyncio.Event().wait()


class _HarnessAdapter(KookAdapter):
    """绕过框架配置加载的测试适配器。"""

    accounts: ClassVar[dict] = {"default": SimpleNamespace(compress=True)}

    def __init__(self):
        self._account_runtime = {}
        self._connect_tasks = {}
        self._running = True
        self.logger = _NullLogger()

    async def emit_meta(self, *args, **kwargs):
        return None


async def _gateway(compress=True):
    return "wss://stub.invalid/gateway"


@pytest.mark.asyncio
async def test_resume_success_short_sessions_are_backoff_limited(monkeypatch):
    """RESUME 成功后立即断开同样进入退避，旧 websocket 在重连前关闭。"""
    adapter = _HarnessAdapter()
    rt = adapter._get_runtime("default")
    rt["sn"] = 7
    rt["api"] = SimpleNamespace(get_ws_gateway=_gateway)
    created = []
    sessions = []
    delays = []

    async def fake_ws_connect(url):
        return _FakeWS(created)

    async def fake_resume(account_name):
        rt["websocket"] = _FakeWS(created)
        return True

    def fake_delay(attempt):
        delays.append(attempt)
        return 0.0

    async def fake_processing(account_name):
        sessions.append(account_name)
        if len(sessions) >= 4:
            adapter._running = False

    monkeypatch.setattr(Core.client, "ws_connect", fake_ws_connect)
    adapter._try_resume = fake_resume
    adapter._reconnect_delay = fake_delay
    adapter._start_message_processing = fake_processing

    await asyncio.wait_for(adapter._connect_account("default"), timeout=2)

    assert sessions == ["default"] * 4
    # 首段连接前不等待，其后每段短会话之后各退避一次且次数递增
    assert delays == [1, 2, 3]
    # 每段会话的 websocket 都已显式关闭
    assert [ws.close_calls for ws in created] == [1, 1, 1, 1]
    assert all(ws.closed for ws in created)


@pytest.mark.asyncio
async def test_backoff_reaches_cooldown_then_restarts(monkeypatch):
    """连续短会话退避到上限后进入冷却并归零重试，不永久停止。"""
    adapter = _HarnessAdapter()
    rt = adapter._get_runtime("default")
    rt["api"] = SimpleNamespace(get_ws_gateway=_gateway)
    created = []
    attempts = []
    sessions = []

    async def fake_ws_connect(url):
        return _FakeWS(created)

    async def fake_hello(ws, account_name):
        return True

    def fake_delay(attempt):
        attempts.append(attempt)
        return 0.0

    async def fake_processing(account_name):
        sessions.append(account_name)
        if len(sessions) >= 10:
            adapter._running = False

    monkeypatch.setattr(Core.client, "ws_connect", fake_ws_connect)
    adapter._wait_server_hello = fake_hello
    adapter._reconnect_delay = fake_delay
    adapter._start_message_processing = fake_processing

    await asyncio.wait_for(adapter._connect_account("default"), timeout=2)

    # 9 次重连前等待：1..8 递增，冷却后归零重新从 1 开始
    assert attempts == [1, 2, 3, 4, 5, 6, 7, 8, 1]
    assert all(ws.closed for ws in created)


def test_reconnect_delay_is_capped_with_jitter(monkeypatch):
    """退避时长随次数单调不减、封顶并叠加有界抖动，达阈值返回冷却时长。"""
    adapter = _HarnessAdapter()
    monkeypatch.setattr(Core.random, "uniform", lambda low, high: high)

    delays = [adapter._reconnect_delay(attempt) for attempt in range(1, 8)]

    assert delays[0] == pytest.approx(
        adapter.RECONNECT_BASE_DELAY * (1 + adapter.RECONNECT_JITTER_RATIO)
    )
    assert delays[-1] == pytest.approx(
        adapter.RECONNECT_MAX_DELAY * (1 + adapter.RECONNECT_JITTER_RATIO)
    )
    assert delays == sorted(delays)
    assert adapter._reconnect_delay(
        adapter.RECONNECT_COOLDOWN_AFTER
    ) == adapter.RECONNECT_COOLDOWN_DELAY


@pytest.mark.asyncio
async def test_heartbeat_pong_timeout_closes_half_open_connection(monkeypatch):
    """心跳等待 PONG 超时判定半开：关闭 websocket 并返回，重连循环保持运行。"""
    adapter = _HarnessAdapter()
    monkeypatch.setattr(_HarnessAdapter, "HEARTBEAT_PONG_TIMEOUT", 0.01)
    rt = adapter._get_runtime("default")
    ws = _FakeWS()
    rt["websocket"] = ws

    await asyncio.wait_for(adapter._send_heartbeat("default"), timeout=1)

    assert ws.close_calls == 1
    assert rt["websocket"] is None
    assert adapter._running is True


@pytest.mark.asyncio
async def test_receive_sets_pong_event_on_signal_3():
    """接收 PONG[3] 信令时置位 pong_event，供心跳等待方判定存活。"""
    adapter = _HarnessAdapter()
    rt = adapter._get_runtime("default")

    class _PongWS(_FakeWS):
        def __init__(self):
            super().__init__()
            self._messages = [
                WSMessage(WSMessage.TEXT, '{"s": 3}'),
                WSMessage(WSMessage.CLOSE, None),
            ]

        async def receive(self):
            return self._messages.pop(0)

    rt["websocket"] = _PongWS()

    await asyncio.wait_for(adapter._receive_messages("default"), timeout=1)

    assert rt["pong_event"].is_set()


@pytest.mark.asyncio
async def test_receive_idle_timeout_triggers_reconnect(monkeypatch):
    """接收空闲超时判定半开：关闭连接并返回，不永久阻塞。"""
    adapter = _HarnessAdapter()
    monkeypatch.setattr(_HarnessAdapter, "RECV_IDLE_TIMEOUT", 0.01)
    rt = adapter._get_runtime("default")
    ws = _FakeWS()
    rt["websocket"] = ws

    await asyncio.wait_for(adapter._receive_messages("default"), timeout=1)

    assert ws.closed is True
    assert rt["websocket"] is None
