[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src=".github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse KookAdapter" />

# ErisPulse KookAdapter

**Kook (KaiHeiLa) bot adapter — built on the ErisPulse framework.**

<p>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

A Kook (KaiHeiLa) bot adapter for the open-source bot framework ErisPulse, supporting channel / DM message send/receive, KMarkdown, card messages, @mentions, and replies.

The project is hosted on PyPI; install with:
```bash
pip install ErisPulse-KookAdapter
```
Then run `ep list`; `ErisPulse-KookAdapter` should appear in the installed adapter list.

The Python package name is `KookAdapter`; the legacy package name `Kook` is kept as a compatibility shim for one transition version (`from Kook import KookAdapter` still works and emits a DeprecationWarning on import; it will be removed in the next major version).

## Usage
```python
from ErisPulse import sdk
adapter = sdk.adapter.get("Kook")
```
You can then call adapter methods on the adapter variable.

The adapter supports chained calls:
```python
# @user
await kook.Send.To("group", "channel-ID").At("user-ID").Text("Hello")

# @multiple users
await kook.Send.To("group", "channel-ID").At("user1").At("user2").Text("Hello")

# @all
await kook.Send.To("group", "channel-ID").AtAll().Text("Announcement")

# Reply to a message
await kook.Send.To("group", "channel-ID").Reply("message-ID").Text("Reply content")

# Combined
await kook.Send.To("group", "channel-ID").At("user-ID").Reply("message-ID").Text("Hello")
```

Different message types are also supported via `SendDSL`:
```python
# Text message
await kook.Send.To("group", "channel-ID").Text("Hello World")

# Image message
await kook.Send.To("group", "channel-ID").Image("http://example.com/image.jpg")

# Video message
await kook.Send.To("group", "channel-ID").Video("http://example.com/video.mp4")

# File message
await kook.Send.To("group", "channel-ID").File("http://example.com/file.pdf")

# Voice message
await kook.Send.To("group", "channel-ID").Voice("http://example.com/voice.mp3")

# KMarkdown message
await kook.Send.To("group", "channel-ID").Markdown("**bold** *italic*")

# Card message
await kook.Send.To("group", "channel-ID").Card({
    "type": "card",
    "theme": "primary",
    "size": "lg",
    "modules": [
        {"type": "header", "text": {"type": "plain-text", "content": "Title"}},
        {"type": "section", "text": {"type": "kmarkdown", "content": "Content"}}
    ]
})
```

### Direct Messages
```python
# Send a DM to a specific user
await kook.Send.To("user", "user-ID").Text("Hello")
await kook.Send.To("user", "user-ID").Markdown("**DM content**")
await kook.Send.To("user", "user-ID").Card({...})
```

### Message Editing and Recall
```python
# Send a message and get its message ID
result = await kook.Send.To("group", "channel-ID").Markdown("**original content**")
msg_id = result["data"]["msg_id"]

# Edit a message (KMarkdown and CardMessage only)
await kook.Send.To("group", "channel-ID").Edit(msg_id, "**updated content**")

# Recall a message
await kook.Send.To("group", "channel-ID").Recall(msg_id)

# Upload a local file and get the file URL
result = await kook.Send.Upload("C:/path/to/image.jpg")
file_url = result["data"]["url"]
```


## Reference Documentation
- [Kook API documentation](https://developer.kookapp.cn/doc)  
- [ErisPulse documentation](https://erisdev.com)  
- [ErisPulse main repository](https://github.com/ErisPulse/ErisPulse)
