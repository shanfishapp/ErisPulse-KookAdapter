"""标准文件动作契约：upload_file → asset/create（file_id=url）、get_file、分片 10002、语音段 audio。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import KookAdapter.Core as CoreModule
from KookAdapter.Converter import KookAdapterConverter
from KookAdapter.Core import KookAdapter

ASSET_URL = "https://img.kookapp.cn/assets/2026-12/abc123.jpg"


@pytest.fixture
def adapter():
    obj = KookAdapter.__new__(KookAdapter)
    obj._platform = "kook"
    upload_asset = AsyncMock(
        return_value={
            "status": "ok",
            "retcode": 0,
            "data": {"url": ASSET_URL},
            "message_id": "",
            "message": "",
        }
    )
    api = SimpleNamespace(upload_asset=upload_asset)
    obj._resolve_account = lambda account_id=None: (account_id or "default", None)
    obj._get_runtime = lambda name: {"api": api}
    return obj, upload_asset


@pytest.mark.asyncio
async def test_upload_file_url_routes_to_upload_asset(adapter):
    obj, upload_asset = adapter

    result = await obj.call_api(
        "upload_file", type="url", name="a.jpg", url="https://example.com/a.jpg"
    )

    upload_asset.assert_awaited_once_with(
        file_url="https://example.com/a.jpg", filename="a.jpg"
    )
    assert result["status"] == "ok"
    assert result["data"]["file_id"] == ASSET_URL
    assert result["data"]["url"] == ASSET_URL


@pytest.mark.asyncio
async def test_upload_file_data_routes_bytes(adapter):
    obj, upload_asset = adapter

    result = await obj.call_api("upload_file", type="data", name="b.bin", data=b"\x00\x01")

    upload_asset.assert_awaited_once_with(file=b"\x00\x01", filename="b.bin")
    assert result["data"]["file_id"] == ASSET_URL


@pytest.mark.asyncio
async def test_upload_file_path_routes_local_path(adapter):
    obj, upload_asset = adapter

    await obj.call_api("upload_file", type="path", name="c.png", path="/tmp/c.png")

    upload_asset.assert_awaited_once_with(file_path="/tmp/c.png", filename="c.png")


@pytest.mark.asyncio
async def test_upload_file_invalid_type_returns_10003(adapter):
    obj, upload_asset = adapter

    result = await obj.call_api("upload_file", type="ftp", name="x")

    assert result["retcode"] == 10003
    upload_asset.assert_not_awaited()


@pytest.mark.asyncio
async def test_upload_file_missing_payload_returns_10003(adapter):
    obj, upload_asset = adapter

    result = await obj.call_api("upload_file", type="data", name="x")

    assert result["retcode"] == 10003
    upload_asset.assert_not_awaited()


@pytest.mark.asyncio
async def test_upload_file_passes_through_platform_failure(adapter):
    obj, upload_asset = adapter
    failure = {"status": "failed", "retcode": 34100, "data": None, "message": "denied"}
    upload_asset.return_value = failure

    result = await obj.call_api("upload_file", type="data", name="x", data=b"x")

    assert result is failure


@pytest.mark.asyncio
async def test_get_file_http_url_returns_url_and_name(adapter):
    obj, _ = adapter

    result = await obj.call_api("get_file", file_id=ASSET_URL, type="url")

    assert result["status"] == "ok"
    assert result["data"]["url"] == ASSET_URL
    assert result["data"]["name"] == "abc123.jpg"


@pytest.mark.asyncio
async def test_get_file_non_http_id_returns_10002(adapter):
    obj, _ = adapter

    result = await obj.call_api("get_file", file_id="kook-file-1", type="url")

    assert result["retcode"] == 10002


@pytest.mark.asyncio
async def test_get_file_missing_id_returns_10003(adapter):
    obj, _ = adapter

    result = await obj.call_api("get_file", type="url")

    assert result["retcode"] == 10003


@pytest.mark.asyncio
async def test_get_file_path_type_returns_10004(adapter):
    obj, _ = adapter

    result = await obj.call_api("get_file", file_id=ASSET_URL, type="path")

    assert result["retcode"] == 10004


@pytest.mark.asyncio
async def test_get_file_data_downloads_bytes(adapter, monkeypatch):
    obj, _ = adapter
    get = AsyncMock(return_value=SimpleNamespace(read=AsyncMock(return_value=b"body")))
    monkeypatch.setattr(CoreModule.client, "get", get)

    result = await obj.call_api("get_file", file_id=ASSET_URL, type="data")

    get.assert_awaited_once_with(ASSET_URL)
    assert result["data"]["data"] == b"body"
    assert result["data"]["name"] == "abc123.jpg"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action",
    [
        "upload_file_fragmented",
        "upload_file_fragmented_prepare",
        "upload_file_fragmented_transfer",
        "upload_file_fragmented_finish",
        "get_file_fragmented",
        "get_file_fragmented_prepare",
        "get_file_fragmented_transfer",
    ],
)
async def test_fragmented_actions_return_10002(adapter, action):
    obj, _ = adapter

    result = await obj.call_api(action)

    assert result["retcode"] == 10002


def _convert_voice(attachments):
    converter = KookAdapterConverter()
    converter.set_bot_id("bot1")
    return converter.convert(
        {
            "s": 1,
            "sn": 1,
            "d": {
                "channel_type": "GROUP",
                "type": 8,
                "target_id": "C1",
                "content": "",
                "msg_id": "m1",
                "extra": {
                    "type": 8,
                    "author": {"id": "u1", "username": "alice"},
                    "attachments": attachments,
                },
            },
        }
    )


def test_voice_segment_is_audio_with_name():
    ev = _convert_voice({"url": ASSET_URL, "name": "voice.mp3", "type": "audio"})

    seg = ev["message"][0]
    assert seg["type"] == "audio"
    assert seg["data"]["file"] == ASSET_URL
    assert seg["data"]["url"] == ASSET_URL
    assert seg["data"]["name"] == "voice.mp3"


def test_voice_segment_without_name_omits_field():
    ev = _convert_voice({"url": ASSET_URL})

    seg = ev["message"][0]
    assert seg["type"] == "audio"
    assert "name" not in seg["data"]