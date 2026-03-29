[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src=".github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse KookAdapter" />

# ErisPulse KookAdapter

**Kook（開黑啦）機器人適配器 —— 基於 ErisPulse 框架。**

基於開源機器人框架 ErisPulse 的 Kook（開黑啦）機器人適配器，支援頻道 / 私訊訊息收發、KMarkdown、卡片訊息、@提及與回復等完整能力。

<p>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

項目目前已託管至PyPi，使用以下命令以完成安裝：
```bash
pip install ErisPulse-KookAdapter
```
此時執行`ep list`，應該可以看到`ErisPulse-KookAdapter`在已安裝的適配器列表中。

Python 包名為 `KookAdapter`；舊包名 `Kook` 保留為相容墊片一個過渡版本（`from Kook import KookAdapter` 仍可用，導入時提示 DeprecationWarning，下個大版本移除）。

## 使用
```python
from ErisPulse import sdk
adapter = sdk.adapter.get("Kook")
```
然後就可以對adapter變量進行適配器方法操作了。

適配器支援鏈式調用：
```python
# @用戶
await kook.Send.To("group", "頻道ID").At("用戶ID").Text("Hello")

# @多個用戶
await kook.Send.To("group", "頻道ID").At("用戶1").At("用戶2").Text("Hello")

# @全體
await kook.Send.To("group", "頻道ID").AtAll().Text("公告")

# 回復訊息
await kook.Send.To("group", "頻道ID").Reply("訊息ID").Text("回復內容")

# 組合使用
await kook.Send.To("group", "頻道ID").At("用戶ID").Reply("訊息ID").Text("Hello")
```

另外，支援不同訊息`SendDSL`調用：
```python
# 文字訊息
await kook.Send.To("group", "頻道ID").Text("Hello World")

# 圖片訊息
await kook.Send.To("group", "頻道ID").Image("http://example.com/image.jpg")

# 視訊訊息
await kook.Send.To("group", "頻道ID").Video("http://example.com/video.mp4")

# 檔案訊息
await kook.Send.To("group", "頻道ID").File("http://example.com/file.pdf")

# 語音訊息
await kook.Send.To("group", "頻道ID").Voice("http://example.com/voice.mp3")

# KMarkdown 訊息
await kook.Send.To("group", "頻道ID").Markdown("**粗體** *斜體*")

# 卡片訊息
await kook.Send.To("group", "頻道ID").Card({
    "type": "card",
    "theme": "primary",
    "size": "lg",
    "modules": [
        {"type": "header", "text": {"type": "plain-text", "content": "標題"}},
        {"type": "section", "text": {"type": "kmarkdown", "content": "內容"}}
    ]
})
```

### 私訊訊息
```python
# 發送私訊給指定用戶
await kook.Send.To("user", "用戶ID").Text("Hello")
await kook.Send.To("user", "用戶ID").Markdown("**私訊內容**")
await kook.Send.To("user", "用戶ID").Card({...})
```

### 訊息編輯與撤回
```python
# 發送訊息並獲取訊息ID
result = await kook.Send.To("group", "頻道ID").Markdown("**原始內容**")
msg_id = result["data"]["msg_id"]

# 編輯訊息（僅支援 KMarkdown 和 CardMessage）
await kook.Send.To("group", "頻道ID").Edit(msg_id, "**更新後的內容**")

# 撤回訊息
await kook.Send.To("group", "頻道ID").Recall(msg_id)

# 上傳本地檔案 並獲取檔案URL
result = await kook.Send.Upload("C:/path/to/image.jpg")
file_url = result["data"]["url"]
```


## 參考文件
- [Kook API 文件](https://developer.kookapp.cn/doc)  
- [ErisPulse 文件](https://erisdev.com)  
- [ErisPulse 主庫](https://github.com/ErisPulse/ErisPulse)
