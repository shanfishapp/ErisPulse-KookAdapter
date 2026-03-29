[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# Kook プラットフォーム機能ドキュメント

KookAdapter は Kook（開黑啦）Bot WebSocket プロトコルベースのアダプターで、Kook の全機能モジュールを統合し、統一的なイベント処理とメッセージ操作インターフェースを提供する。

---

## ドキュメント情報

- 対応モジュールバージョン: 4.3.7
- メンテナー: ShanFish
- 最終更新: 2026-11-10

## 基本情報

- プラットフォーム概要：Kook（旧開黑啦）はテキスト・音声・映像通信に対応するコミュニティプラットフォームで、完全な Bot 開発インターフェースを提供
- アダプター名：KookAdapter
- Python パッケージ名：`KookAdapter`（旧パッケージ名 `Kook` は移行シムとして保持、インポート時に DeprecationWarning、次のメジャーバージョンで削除）
- マルチアカウント：複数の Kook ボットを同時設定可能
- 接続方式：WebSocket 長時間接続（Kook ゲートウェイ経由）
- 認証方式：Bot Token による身分認証
- チェーン修飾：`.Reply()`、`.At()`、`.AtAll()` などのチェーン修飾メソッドに対応
- OneBot12 互換：OneBot12 形式メッセージの送信に対応

## 設定

KookAdapter はマルチアカウント設定に対応。各アカウントは独立した Kook ボットに対応する。

```toml
# config.toml
# アカウント 1
[KookAdapter.accounts.default]
token = "YOUR_BOT_TOKEN"     # Kook Bot Token（必須、形式: Bot xxx/xxx）
bot_id = ""                   # Bot ユーザーID（任意、未入力なら token から解析）
compress = true               # WebSocket 圧縮の有効化（任意、デフォルト true）
enabled = true                # 有効化（任意、デフォルト true）

# アカウント 2
[KookAdapter.accounts.bot2]
token = "ANOTHER_BOT_TOKEN"
bot_id = ""
enabled = true
```

> 旧設定互換：旧単一アカウント `[KookAdapter]` 設定（token を含む）を検出すると、自動的に `accounts.default` へ移行する。

**設定項目の説明（アカウントごと）：**
- `token`：Kook Bot の Token（必須）。[Kook 開発者センター](https://developer.kookapp.cn) から取得、形式は `Bot xxx/xxx`
- `bot_id`：Bot のユーザーID（任意）。未入力の場合アダプターが token からの自動解析を試みる。正確性のため手動入力を推奨
- `compress`：WebSocket データ圧縮の有効化（任意、デフォルト `true`）。有効時は zlib でデータを解凍
- `enabled`：当該アカウントの有効化（任意、デフォルト true）

**API 環境：**
- Kook API ベースアドレス：`https://www.kookapp.cn/api/v3`
- WebSocket ゲートウェイは API で動的取得：`POST /gateway/index`

## 標準化アラインメント（4.3.2）

### イベントとアカウント

- **イベント `self.account_id` 注入**：すべてのイベントは生成したアカウント名を伴う。マルチアカウント時 `event.reply()` は自動的にそのアカウントで送信を受理

### Api シグネチャアラインメント

| アクション | シグネチャ | 説明 |
|------|------|------|
| get_channel_info | `(guild_id, channel_id)` | 新シグネチャは guild_id が先頭；位置引数 1 つのみの場合は旧シグネチャ互換（channel_id とみなす） |
| get_channel_member_list | `(guild_id, channel_id)` | 同上の互換ルール |
| get_channel_list | `(guild_id, page=1, page_size=50, *, joined_only=False)` | 標準 joined_only パラメーターを受け付ける；現在 True は非対応で 10004 を返しプラットフォームリクエストは発行しない；旧ページングパラメーターは引き続き使用可能で対応ページを返す |
| get_user_info | `(user_id)` | user_remark を必ず含む；プラットフォームはユーザー備考を提供しないため空文字列を返し、ニックネームで代替しない |
| get_guild_info / get_guild_list | - | data は `guild_id` / `guild_name` などのフィールドを使用（旧 `group_*` フィールドは既存呼び出し元の破壊を避けるため保持） |

### エラーコード仕様

エラーコードは SDK に従い標準化済み。Kook プラットフォームの元のエラーコード（401xx/4xxxx など）は直接 retcode として使わない：

| retcode | 説明 |
|---------|------|
| 0 | 成功（成功レスポンスの `message` は空文字列） |
| 33001 | ネットワークエラー（リクエスト異常、アカウント API インスタンス未初期化など） |
| 34100 | プラットフォームエラー（Kook が非 0 code を返した場合；元のレスポンスは `kook_raw` に保持、元の code は `kook_code` フィールドに別途保存） |
| 10002 | 非対応アクション（`get_guild_member_info` / `get_guild_member_list` / `set_guild_name` / `leave_guild` / `leave_channel` は明示的に返す；フラグメントファイルアクションと非 http(s) `file_id` の `get_file` は 10002 を返す；未知 API endpoint は例外を投げず統一して 10002 を返す） |
| 10003 | ファイルアクションパラメーターエラー（`upload_file`/`get_file` に type 対応ペイロードまたは file_id がない） |
| 10004 | 非対応パラメーター（get_channel_list は joined_only=True 非対応；get_file リモートリソースは type=path 非対応） |

## v5 パラダイム更新（4.1.0）

本アダプターは v5 パラダイムアラインメント済み（増分アップグレード、API 互換）：

- **BaseConverter 継承**：コンバーター共通フィールドはフレームワーク `build_base_event` が構築
- **Api DSL**：標準 Api アクションマッピング（下記参照）
- **標準 keyboard セグメント**：`{"type": "keyboard", "data": {"rows": [[{"label", "type": "callback|link", "data"}]]}}` テキスト+キーボードは自動的に Kook カードメッセージ（section + action-group）に組み合わせ；.Keyboard(rows) 修飾子は汎用構造を受け付ける
- **spawn_background タスク帰属**：接続タスクは runtime.spawn_background に変更
- **フレームワークソフト依存**：実行時に ErisPulse>=2.7.1 を検出して提示；起動時にバージョンログを出力

### 標準 Api アクション

```python
from ErisPulse import sdk
kook = sdk.adapter.get("kook")

result = await kook.Api.get_self_info()              # GET /users/@me
result = await kook.Api.get_user_info(user_id)       # POST /user/view
result = await kook.Api.get_guild_info(guild_id)     # POST /guild/view（data は guild_id / guild_name を使用）
result = await kook.Api.get_guild_list()             # POST /guild/list
result = await kook.Api.get_channel_info(guild_id, channel_id)  # POST /channel/view（新シグネチャ guild_id 先頭）
result = await kook.Api.get_channel_list(guild_id)   # POST /channel/list
await kook.Api.delete_message(msg_id)                # POST /message/delete
result = await kook.Api.Using("main").get_self_info()
```

### ボタン（keyboard）

```python
rows = [[{"label": "選択肢A", "type": "callback", "data": "vote:A"},
         {"label": "公式サイト",  "type": "link",     "data": "https://example.com"}]]
await kook.Send.To("channel", channel_id).Keyboard(rows).Text("選択してください")
# テキストとボタンは自動的に Kook カードメッセージ（section + action-group）に組み合わせ

# ボタンクリックコールバック（標準フィールド）
from ErisPulse.Core.Event import notice

@notice.on_notice()
async def handle_button(event):
    if event.get("platform") == "kook" and event.get("button_data"):
        data = event["button_data"]
```

---
## 対応する送信タイプ

すべての送信メソッドはチェーン構文で実装。例：
```python
from ErisPulse.Core import adapter
kook = adapter.get("kook")

await kook.Send.To("group", channel_id).Text("Hello World!")
```

対応する送信タイプ：
- `.Text(text: str)`：プレーンテキストメッセージ送信。
- `.Image(file: bytes | str)`：画像メッセージ送信。ファイルパス・URL・バイナリデータ対応。
- `.Video(file: bytes | str)`：動画メッセージ送信。ファイルパス・URL・バイナリデータ対応。
- `.File(file: bytes | str, filename: str = None)`：ファイルメッセージ送信。ファイルパス・URL・バイナリデータ対応。
- `.Voice(file: bytes | str)`：音声メッセージ送信。ファイルパス・URL・バイナリデータ対応。
- `.Markdown(text: str)`：KMarkdown 形式メッセージ送信。
- `.Card(card_data: dict)`：カードメッセージ（CardMessage）送信。
- `.MergeForward(nodes, title="合并聊天记录")`：マージ転送メッセージ送信（カードにレンダリング：タイトル header + メッセージごとに 1 section、KMD エスケープ、≤40 ノード）。
- `.Raw_ob12(message: List[Dict], **kwargs)`：OneBot12 形式メッセージ送信。

### チェーン修飾メソッド（組み合わせ可能）

チェーン修飾メソッドは `self` を返し、チェーン呼び出しに対応。最終送信メソッドの前に呼び出す必要がある：

- `.Reply(message_id: str)`：指定メッセージに返信（引用）。
- `.At(user_id: str)`：指定ユーザーを @。複数回呼び出して複数ユーザーを @ 可能。
- `.AtAll()`：全員を @。

### チェーン呼び出し例

```python
# 基本送信
await kook.Send.To("group", channel_id).Text("Hello")

# メッセージへの返信
await kook.Send.To("group", channel_id).Reply(msg_id).Text("返信メッセージ")

# @ユーザー
await kook.Send.To("group", channel_id).At("user_id").Text("こんにちは")

# @複数ユーザー
await kook.Send.To("group", channel_id).At("user1").At("user2").Text("複数ユーザー@")

# @全員
await kook.Send.To("group", channel_id).AtAll().Text("お知らせ")

# 組み合わせ
await kook.Send.To("group", channel_id).Reply(msg_id).At("user_id").Text("複合メッセージ")
```

### OneBot12 メッセージ対応

アダプターは OneBot12 形式メッセージの送信に対応し、クロスプラットフォームメッセージ互換を容易にする：

```python
# OneBot12 形式メッセージ送信
ob12_msg = [{"type": "text", "data": {"text": "Hello"}}]
await kook.Send.To("group", channel_id).Raw_ob12(ob12_msg)

# チェーン修飾と組み合わせ
ob12_msg = [{"type": "text", "data": {"text": "返信メッセージ"}}]
await kook.Send.To("group", channel_id).Reply(msg_id).Raw_ob12(ob12_msg)

# Raw_ob12 内で mention と reply セグメントを使用
ob12_msg = [
    {"type": "text", "data": {"text": "Hello "}},
    {"type": "mention", "data": {"user_id": "user_id"}},
    {"type": "reply", "data": {"message_id": "msg_id"}}
]
await kook.Send.To("group", channel_id).Raw_ob12(ob12_msg)
```

### 追加操作メソッド

メッセージ送信のほか、Kook アダプターは以下の操作に対応：

```python
# メッセージ編集（KMarkdown type=9 と CardMessage type=10 のみ対応）
await kook.Send.To("group", channel_id).Edit(msg_id, "**更新後の内容**")

# メッセージ撤回
await kook.Send.To("group", channel_id).Recall(msg_id)

# ファイルアップロード（ファイル URL 取得）
result = await kook.Send.Upload("C:/path/to/file.jpg")
file_url = result["data"]["url"]
```

### 標準ファイルアクション（OneBot12 ファイルリソースモデル）

- `upload_file`：`/asset/create` 経由でリソースを登記（multipart 単回アップロード）。`type=url/path/data` はそれぞれ URL ダウンロード・ローカルパス・バイトアップロードに対応；成功時 `data.file_id` と `data.url` はいずれもリソース URL で、送信 `file_url` としてそのまま使用可能。`headers`/`sha256` パラメーターは消費しない。プラットフォーム失敗は元のレスポンスを透過（`kook_raw`）。
- `get_file`：Kook リソース登記の産物は http(s) URL。`file_id` が http(s) の場合 `type=url` はそのアドレスをそのまま返す（`name` 付き）、`type=data` はバイトをダウンロード、`type=path` は 10004 を返す；非 http(s) `file_id` は 10002 を返す。
- フラグメントアクション（`upload_file_fragmented*` / `get_file_fragmented*`）：asset/create にフラグメントインターフェースはなく 10002 を返す（フレームワークデフォルトファイルバックエンドがフォールバック可能）。

## 送信メソッドの戻り値

すべての送信メソッドは Task オブジェクトを返し、直接 await して送信結果を取得できる。戻り結果は ErisPulse アダプター標準化戻り値仕様に従う：

```python
{
    "status": "ok",           // 実行状態: "ok" または "failed"
    "retcode": 0,             // 戻りコード（0 成功、プラットフォームエラーは統一 34100）
    "data": {...},            // レスポンスデータ
    "message_id": "xxx",      // メッセージID
    "message": "",            // エラーメッセージ（成功レスポンスは空文字列）
    "kook_raw": {...},        // 元のレスポンスデータ
    "kook_code": 0            // Kook 元の code（エラー時に保持）
}
```

### エラーコード説明

| retcode | 説明 |
|---------|------|
| 0 | 成功 |
| 33001 | ネットワークエラー（リクエスト異常、アカウント API インスタンス未初期化など） |
| 34100 | プラットフォームエラー（Kook が非 0 code を返す。元のレスポンスは `kook_raw` に保持、元の code は `kook_code` に別途保存） |
| 10002 | 非対応アクション（「標準化アラインメント（4.3.2）」のエラーコード仕様参照；フラグメントファイルアクションと非 http(s) `file_id` の `get_file`） |
| 10003 | ファイルアクションパラメーターエラー（type 対応ペイロードまたは file_id がない） |
| 10004 | 非対応の取得方式（`get_file` リモートリソースは type=path 非対応） |

## 固有イベントタイプ

本平台の機能を使う前に `platform=="kook"` の検出が必要。

### 核心差異点

1. **チャンネルシステム**：Kook はサーバー（Guild）とチャンネル（Channel）の 2 層構造を使い、チャンネルがメッセージの基本送信ターゲット
2. **メッセージタイプ**：Kook はテキスト(1)、画像(2)、動画(3)、ファイル(4)、音声(8)、KMarkdown(9)、カードメッセージ(10)など複数のメッセージタイプに対応
3. **DM システム**：Kook はチャンネルメッセージと DM を区別し、異なる API エンドポイントを使う
4. **メッセージ序号**：Kook WebSocket は `sn` 序号でメッセージの順序性を保証し、メッセージ一時保存と順序外再整列に対応
5. **メッセージ編集と撤回**：送信済みメッセージの編集（KMarkdown と CardMessage のみ）と撤回に対応

### 拡張フィールド

- すべての固有フィールドは `kook_` プレフィックスで識別
- 元データは `kook_raw` フィールドに保持
- `kook_raw_type` は元の Kook メッセージタイプ番号を識別（例：`1` はテキスト、`255` は通知イベント）
- イベントの `self.account_id` はイベントを生成したアカウント名（マルチアカウント時 `event.reply()` は自動的にそのアカウントで受理）

### 特殊フィールド例

```python
# チャンネルテキストメッセージ
{
  "type": "message",
  "detail_type": "group",
  "user_id": "ユーザーID",
  "group_id": "チャンネルID",
  "channel_id": "チャンネルID",
  "message_id": "メッセージID",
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

# 画像付きメッセージ
{
  "type": "message",
  "detail_type": "group",
  "user_id": "ユーザーID",
  "group_id": "チャンネルID",
  "channel_id": "チャンネルID",
  "message_id": "メッセージID",
  "kook_raw": {...},
  "kook_raw_type": "2",
  "message": [
    {"type": "image", "data": {"file": "画像URL", "url": "画像URL"}}
  ],
  "alt_message": "画像内容"
}

# KMarkdown メッセージ
{
  "type": "message",
  "detail_type": "group",
  "user_id": "ユーザーID",
  "group_id": "チャンネルID",
  "message_id": "メッセージID",
  "kook_raw": {...},
  "kook_raw_type": "9",
  "message": [
    {"type": "text", "data": {"text": "解析後のプレーンテキスト"}}
  ]
}

# カードメッセージ
{
  "type": "message",
  "detail_type": "group",
  "user_id": "ユーザーID",
  "group_id": "チャンネルID",
  "message_id": "メッセージID",
  "kook_raw": {...},
  "kook_raw_type": "10",
  "message": [
    {"type": "json", "data": {"data": "カードJSON内容"}}
  ]
}

# プライベートメッセージ
{
  "type": "message",
  "detail_type": "private",
  "user_id": "ユーザーID",
  "message_id": "メッセージID",
  "kook_raw": {...},
  "kook_raw_type": "1",
  "message": [
    {"type": "text", "data": {"text": "DM 内容"}}
  ]
}
```

### メッセージセグメントタイプ

Kook のメッセージタイプは `type` フィールドに応じて対応セグメントに自動変換される：

| Kook type | 変換タイプ | 説明 |
|---|---|---|
| 1 | `text` | テキストメッセージ |
| 2 | `image` | 画像メッセージ |
| 3 | `video` | 動画メッセージ |
| 4 | `file` | ファイルメッセージ |
| 8 | `audio` | 音声メッセージ（`attachments.name` が取得可能な場合は `name` を伴う） |
| 9 | `text` | KMarkdown メッセージ（プレーンテキスト内容を抽出） |
| 10 | `json` | カードメッセージ（元 JSON） |

セグメント構造例：
```json
{
  "type": "image",
  "data": {
    "file": "画像URL",
    "url": "画像URL"
  }
}
```

### Mention セグメント

メッセージに @ 情報が含まれる場合、メッセージセグメントの前に `mention` セグメントが挿入される：

```json
{
  "type": "mention",
  "data": {
    "user_id": "@されたユーザーID"
  }
}
```

### mention_all セグメント

メッセージが @全員の場合、`mention_all` セグメントが挿入される：

```json
{
  "type": "mention_all",
  "data": {}
}
```

## WebSocket 接続

### 接続フロー

1. Bot Token で `POST /gateway/index` を呼び出し WebSocket ゲートウェイアドレスを取得
2. WebSocket ゲートウェイに接続
3. HELLO（s=1）シグナルを受信し、接続状態を検証
4. ハートビートループ開始（PING、s=2、30 秒ごと）
5. メッセージイベント（s=0）を受信、sn 序号で順序性を保証
6. ハートビート応答 PONG（s=3）を受信

### シグナルタイプ

| シグナル | s 値 | 説明 |
|------|-----|------|
| HELLO | 1 | サーバー歓迎シグナル、接続成功後に受信 |
| PING | 2 | クライアントハートビート、30 秒ごとに送信、現在の sn を伴う |
| PONG | 3 | ハートビート応答 |
| RESUME | 4 | 接続回復シグナル、sn を伴いセッションを回復 |
| RECONNECT | 5 | サーバーが再接続を要求、ゲートウェイの再取得が必要 |
| RESUME_ACK | 6 | RESUME 成功応答 |

### 切断再接続

- 接続が異常切断後、アダプターは自動的に接続をリトライ
- 以前に `sn > 0` があれば、まず RESUME（s=4）で接続回復を試みる
- RESUME 失敗後、sn とメッセージキューをリセットし、完全に新規の接続（HELLO フロー）を行う
- RECONNECT（s=5）シグナル受信時は状態をクリアして再接続

### メッセージ序号メカニズム

Kook WebSocket は `sn`（増加序号）でメッセージの順序性を保証：

- メッセージイベント（s=0）を 1 件受信するごとに sn が増加
- 受信メッセージの sn が不連続の場合、一時保存モードに入る
- 一時保存区のメッセージは sn でソートされ、欠落メッセージ到着後に順序どおり処理
- 一時保存区が空になると自動的に一時保存モードを終了

## 使用例

### チャンネルメッセージの処理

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

### プライベートメッセージの処理

```python
@message.on_message()
async def handle_private_msg(event):
    if event.get("platform") != "kook":
        return
    if event.get("detail_type") != "private":
        return

    text = event.get_text()
    user_id = event.get("user_id")

    await kook.Send.To("user", user_id).Text(f"あなたの発言: {text}")
```

### 通知イベントの処理（リアクションなど）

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
        print(f"ユーザー {user_id} がメッセージ {msg_id} にリアクションを追加")

    elif sub_type == "deleted_reaction":
        emoji = event.get("emoji", {})
        user_id = event.get("user_id")
        msg_id = event.get("message_id")
        print(f"ユーザー {user_id} がメッセージ {msg_id} のリアクションを削除")
```

### メディアメッセージ送信

```python
# 画像送信（URL）
await kook.Send.To("group", channel_id).Image("https://example.com/image.png")

# 画像送信（バイナリ）
with open("image.png", "rb") as f:
    image_bytes = f.read()
await kook.Send.To("group", channel_id).Image(image_bytes)

# 動画送信
await kook.Send.To("group", channel_id).Video("https://example.com/video.mp4")

# ファイル送信
await kook.Send.To("group", channel_id).File("https://example.com/file.pdf", filename="document.pdf")

# 音声送信
await kook.Send.To("group", channel_id).Voice("https://example.com/voice.mp3")
```

### KMarkdown とカードメッセージ送信

```python
# KMarkdown
await kook.Send.To("group", channel_id).Markdown("**太字** *斜体* [リンク](https://example.com)")

# カードメッセージ
card = {
    "type": "card",
    "theme": "primary",
    "size": "lg",
    "modules": [
        {"type": "header", "text": {"type": "plain-text", "content": "タイトル"}},
        {"type": "section", "text": {"type": "kmarkdown", "content": "内容"}}
    ]
}
await kook.Send.To("group", channel_id).Card(card)
```

### メッセージ編集と撤回

```python
# メッセージ送信
result = await kook.Send.To("group", channel_id).Markdown("**元の内容**")
msg_id = result["data"]["msg_id"]

# メッセージ編集（KMarkdown と CardMessage のみ対応）
await kook.Send.To("group", channel_id).Edit(msg_id, "**更新後の内容**")

# メッセージ撤回
await kook.Send.To("group", channel_id).Recall(msg_id)
```

### DM の編集・削除通知の処理

```python
@notice.on_notice()
async def handle_private_notice(event):
    if event.get("platform") != "kook":
        return

    sub_type = event.get("sub_type")

    if sub_type == "updated_private_message":
        msg_id = event.get("message_id")
        content = event.get("content")
        print(f"DM 更新済み: {msg_id}, 新内容: {content}")

    elif sub_type == "deleted_private_message":
        msg_id = event.get("message_id")
        print(f"DM 削除済み: {msg_id}")
```
