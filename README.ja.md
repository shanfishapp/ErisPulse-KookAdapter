[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src=".github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse KookAdapter" />

# ErisPulse KookAdapter

**Kook（開黑啦）ボットアダプター —— ErisPulse フレームワークベース。**

<p>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

オープンソースボットフレームワーク ErisPulse の Kook（開黑啦）ボットアダプター。チャンネル / DM のメッセージ送受信、KMarkdown、カードメッセージ、@メンション、返信に対応する。

プロジェクトは PyPI でホストされている。以下のコマンドでインストール：
```bash
pip install ErisPulse-KookAdapter
```
このとき `ep list` を実行すると、インストール済みアダプターリストに `ErisPulse-KookAdapter` が表示されるはずである。

Python パッケージ名は `KookAdapter`；旧パッケージ名 `Kook` は 1 つの移行バージョンの間、互換シムとして保持される（`from Kook import KookAdapter` は引き続き使用可能で、インポート時に DeprecationWarning が表示される。次のメジャーバージョンで削除）。

## 使い方
```python
from ErisPulse import sdk
adapter = sdk.adapter.get("Kook")
```
その後、adapter 変数に対してアダプターメソッドを操作できる。

アダプターはチェーン呼び出しに対応：
```python
# @ユーザー
await kook.Send.To("group", "チャンネルID").At("ユーザーID").Text("Hello")

# @複数ユーザー
await kook.Send.To("group", "チャンネルID").At("ユーザー1").At("ユーザー2").Text("Hello")

# @全員
await kook.Send.To("group", "チャンネルID").AtAll().Text("お知らせ")

# メッセージへの返信
await kook.Send.To("group", "チャンネルID").Reply("メッセージID").Text("返信内容")

# 組み合わせ
await kook.Send.To("group", "チャンネルID").At("ユーザーID").Reply("メッセージID").Text("Hello")
```

また、異なるメッセージタイプの `SendDSL` 呼び出しに対応：
```python
# テキストメッセージ
await kook.Send.To("group", "チャンネルID").Text("Hello World")

# 画像メッセージ
await kook.Send.To("group", "チャンネルID").Image("http://example.com/image.jpg")

# 動画メッセージ
await kook.Send.To("group", "チャンネルID").Video("http://example.com/video.mp4")

# ファイルメッセージ
await kook.Send.To("group", "チャンネルID").File("http://example.com/file.pdf")

# 音声メッセージ
await kook.Send.To("group", "チャンネルID").Voice("http://example.com/voice.mp3")

# KMarkdown メッセージ
await kook.Send.To("group", "チャンネルID").Markdown("**太字** *斜体*")

# カードメッセージ
await kook.Send.To("group", "チャンネルID").Card({
    "type": "card",
    "theme": "primary",
    "size": "lg",
    "modules": [
        {"type": "header", "text": {"type": "plain-text", "content": "タイトル"}},
        {"type": "section", "text": {"type": "kmarkdown", "content": "内容"}}
    ]
})
```

### DM メッセージ
```python
# 指定ユーザーに DM を送信
await kook.Send.To("user", "ユーザーID").Text("Hello")
await kook.Send.To("user", "ユーザーID").Markdown("**DM 内容**")
await kook.Send.To("user", "ユーザーID").Card({...})
```

### メッセージ編集と撤回
```python
# メッセージを送信してメッセージ ID を取得
result = await kook.Send.To("group", "チャンネルID").Markdown("**元の内容**")
msg_id = result["data"]["msg_id"]

# メッセージ編集（KMarkdown と CardMessage のみ対応）
await kook.Send.To("group", "チャンネルID").Edit(msg_id, "**更新後の内容**")

# メッセージ撤回
await kook.Send.To("group", "チャンネルID").Recall(msg_id)

# ローカルファイルをアップロードしてファイル URL を取得
result = await kook.Send.Upload("C:/path/to/image.jpg")
file_url = result["data"]["url"]
```


## 参考ドキュメント
- [Kook API ドキュメント](https://developer.kookapp.cn/doc)  
- [ErisPulse ドキュメント](https://erisdev.com)  
- [ErisPulse メインリポジトリ](https://github.com/ErisPulse/ErisPulse)
