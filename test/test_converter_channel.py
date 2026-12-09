"""频道消息事件的 channel_id / group_id / guild_id 字段契约。

GROUP 频道消息：group_id 与 channel_id 同为 d.target_id；
guild_id 取自 d.extra.guild_id，事件未携带时不产生该字段。
"""

from KookAdapter.Converter import KookAdapterConverter


def _convert(extra=None, channel_type="GROUP"):
    converter = KookAdapterConverter()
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


def test_group_message_keeps_group_id_and_channel_id():
    ev = _convert()
    assert ev["type"] == "message"
    assert ev["detail_type"] == "group"
    assert ev["group_id"] == "C1"
    assert ev["channel_id"] == "C1"


def test_group_message_maps_guild_id_from_extra():
    ev = _convert(extra={"guild_id": "G1"})
    assert ev["guild_id"] == "G1"
    assert ev["group_id"] == "C1"
    assert ev["channel_id"] == "C1"


def test_group_message_without_guild_id_omits_field():
    ev = _convert()
    assert "guild_id" not in ev


def test_private_message_has_no_channel_fields():
    ev = _convert(channel_type="PERSON")
    assert ev["detail_type"] == "private"
    assert "group_id" not in ev
    assert "channel_id" not in ev
    assert "guild_id" not in ev