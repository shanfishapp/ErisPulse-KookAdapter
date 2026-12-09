"""strict_detail_type 开关：GROUP 频道消息 detail_type 语义契约。

默认 False 保持 group；True 时频道消息 detail_type=channel，
group_id/channel_id/guild_id 字段取值不变；私聊不受影响。
"""

from KookAdapter.Converter import KookAdapterConverter


def _convert(strict=None, channel_type="GROUP", extra=None):
    if strict is None:
        converter = KookAdapterConverter()
    else:
        converter = KookAdapterConverter(strict_detail_type=strict)
    converter.set_bot_id("bot1")
    d = {
        "channel_type": channel_type,
        "type": 1,
        "target_id": "C1",
        "content": "hi",
        "msg_id": "m1",
        "extra": {
            "type": 1,
            "author": {"id": "u1", "username": "alice"},
        },
    }
    if extra:
        d["extra"].update(extra)
    return converter.convert({"s": 1, "sn": 1, "d": d})


def test_default_constructor_keeps_group_detail_type():
    ev = _convert()
    assert ev["type"] == "message"
    assert ev["detail_type"] == "group"


def test_strict_false_keeps_group_detail_type():
    ev = _convert(strict=False)
    assert ev["detail_type"] == "group"


def test_strict_true_channel_detail_type():
    ev = _convert(strict=True, extra={"guild_id": "G1"})
    assert ev["type"] == "message"
    assert ev["detail_type"] == "channel"
    assert ev["group_id"] == "C1"
    assert ev["channel_id"] == "C1"
    assert ev["guild_id"] == "G1"


def test_strict_true_keeps_fields_without_guild_id():
    ev = _convert(strict=True)
    assert ev["detail_type"] == "channel"
    assert ev["group_id"] == "C1"
    assert ev["channel_id"] == "C1"
    assert "guild_id" not in ev


def test_strict_true_private_unaffected():
    ev = _convert(strict=True, channel_type="PERSON")
    assert ev["detail_type"] == "private"
    assert "group_id" not in ev
    assert "channel_id" not in ev
    assert "guild_id" not in ev


def test_config_field_default_false():
    from KookAdapter.Core import KookGlobalConfig

    assert KookGlobalConfig().strict_detail_type is False