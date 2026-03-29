[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# Kook Platform Features

KookAdapter is an adapter built on the Kook (KaiHeiLa) Bot WebSocket protocol, integrating all Kook feature modules and providing a unified event-handling and message-operation interface.

---

## Document Info

- Module version: 4.3.7
- Maintainer: ShanFish
- Last updated: 2026-11-10

## Basics

- Platform: Kook (formerly KaiHeiLa) is a community platform supporting text, voice, and video communication, with a complete Bot development interface
- Adapter name: KookAdapter
- Python package name: `KookAdapter` (the legacy package name `Kook` is kept as a transition shim, emitting a DeprecationWarning on import; removed in the next major version)
- Multi-account: multiple Kook bots can be configured simultaneously
- Connection: WebSocket long connection (via the Kook gateway)
- Authentication: identity authentication based on the Bot Token
- Chain modifiers: `.Reply()`, `.At()`, `.AtAll()` etc. supported
- OneBot12 compatibility: sending OneBot12-format messages supported

## Configuration

KookAdapter supports multi-account configuration; each account corresponds to an independent Kook bot.

```toml
# config.toml
# Account 1
[KookAdapter.accounts.default]
token = "YOUR_BOT_TOKEN"     # Kook Bot Token (required, format: Bot xxx/xxx)
bot_id = ""                   # Bot user ID (optional; parsed from the token when omitted)
compress = true               # Enable WebSocket compression (optional, default true)
enabled = true                # Enable this account (optional, default true)

# Account 2
[KookAdapter.accounts.bot2]
token = "ANOTHER_BOT_TOKEN"
bot_id = ""
enabled = true
```

> Legacy config compatibility: if an old single-account `[KookAdapter]` config (with token) is detected, it is automatically migrated to `accounts.default`.

**Configuration keys (per account):**
- `token`: the Kook Bot's Token (required), obtained from the [Kook developer center](https://developer.kookapp.cn), format `Bot xxx/xxx`
- `bot_id`: the Bot's user ID (optional); when omitted the adapter tries to parse it from the token. Filling it manually is recommended for accuracy
- `compress`: whether to enable WebSocket data compression (optional, default `true`); when enabled, data is decompressed with zlib
- `enabled`: whether to enable this account (optional, default true)

**API environment:**
- Kook API base address: `https://www.kookapp.cn/api/v3`
- The WebSocket gateway is obtained dynamically via the API: `POST /gateway/index`

## Standardization Alignment (4.3.2)

### Events and Accounts

- **Event `self.account_id` injection**: all events carry the name of the account that produced them; under multi-account, `event.reply()` automatically sends through that account

### Api Signature Alignment

| Action | Signature | Description |
|------|------|------|
| get_channel_info | `(guild_id, channel_id)` | New signature with guild_id first; passing a single positional argument stays compatible with the old signature (treated as channel_id) |
| get_channel_member_list | `(guild_id, channel_id)` | Same compatibility rule |
| get_channel_list | `(guild_id, page=1, page_size=50, *, joined_only=False)` | Accepts the standard joined_only parameter; True is currently unsupported and returns 10004 without a platform request; legacy paging parameters remain usable and return the corresponding page |
| get_user_info | `(user_id)` | Always includes user_remark; the platform provides no user remark, so an empty string is returned, never substituted with the nickname |
| get_guild_info / get_guild_list | - | data uses fields like `guild_id` / `guild_name` (legacy `group_*` fields are kept to avoid breaking existing callers) |

### Error Codes

Error codes are standardized per the SDK; Kook's raw platform error codes (401xx/4xxxx etc.) are no longer used directly as retcode:

| retcode | Description |
|---------|------|
| 0 | Success (`message` is an empty string on success) |
| 33001 | Network error (request failure, account API instance not initialized, etc.) |
| 34100 | Platform error (Kook returned a non-0 code; the original response is kept in `kook_raw`, the original code stored separately in `kook_code`) |
| 10002 | Unsupported action (`get_guild_member_info` / `get_guild_member_list` / `set_guild_name` / `leave_guild` / `leave_channel` return it explicitly; fragmented file actions and `get_file` with non-http(s) `file_id` return 10002; unknown API endpoints no longer throw and uniformly return 10002) |
| 10003 | File action parameter error (`upload_file`/`get_file` missing the payload for the type or the file_id) |
| 10004 | Unsupported parameter (get_channel_list does not support joined_only=True; get_file remote resources do not support type=path) |

## v5 Paradigm Update (4.1.0)

This adapter has completed v5 paradigm alignment (incremental upgrade, API-compatible):

- **BaseConverter inheritance**: converter common fields are built by the framework's `build_base_event`
- **Api DSL**: standard Api action mapping (see below)
- **Standard keyboard segment**: `{"type": "keyboard", "data": {"rows": [[{"label", "type": "callback|link", "data"}]]}}` — text + keyboard are automatically combined into a Kook card message (section + action-group); the .Keyboard(rows) modifier accepts the generic structure
- **spawn_background task ownership**: connection tasks now use runtime.spawn_background
- **Framework soft dependency**: runtime detection of ErisPulse>=2.7.1 with a prompt; version logged at startup

### Standard Api Actions

```python
from ErisPulse import sdk
kook = sdk.adapter.get("kook")

result = await kook.Api.get_self_info()              # GET /users/@me
result = await kook.Api.get_user_info(user_id)       # POST /user/view
result = await kook.Api.get_guild_info(guild_id)     # POST /guild/view (data uses guild_id / guild_name)
result = await kook.Api.get_guild_list()             # POST /guild/list
result = await kook.Api.get_channel_info(guild_id, channel_id)  # POST /channel/view (new signature, guild_id first)
result = await kook.Api.get_channel_list(guild_id)   # POST /channel/list
await kook.Api.delete_message(msg_id)                # POST /message/delete
result = await kook.Api.Using("main").get_self_info()
```

### Buttons (keyboard)

```python
rows = [[{"label": "Option A", "type": "callback", "data": "vote:A"},
         {"label": "Website",  "type": "link",     "data": "https://example.com"}]]
await kook.Send.To("channel", channel_id).Keyboard(rows).Text("Please choose")
# Text and buttons are automatically combined into a Kook card message (section + action-group)

# Button click callback (standard fields)
from ErisPulse.Core.Event import notice

@notice.on_notice()
async def handle_button(event):
    if event.get("platform") == "kook" and event.get("button_data"):
        data = event["button_data"]
```

---
## Supported Send Types

All send methods use chained syntax, e.g.:
```python
from ErisPulse.Core import adapter
kook = adapter.get("kook")

await kook.Send.To("group", channel_id).Text("Hello World!")
```

Supported send types:
- `.Text(text: str)`: send a plain text message.
- `.Image(file: bytes | str)`: send an image message; file path, URL, or binary data supported.
- `.Video(file: bytes | str)`: send a video message; file path, URL, or binary data supported.
- `.File(file: bytes | str, filename: str = None)`: send a file message; file path, URL, or binary data supported.
- `.Voice(file: bytes | str)`: send a voice message; file path, URL, or binary data supported.
- `.Markdown(text: str)`: send a KMarkdown-format message.
- `.Card(card_data: dict)`: send a card message (CardMessage).
- `.MergeForward(nodes, title="Merged chat history")`: send a merged-forward message (rendered as a card: title header + one section per message, KMD escaping, ≤40 nodes).
- `.Raw_ob12(message: List[Dict], **kwargs)`: send an OneBot12-format message.

### Chain Modifiers (composable)

Chain modifiers return `self`, support chaining, and must be called before the final send method:

- `.Reply(message_id: str)`: reply to (quote) a specific message.
- `.At(user_id: str)`: @ a specific user; call multiple times to @ multiple users.
- `.AtAll()`: @ everyone.

### Chaining Examples

```python
# Basic send
await kook.Send.To("group", channel_id).Text("Hello")

# Reply to a message
await kook.Send.To("group", channel_id).Reply(msg_id).Text("Reply message")

# @user
await kook.Send.To("group", channel_id).At("user_id").Text("Hi")

# @multiple users
await kook.Send.To("group", channel_id).At("user1").At("user2").Text("Multi-user @")

# @all
await kook.Send.To("group", channel_id).AtAll().Text("Announcement")

# Combined
await kook.Send.To("group", channel_id).Reply(msg_id).At("user_id").Text("Composite message")
```

### OneBot12 Message Support

The adapter supports sending OneBot12-format messages for cross-platform message compatibility:

```python
# Send an OneBot12-format message
ob12_msg = [{"type": "text", "data": {"text": "Hello"}}]
await kook.Send.To("group", channel_id).Raw_ob12(ob12_msg)

# With chain modifiers
ob12_msg = [{"type": "text", "data": {"text": "Reply message"}}]
await kook.Send.To("group", channel_id).Reply(msg_id).Raw_ob12(ob12_msg)

# Use mention and reply segments inside Raw_ob12
ob12_msg = [
    {"type": "text", "data": {"text": "Hello "}},
    {"type": "mention", "data": {"user_id": "user_id"}},
    {"type": "reply", "data": {"message_id": "msg_id"}}
]
await kook.Send.To("group", channel_id).Raw_ob12(ob12_msg)
```

### Extra Operation Methods

Besides sending messages, the Kook adapter supports:

```python
# Edit a message (KMarkdown type=9 and CardMessage type=10 only)
await kook.Send.To("group", channel_id).Edit(msg_id, "**updated content**")

# Recall a message
await kook.Send.To("group", channel_id).Recall(msg_id)

# Upload a file (get the file URL)
result = await kook.Send.Upload("C:/path/to/file.jpg")
file_url = result["data"]["url"]
```

### Standard File Actions (OneBot12 file resource model)

- `upload_file`: registers the resource via `/asset/create` (single multipart upload). `type=url/path/data` correspond to URL download, local path, and byte upload respectively; on success both `data.file_id` and `data.url` are the resource URL, directly usable as the send `file_url`. The `headers`/`sha256` parameters are not consumed. Platform failures pass through the original response (`kook_raw`).
- `get_file`: Kook resource registration produces http(s) URLs. When `file_id` is http(s), `type=url` returns that address as-is (with `name`), `type=data` downloads the bytes, `type=path` returns 10004; non-http(s) `file_id` returns 10002.
- Fragmented actions (`upload_file_fragmented*` / `get_file_fragmented*`): asset/create has no fragmented interface; returns 10002 (the framework's default file backend can serve as fallback).

## Send Method Return Value

All send methods return a Task object; await it directly to get the send result. Results follow the ErisPulse adapter standardization return spec:

```python
{
    "status": "ok",           // Execution status: "ok" or "failed"
    "retcode": 0,             // Return code (0 success; platform errors uniformly 34100)
    "data": {...},            // Response data
    "message_id": "xxx",      // Message ID
    "message": "",            // Error message (empty string on success)
    "kook_raw": {...},        // Original response data
    "kook_code": 0            // Kook original code (kept on error)
}
```

### Error Code Notes

| retcode | Description |
|---------|------|
| 0 | Success |
| 33001 | Network error (request failure, account API instance not initialized, etc.) |
| 34100 | Platform error (Kook returned a non-0 code; original response kept in `kook_raw`, original code stored separately in `kook_code`) |
| 10002 | Unsupported action (see the error code spec in "Standardization Alignment (4.3.2)"; fragmented file actions and `get_file` with non-http(s) `file_id`) |
| 10003 | File action parameter error (missing the payload for the type or the file_id) |
| 10004 | Unsupported retrieval method (`get_file` remote resources do not support type=path) |

## Platform-Specific Event Types

Check `platform=="kook"` before using this platform's features.

### Key Differences

1. **Channel system**: Kook uses a two-level structure of server (Guild) and channel (Channel); the channel is the basic send target for messages
2. **Message types**: Kook supports text(1), image(2), video(3), file(4), voice(8), KMarkdown(9), card message(10), and more
3. **DM system**: Kook distinguishes channel messages from DMs, using different API endpoints
4. **Message sequence numbers**: Kook WebSocket uses `sn` sequence numbers to guarantee message ordering, with message buffering and out-of-order reordering
5. **Message editing and recall**: editing sent messages (KMarkdown and CardMessage only) and recalling messages are supported

### Extension Fields

- All platform-specific fields are prefixed with `kook_`
- Original data is kept in the `kook_raw` field
- `kook_raw_type` identifies the original Kook message type number (e.g. `1` for text, `255` for notice events)
- The event's `self.account_id` is the name of the account that produced the event (under multi-account, `event.reply()` automatically uses that account)

### Special Field Examples

```python
# Channel text message
{
  "type": "message",
  "detail_type": "group",
  "user_id": "user-ID",
  "group_id": "channel-ID",
  "channel_id": "channel-ID",
  "message_id": "message-ID",
  "self": {
    "platform": "kook",
    "user_id": "BotID",
    "account_id": "default"
  },
  "kook_raw": {...},
  "kook_raw_type": "1",
  "message": [
    {"type": "text", "data": {"text": "Hello"}}
  ],
  "alt_message": "Hello"
}

# Message with an image
{
  "type": "message",
  "detail_type": "group",
  "user_id": "user-ID",
  "group_id": "channel-ID",
  "channel_id": "channel-ID",
  "message_id": "message-ID",
  "kook_raw": {...},
  "kook_raw_type": "2",
  "message": [
    {"type": "image", "data": {"file": "image-URL", "url": "image-URL"}}
  ],
  "alt_message": "Image content"
}

# KMarkdown message
{
  "type": "message",
  "detail_type": "group",
  "user_id": "user-ID",
  "group_id": "channel-ID",
  "message_id": "message-ID",
  "kook_raw": {...},
  "kook_raw_type": "9",
  "message": [
    {"type": "text", "data": {"text": "Parsed plain text"}}
  ]
}

# Card message
{
  "type": "message",
  "detail_type": "group",
  "user_id": "user-ID",
  "group_id": "channel-ID",
  "message_id": "message-ID",
  "kook_raw": {...},
  "kook_raw_type": "10",
  "message": [
    {"type": "json", "data": {"data": "Card JSON content"}}
  ]
}

# Private message
{
  "type": "message",
  "detail_type": "private",
  "user_id": "user-ID",
  "message_id": "message-ID",
  "kook_raw": {...},
  "kook_raw_type": "1",
  "message": [
    {"type": "text", "data": {"text": "DM content"}}
  ]
}
```

### Message Segment Types

Kook message types are automatically converted to the corresponding segments based on the `type` field:

| Kook type | Converted type | Description |
|---|---|---|
| 1 | `text` | Text message |
| 2 | `image` | Image message |
| 3 | `video` | Video message |
| 4 | `file` | File message |
| 8 | `audio` | Voice message (`attachments.name` carries `name` when available) |
| 9 | `text` | KMarkdown message (plain text content extracted) |
| 10 | `json` | Card message (original JSON) |

Segment structure example:
```json
{
  "type": "image",
  "data": {
    "file": "image-URL",
    "url": "image-URL"
  }
}
```

### Mention Segment

When a message contains @ information, a `mention` segment is inserted before the message segments:

```json
{
  "type": "mention",
  "data": {
    "user_id": "mentioned-user-ID"
  }
}
```

### mention_all Segment

When a message is @all, a `mention_all` segment is inserted:

```json
{
  "type": "mention_all",
  "data": {}
}
```

## WebSocket Connection

### Connection Flow

1. Call `POST /gateway/index` with the Bot Token to get the WebSocket gateway address
2. Connect to the WebSocket gateway
3. Receive the HELLO (s=1) signal and verify the connection state
4. Start the heartbeat loop (PING, s=2, every 30 seconds)
5. Receive message events (s=0), using sn sequence numbers to guarantee ordering
6. Receive the heartbeat response PONG (s=3)

### Signal Types

| Signal | s value | Description |
|------|-----|------|
| HELLO | 1 | Server welcome signal, received after a successful connection |
| PING | 2 | Client heartbeat, sent every 30 seconds, carrying the current sn |
| PONG | 3 | Heartbeat response |
| RESUME | 4 | Connection-resume signal, carrying sn to restore the session |
| RECONNECT | 5 | Server requests a reconnect; the gateway must be re-fetched |
| RESUME_ACK | 6 | RESUME success response |

### Disconnect and Reconnect

- After an abnormal disconnect, the adapter automatically retries the connection
- If `sn > 0` previously, it first tries RESUME (s=4) to restore the connection
- After RESUME fails, sn and the message queue are reset and a fresh connection is made (HELLO flow)
- On receiving RECONNECT (s=5), state is cleared and the connection is re-established

### Message Sequence Mechanism

Kook WebSocket uses `sn` (an incrementing sequence number) to guarantee message ordering:

- sn increments with each message event (s=0) received
- If received message sn values are non-contiguous, buffering mode is entered
- Messages in the buffer are sorted by sn and processed in order once the missing messages arrive
- Buffering mode exits automatically once the buffer is drained

## Usage Examples

### Handling Channel Messages

```python
from ErisPulse.Core.Event import message
from ErisPulse import sdk

kook = sdk.adapter.get("kook")

@message.on_message()
async def handle_group_msg(event):
    if event.get("platform") != "kook":
        return
    if event.get("detail_type") != "group":
        return

    text = event.get_text()
    channel_id = event.get("group_id")

    if text == "hello":
        await kook.Send.To("group", channel_id).Text("Hello!")
```

### Handling Private Messages

```python
@message.on_message()
async def handle_private_msg(event):
    if event.get("platform") != "kook":
        return
    if event.get("detail_type") != "private":
        return

    text = event.get_text()
    user_id = event.get("user_id")

    await kook.Send.To("user", user_id).Text(f"You said: {text}")
```

### Handling Notice Events (reactions etc.)

```python
from ErisPulse.Core.Event import notice

@notice.on_notice()
async def handle_notice(event):
    if event.get("platform") != "kook":
        return

    sub_type = event.get("sub_type")

    if sub_type == "added_reaction":
        emoji = event.get("emoji", {})
        user_id = event.get("user_id")
        msg_id = event.get("message_id")
        print(f"User {user_id} added a reaction to message {msg_id}")

    elif sub_type == "deleted_reaction":
        emoji = event.get("emoji", {})
        user_id = event.get("user_id")
        msg_id = event.get("message_id")
        print(f"User {user_id} removed a reaction from message {msg_id}")
```

### Sending Media Messages

```python
# Send an image (URL)
await kook.Send.To("group", channel_id).Image("https://example.com/image.png")

# Send an image (binary)
with open("image.png", "rb") as f:
    image_bytes = f.read()
await kook.Send.To("group", channel_id).Image(image_bytes)

# Send a video
await kook.Send.To("group", channel_id).Video("https://example.com/video.mp4")

# Send a file
await kook.Send.To("group", channel_id).File("https://example.com/file.pdf", filename="document.pdf")

# Send voice
await kook.Send.To("group", channel_id).Voice("https://example.com/voice.mp3")
```

### Sending KMarkdown and Card Messages

```python
# KMarkdown
await kook.Send.To("group", channel_id).Markdown("**bold** *italic* [link](https://example.com)")

# Card message
card = {
    "type": "card",
    "theme": "primary",
    "size": "lg",
    "modules": [
        {"type": "header", "text": {"type": "plain-text", "content": "Title"}},
        {"type": "section", "text": {"type": "kmarkdown", "content": "Content"}}
    ]
}
await kook.Send.To("group", channel_id).Card(card)
```

### Message Editing and Recall

```python
# Send a message
result = await kook.Send.To("group", channel_id).Markdown("**original content**")
msg_id = result["data"]["msg_id"]

# Edit a message (KMarkdown and CardMessage only)
await kook.Send.To("group", channel_id).Edit(msg_id, "**updated content**")

# Recall a message
await kook.Send.To("group", channel_id).Recall(msg_id)
```

### Handling DM Edit and Delete Notices

```python
@notice.on_notice()
async def handle_private_notice(event):
    if event.get("platform") != "kook":
        return

    sub_type = event.get("sub_type")

    if sub_type == "updated_private_message":
        msg_id = event.get("message_id")
        content = event.get("content")
        print(f"DM updated: {msg_id}, new content: {content}")

    elif sub_type == "deleted_private_message":
        msg_id = event.get("message_id")
        print(f"DM deleted: {msg_id}")
```
