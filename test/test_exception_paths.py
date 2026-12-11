"""异常路径：HELLO 超时/接收断线/坏帧解压与坏 JSON/重连清理的留痕与软降级（离线桩）。"""

import asyncio
import logging
from types import SimpleNamespace
from typing import ClassVar

import pytest
from ErisPulse.Core.Bases.websocket import WSMessage

from KookAdapter.Core import KookAdapter


class _HarnessAdapter(KookAdapter):
    """绕过框架配置加载的测试适配器，日志走标准 logging 供 caplog 捕获。"""

    accounts: ClassVar[dict] = {"default": SimpleNamespace(compress=True)}
    enabled_accounts: ClassVar[dict] = {}

    def __init__(self):
        self._account_runtime = {}
        self._connect_tasks = {}
        self._running = True
        self.logger = logging.getLogger("kook.test")

    async def emit_meta(self, *args, **kwargs):
        return None


@pytest.mark.asyncio
async def test_hello_timeout_logs_error_and_closes(caplog):
    """超时：HELLO 等待超时记 error、关闭连接并返回 False。"""
    adapter = _HarnessAdapter()
    adapter.HELLO_WAIT_TIMEOUT = 0.01
    closed = []

    class _HangWS:
        closed = False

        async def receive(self):
            await asyncio.sleep(3600)

        async def close(self):
            closed.append(True)

    with caplog.at_level(logging.DEBUG):
        ok = await adapter._wait_server_hello(_HangWS(), "default")

    assert ok is False
    assert closed == [True]
    assert any(r.levelno == logging.ERROR and "超时" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_receive_disconnect_warns_without_crash(caplog):
    """断线：接收中连接异常记 warning 后返回，不向外抛出。"""
    adapter = _HarnessAdapter()
    rt = adapter._get_runtime("default")

    class _BrokenWS:
        closed = False

        async def receive(self):
            raise ConnectionResetError("stub peer reset")

    rt["websocket"] = _BrokenWS()
    with caplog.at_level(logging.DEBUG):
        await adapter._receive_messages("default")

    assert any(r.levelno == logging.WARNING and "接收异常" in r.message for r in caplog.records)
    assert not any(r.levelno >= logging.ERROR for r in caplog.records)


def test_decode_non_zlib_frame_degrades_with_debug(caplog):
    """坏响应：声明压缩但非 zlib 字节按未压缩解码，debug 留痕。"""
    adapter = _HarnessAdapter()
    msg = SimpleNamespace(type=WSMessage.TEXT, data=b'{"s": 0}')
    with caplog.at_level(logging.DEBUG):
        raw = adapter._decode_ws_message(msg, compress=True)

    assert raw == '{"s": 0}'
    assert any("zlib 解压失败" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_receive_bad_json_warns_and_returns(caplog):
    """坏响应：非 JSON 文本帧记 warning 后返回，不崩溃。"""
    adapter = _HarnessAdapter()
    rt = adapter._get_runtime("default")

    class _BadFrameWS:
        closed = False

        async def receive(self):
            return SimpleNamespace(type=WSMessage.TEXT, data="not-json{{{")

    rt["websocket"] = _BadFrameWS()
    with caplog.at_level(logging.DEBUG):
        await adapter._receive_messages("default")

    assert any(r.levelno == logging.WARNING and "接收异常" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_reconnect_cleanup_close_failure_logs_debug(caplog):
    """清理路径：重连前关闭失败 debug 留痕，连接引用置空、sn 归零。"""
    adapter = _HarnessAdapter()
    rt = adapter._get_runtime("default")
    rt["sn"] = 9

    class _BrokenWS:
        closed = False

        async def close(self):
            raise OSError("stub close broken")

    rt["websocket"] = _BrokenWS()
    with caplog.at_level(logging.DEBUG):
        await adapter._handle_reconnect_signal("default")

    assert rt["websocket"] is None
    assert rt["sn"] == 0
    assert any("重连前关闭连接失败" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_shutdown_heartbeat_reap_failure_logs_debug(caplog):
    """清理路径：关闭期回收已失败的心跳任务 debug 留痕，不阻塞 shutdown。"""
    adapter = _HarnessAdapter()
    rt = adapter._get_runtime("default")

    async def _broken_heartbeat():
        raise RuntimeError("stub heartbeat broken")

    task = asyncio.create_task(_broken_heartbeat())
    await asyncio.sleep(0)
    rt["heartbeat_task"] = task

    with caplog.at_level(logging.DEBUG):
        await adapter.shutdown()

    assert any("回收心跳任务失败" in r.message for r in caplog.records)