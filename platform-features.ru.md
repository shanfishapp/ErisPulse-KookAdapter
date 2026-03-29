[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# Документация по возможностям платформы Kook

KookAdapter — адаптер на протоколе Kook (KaiHeiLa) Bot WebSocket, объединяющий все функциональные модули Kook и предоставляющий единый интерфейс обработки событий и операций с сообщениями.

---

## Информация о документе

- Версия модуля: 4.3.7
- Сопровождающий: ShanFish
- Последнее обновление: 2026-11-10

## Основные сведения

- Платформа: Kook (бывший KaiHeiLa) — сообщество-платформа с поддержкой текстовой, голосовой и видеосвязи, предоставляющая полный интерфейс разработки ботов
- Имя адаптера: KookAdapter
- Имя Python-пакета: `KookAdapter` (устаревшее имя пакета `Kook` сохранено как переходная прослойка, выдаёт DeprecationWarning при импорте; будет удалено в следующем мажорном релизе)
- Мультиаккаунт: поддерживается одновременная настройка нескольких ботов Kook
- Подключение: длительное WebSocket-соединение (через шлюз Kook)
- Аутентификация: аутентификация личности на основе Bot Token
- Цепные модификаторы: поддерживаются `.Reply()`, `.At()`, `.AtAll()` и др.
- Совместимость с OneBot12: поддерживается отправка сообщений в формате OneBot12

## Конфигурация

KookAdapter поддерживает мультиаккаунтную конфигурацию; каждый аккаунт соответствует независимому боту Kook.

```toml
# config.toml
# Аккаунт 1
[KookAdapter.accounts.default]
token = "YOUR_BOT_TOKEN"     # Kook Bot Token (обязательно, формат: Bot xxx/xxx)
bot_id = ""                   # ID пользователя бота (необязательно; при отсутствии разбирается из token)
compress = true               # Включить сжатие WebSocket (необязательно, по умолчанию true)
enabled = true                # Включить аккаунт (необязательно, по умолчанию true)

# Аккаунт 2
[KookAdapter.accounts.bot2]
token = "ANOTHER_BOT_TOKEN"
bot_id = ""
enabled = true
```

> Совместимость со старой конфигурацией: при обнаружении старой одноаккаунтной конфигурации `[KookAdapter]` (с token) она автоматически мигрирует в `accounts.default`.

**Описание параметров (для каждого аккаунта):**
- `token`: Token бота Kook (обязательно), получается в [центре разработчиков Kook](https://developer.kookapp.cn), формат `Bot xxx/xxx`
- `bot_id`: ID пользователя бота (необязательно); если не заполнен, адаптер пытается автоматически разобрать его из token. Для точности рекомендуется заполнять вручную
- `compress`: включать ли сжатие данных WebSocket (необязательно, по умолчанию `true`); при включении данные распаковываются zlib
- `enabled`: включать ли этот аккаунт (необязательно, по умолчанию true)

**Окружение API:**
- Базовый адрес Kook API: `https://www.kookapp.cn/api/v3`
- Шлюз WebSocket получается динамически через API: `POST /gateway/index`

## Выравнивание по стандарту (4.3.2)

### События и аккаунты

- **Инъекция `self.account_id` в события**: все события несут имя аккаунта, который их породил; при мультиаккаунте `event.reply()` автоматически отправляет через этот аккаунт

### Выравнивание сигнатур Api

| Действие | Сигнатура | Описание |
|------|------|------|
| get_channel_info | `(guild_id, channel_id)` | Новая сигнатура с guild_id первым; при передаче одного позиционного аргумента сохраняется совместимость со старой сигнатурой (считается channel_id) |
| get_channel_member_list | `(guild_id, channel_id)` | То же правило совместимости |
| get_channel_list | `(guild_id, page=1, page_size=50, *, joined_only=False)` | Принимает стандартный параметр joined_only; True пока не поддерживается и возвращает 10004 без запроса к платформе; устаревшие параметры постраничности остаются рабочими и возвращают соответствующую страницу |
| get_user_info | `(user_id)` | Всегда содержит user_remark; платформа не предоставляет заметку о пользователе, возвращается пустая строка, ником не подменяется |
| get_guild_info / get_guild_list | - | data использует поля `guild_id` / `guild_name` и т.д. (устаревшие поля `group_*` сохранены, чтобы не ломать существующих вызывающих) |

### Коды ошибок

Коды ошибок стандартизованы по SDK; исходные коды ошибок платформы Kook (401xx/4xxxx и т.д.) больше не используются напрямую как retcode:

| retcode | Описание |
|---------|------|
| 0 | Успех (`message` — пустая строка при успехе) |
| 33001 | Сетевая ошибка (сбой запроса, экземпляр API аккаунта не инициализирован и т.д.) |
| 34100 | Ошибка платформы (Kook вернул ненулевой code; исходный ответ сохраняется в `kook_raw`, исходный code отдельно в поле `kook_code`) |
| 10002 | Неподдерживаемое действие (`get_guild_member_info` / `get_guild_member_list` / `set_guild_name` / `leave_guild` / `leave_channel` возвращают явно; фрагментированные файловые действия и `get_file` с не-http(s) `file_id` возвращают 10002; неизвестные конечные точки API больше не выбрасывают исключение и единообразно возвращают 10002) |
| 10003 | Ошибка параметров файлового действия (`upload_file`/`get_file` без полезной нагрузки для type или без file_id) |
| 10004 | Неподдерживаемый параметр (get_channel_list не поддерживает joined_only=True; удалённые ресурсы get_file не поддерживают type=path) |

## Обновление парадигмы v5 (4.1.0)

Этот адаптер завершил выравнивание по парадигме v5 (инкрементальное обновление, API-совместимо):

- **Наследование BaseConverter**: общие поля конвертера строятся фреймворком `build_base_event`
- **Api DSL**: сопоставление стандартных действий Api (см. ниже)
- **Стандартный сегмент keyboard**: `{"type": "keyboard", "data": {"rows": [[{"label", "type": "callback|link", "data"}]]}}` — текст + клавиатура автоматически комбинируются в карточное сообщение Kook (section + action-group); модификатор .Keyboard(rows) принимает универсальную структуру
- **Принадлежность задач spawn_background**: задачи подключения переведены на runtime.spawn_background
- **Мягкая зависимость от фреймворка**: проверка ErisPulse>=2.7.1 во время выполнения с подсказкой; версия логируется при запуске

### Стандартные действия Api

```python
from ErisPulse import sdk
kook = sdk.adapter.get("kook")

result = await kook.Api.get_self_info()              # GET /users/@me
result = await kook.Api.get_user_info(user_id)       # POST /user/view
result = await kook.Api.get_guild_info(guild_id)     # POST /guild/view (data использует guild_id / guild_name)
result = await kook.Api.get_guild_list()             # POST /guild/list
result = await kook.Api.get_channel_info(guild_id, channel_id)  # POST /channel/view (новая сигнатура, guild_id первый)
result = await kook.Api.get_channel_list(guild_id)   # POST /channel/list
await kook.Api.delete_message(msg_id)                # POST /message/delete
result = await kook.Api.Using("main").get_self_info()
```

### Кнопки (keyboard)

```python
rows = [[{"label": "Вариант A", "type": "callback", "data": "vote:A"},
         {"label": "Сайт",  "type": "link",     "data": "https://example.com"}]]
await kook.Send.To("channel", channel_id).Keyboard(rows).Text("Выберите")
# Текст и кнопки автоматически комбинируются в карточное сообщение Kook (section + action-group)

# Колбэк нажатия кнопки (стандартные поля)
from ErisPulse.Core.Event import notice

@notice.on_notice()
async def handle_button(event):
    if event.get("platform") == "kook" and event.get("button_data"):
        data = event["button_data"]
```

---
## Поддерживаемые типы отправки

Все методы отправки реализованы цепным синтаксисом, например:
```python
from ErisPulse.Core import adapter
kook = adapter.get("kook")

await kook.Send.To("group", channel_id).Text("Hello World!")
```

Поддерживаемые типы отправки:
- `.Text(text: str)`: отправка простого текстового сообщения.
- `.Image(file: bytes | str)`: отправка изображения; поддерживаются путь к файлу, URL, бинарные данные.
- `.Video(file: bytes | str)`: отправка видео; поддерживаются путь к файлу, URL, бинарные данные.
- `.File(file: bytes | str, filename: str = None)`: отправка файла; поддерживаются путь к файлу, URL, бинарные данные.
- `.Voice(file: bytes | str)`: отправка голосового сообщения; поддерживаются путь к файлу, URL, бинарные данные.
- `.Markdown(text: str)`: отправка сообщения в формате KMarkdown.
- `.Card(card_data: dict)`: отправка карточного сообщения (CardMessage).
- `.MergeForward(nodes, title="合并聊天记录")`: отправка объединённой пересылки (рендерится как карточка: заголовок header + по одному section на сообщение, экранирование KMD, ≤40 узлов).
- `.Raw_ob12(message: List[Dict], **kwargs)`: отправка сообщения в формате OneBot12.

### Цепные модификаторы (комбинируемые)

Цепные модификаторы возвращают `self`, поддерживают цепные вызовы и должны вызываться перед финальным методом отправки:

- `.Reply(message_id: str)`: ответ (цитирование) на конкретное сообщение.
- `.At(user_id: str)`: @ конкретного пользователя; можно вызывать несколько раз для @ нескольких пользователей.
- `.AtAll()`: @ всех.

### Примеры цепных вызовов

```python
# Базовая отправка
await kook.Send.To("group", channel_id).Text("Hello")

# Ответ на сообщение
await kook.Send.To("group", channel_id).Reply(msg_id).Text("Ответное сообщение")

# @пользователь
await kook.Send.To("group", channel_id).At("user_id").Text("Привет")

# @несколько пользователей
await kook.Send.To("group", channel_id).At("user1").At("user2").Text("Мульти-@")

# @все
await kook.Send.To("group", channel_id).AtAll().Text("Объявление")

# Комбинация
await kook.Send.To("group", channel_id).Reply(msg_id).At("user_id").Text("Составное сообщение")
```

### Поддержка сообщений OneBot12

Адаптер поддерживает отправку сообщений формата OneBot12 для межплатформенной совместимости сообщений:

```python
# Отправка сообщения формата OneBot12
ob12_msg = [{"type": "text", "data": {"text": "Hello"}}]
await kook.Send.To("group", channel_id).Raw_ob12(ob12_msg)

# С цепными модификаторами
ob12_msg = [{"type": "text", "data": {"text": "Ответное сообщение"}}]
await kook.Send.To("group", channel_id).Reply(msg_id).Raw_ob12(ob12_msg)

# Сегменты mention и reply внутри Raw_ob12
ob12_msg = [
    {"type": "text", "data": {"text": "Hello "}},
    {"type": "mention", "data": {"user_id": "user_id"}},
    {"type": "reply", "data": {"message_id": "msg_id"}}
]
await kook.Send.To("group", channel_id).Raw_ob12(ob12_msg)
```

### Дополнительные методы операций

Помимо отправки сообщений адаптер Kook поддерживает:

```python
# Редактирование сообщения (только KMarkdown type=9 и CardMessage type=10)
await kook.Send.To("group", channel_id).Edit(msg_id, "**обновлённое содержимое**")

# Отзыв сообщения
await kook.Send.To("group", channel_id).Recall(msg_id)

# Загрузка файла (получение URL файла)
result = await kook.Send.Upload("C:/path/to/file.jpg")
file_url = result["data"]["url"]
```

### Стандартные файловые действия (модель файловых ресурсов OneBot12)

- `upload_file`: регистрация ресурса через `/asset/create` (однократная загрузка multipart). `type=url/path/data` соответствуют загрузке по URL, локальному пути и загрузке байтов; при успехе и `data.file_id`, и `data.url` — URL ресурса, напрямую пригодный как `file_url` отправки. Параметры `headers`/`sha256` не используются. Ошибки платформы прозрачно передают исходный ответ (`kook_raw`).
- `get_file`: продукт регистрации ресурса Kook — http(s) URL. Когда `file_id` — http(s), `type=url` возвращает этот адрес как есть (с `name`), `type=data` скачивает байты, `type=path` возвращает 10004; не-http(s) `file_id` возвращает 10002.
- Фрагментированные действия (`upload_file_fragmented*` / `get_file_fragmented*`): у asset/create нет фрагментированного интерфейса, возвращается 10002 (файловый бэкенд фреймворка по умолчанию может служить резервом).

## Возвращаемое значение методов отправки

Все методы отправки возвращают объект Task; его можно сразу await для получения результата отправки. Результаты следуют спецификации стандартизированных возвращаемых значений адаптеров ErisPulse:

```python
{
    "status": "ok",           // Статус выполнения: "ok" или "failed"
    "retcode": 0,             // Код возврата (0 успех; ошибки платформы единообразно 34100)
    "data": {...},            // Данные ответа
    "message_id": "xxx",      // ID сообщения
    "message": "",            // Сообщение об ошибке (пустая строка при успехе)
    "kook_raw": {...},        // Исходные данные ответа
    "kook_code": 0            // Исходный code Kook (сохраняется при ошибке)
}
```

### Описание кодов ошибок

| retcode | Описание |
|---------|------|
| 0 | Успех |
| 33001 | Сетевая ошибка (сбой запроса, экземпляр API аккаунта не инициализирован и т.д.) |
| 34100 | Ошибка платформы (Kook вернул ненулевой code; исходный ответ в `kook_raw`, исходный code отдельно в `kook_code`) |
| 10002 | Неподдерживаемое действие (см. спецификацию кодов ошибок в «Выравнивание по стандарту (4.3.2)»; фрагментированные файловые действия и `get_file` с не-http(s) `file_id`) |
| 10003 | Ошибка параметров файлового действия (нет полезной нагрузки для type или file_id) |
| 10004 | Неподдерживаемый способ получения (удалённые ресурсы `get_file` не поддерживают type=path) |

## Специфичные типы событий платформы

Перед использованием возможностей этой платформы проверяйте `platform=="kook"`.

### Ключевые отличия

1. **Система каналов**: Kook использует двухуровневую структуру сервер (Guild) и канал (Channel); канал — базовая цель отправки сообщений
2. **Типы сообщений**: Kook поддерживает текст(1), изображение(2), видео(3), файл(4), голос(8), KMarkdown(9), карточное сообщение(10) и другие
3. **Система ЛС**: Kook различает сообщения каналов и ЛС, используя разные конечные точки API
4. **Порядковые номера сообщений**: Kook WebSocket использует порядковые номера `sn` для гарантии упорядоченности сообщений, с буферизацией и переупорядочиванием
5. **Редактирование и отзыв сообщений**: поддерживается редактирование отправленных сообщений (только KMarkdown и CardMessage) и отзыв сообщений

### Поля расширения

- Все специфичные поля помечены префиксом `kook_`
- Исходные данные сохраняются в поле `kook_raw`
- `kook_raw_type` идентифицирует номер исходного типа сообщения Kook (например, `1` — текст, `255` — событие уведомления)
- `self.account_id` события — имя аккаунта, породившего событие (при мультиаккаунте `event.reply()` автоматически использует этот аккаунт)

### Примеры специальных полей

```python
# Текстовое сообщение канала
{
  "type": "message",
  "detail_type": "group",
  "user_id": "ID-пользователя",
  "group_id": "ID-канала",
  "channel_id": "ID-канала",
  "message_id": "ID-сообщения",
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

# Сообщение с изображением
{
  "type": "message",
  "detail_type": "group",
  "user_id": "ID-пользователя",
  "group_id": "ID-канала",
  "channel_id": "ID-канала",
  "message_id": "ID-сообщения",
  "kook_raw": {...},
  "kook_raw_type": "2",
  "message": [
    {"type": "image", "data": {"file": "URL-изображения", "url": "URL-изображения"}}
  ],
  "alt_message": "Содержимое изображения"
}

# Сообщение KMarkdown
{
  "type": "message",
  "detail_type": "group",
  "user_id": "ID-пользователя",
  "group_id": "ID-канала",
  "message_id": "ID-сообщения",
  "kook_raw": {...},
  "kook_raw_type": "9",
  "message": [
    {"type": "text", "data": {"text": "Разобранный простой текст"}}
  ]
}

# Карточное сообщение
{
  "type": "message",
  "detail_type": "group",
  "user_id": "ID-пользователя",
  "group_id": "ID-канала",
  "message_id": "ID-сообщения",
  "kook_raw": {...},
  "kook_raw_type": "10",
  "message": [
    {"type": "json", "data": {"data": "JSON-содержимое карточки"}}
  ]
}

# Личное сообщение
{
  "type": "message",
  "detail_type": "private",
  "user_id": "ID-пользователя",
  "message_id": "ID-сообщения",
  "kook_raw": {...},
  "kook_raw_type": "1",
  "message": [
    {"type": "text", "data": {"text": "Содержимое ЛС"}}
  ]
}
```

### Типы сегментов сообщений

Типы сообщений Kook автоматически преобразуются в соответствующие сегменты по полю `type`:

| Kook type | Преобразованный тип | Описание |
|---|---|---|
| 1 | `text` | Текстовое сообщение |
| 2 | `image` | Сообщение с изображением |
| 3 | `video` | Сообщение с видео |
| 4 | `file` | Сообщение с файлом |
| 8 | `audio` | Голосовое сообщение (`attachments.name` несёт `name`, когда доступно) |
| 9 | `text` | Сообщение KMarkdown (извлекается простой текст) |
| 10 | `json` | Карточное сообщение (исходный JSON) |

Пример структуры сегмента:
```json
{
  "type": "image",
  "data": {
    "file": "URL-изображения",
    "url": "URL-изображения"
  }
}
```

### Сегмент Mention

Когда сообщение содержит @-информацию, перед сегментами сообщения вставляется сегмент `mention`:

```json
{
  "type": "mention",
  "data": {
    "user_id": "ID-упомянутого-пользователя"
  }
}
```

### Сегмент mention_all

Когда сообщение — @всех, вставляется сегмент `mention_all`:

```json
{
  "type": "mention_all",
  "data": {}
}
```

## WebSocket-соединение

### Процесс подключения

1. Вызов `POST /gateway/index` с Bot Token для получения адреса шлюза WebSocket
2. Подключение к шлюзу WebSocket
3. Получение сигнала HELLO (s=1), проверка состояния соединения
4. Запуск цикла сердцебиения (PING, s=2, каждые 30 секунд)
5. Получение событий сообщений (s=0), упорядоченность гарантируется порядковыми номерами sn
6. Получение ответа сердцебиения PONG (s=3)

### Типы сигналов

| Сигнал | Значение s | Описание |
|------|-----|------|
| HELLO | 1 | Приветственный сигнал сервера, получается после успешного подключения |
| PING | 2 | Сердцебиение клиента, отправляется каждые 30 секунд, несёт текущий sn |
| PONG | 3 | Ответ сердцебиения |
| RESUME | 4 | Сигнал восстановления соединения, несёт sn для восстановления сеанса |
| RECONNECT | 5 | Сервер требует переподключения; шлюз нужно получить заново |
| RESUME_ACK | 6 | Ответ об успехе RESUME |

### Обрыв и переподключение

- После аварийного обрыва адаптер автоматически повторяет подключение
- Если ранее был `sn > 0`, сначала пробуется RESUME (s=4) для восстановления соединения
- После неудачи RESUME sn и очередь сообщений сбрасываются и выполняется полностью новое подключение (процесс HELLO)
- При получении RECONNECT (s=5) состояние очищается и соединение устанавливается заново

### Механизм порядковых номеров сообщений

Kook WebSocket использует `sn` (возрастающий порядковый номер) для гарантии упорядоченности сообщений:

- sn увеличивается с каждым полученным событием сообщения (s=0)
- Если sn полученных сообщений не непрерывны, включается режим буферизации
- Сообщения в буфере сортируются по sn и обрабатываются по порядку после прибытия недостающих сообщений
- Режим буферизации автоматически завершается, когда буфер опустошён

## Примеры использования

### Обработка сообщений канала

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

### Обработка личных сообщений

```python
@message.on_message()
async def handle_private_msg(event):
    if event.get("platform") != "kook":
        return
    if event.get("detail_type") != "private":
        return

    text = event.get_text()
    user_id = event.get("user_id")

    await kook.Send.To("user", user_id).Text(f"Вы сказали: {text}")
```

### Обработка событий уведомлений (реакции и т.д.)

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
        print(f"Пользователь {user_id} добавил реакцию к сообщению {msg_id}")

    elif sub_type == "deleted_reaction":
        emoji = event.get("emoji", {})
        user_id = event.get("user_id")
        msg_id = event.get("message_id")
        print(f"Пользователь {user_id} удалил реакцию с сообщения {msg_id}")
```

### Отправка медиа-сообщений

```python
# Отправка изображения (URL)
await kook.Send.To("group", channel_id).Image("https://example.com/image.png")

# Отправка изображения (бинарные данные)
with open("image.png", "rb") as f:
    image_bytes = f.read()
await kook.Send.To("group", channel_id).Image(image_bytes)

# Отправка видео
await kook.Send.To("group", channel_id).Video("https://example.com/video.mp4")

# Отправка файла
await kook.Send.To("group", channel_id).File("https://example.com/file.pdf", filename="document.pdf")

# Отправка голоса
await kook.Send.To("group", channel_id).Voice("https://example.com/voice.mp3")
```

### Отправка KMarkdown и карточных сообщений

```python
# KMarkdown
await kook.Send.To("group", channel_id).Markdown("**жирный** *курсив* [ссылка](https://example.com)")

# Карточное сообщение
card = {
    "type": "card",
    "theme": "primary",
    "size": "lg",
    "modules": [
        {"type": "header", "text": {"type": "plain-text", "content": "Заголовок"}},
        {"type": "section", "text": {"type": "kmarkdown", "content": "Содержимое"}}
    ]
}
await kook.Send.To("group", channel_id).Card(card)
```

### Редактирование и отзыв сообщений

```python
# Отправка сообщения
result = await kook.Send.To("group", channel_id).Markdown("**исходное содержимое**")
msg_id = result["data"]["msg_id"]

# Редактирование сообщения (только KMarkdown и CardMessage)
await kook.Send.To("group", channel_id).Edit(msg_id, "**обновлённое содержимое**")

# Отзыв сообщения
await kook.Send.To("group", channel_id).Recall(msg_id)
```

### Обработка уведомлений о редактировании и удалении ЛС

```python
@notice.on_notice()
async def handle_private_notice(event):
    if event.get("platform") != "kook":
        return

    sub_type = event.get("sub_type")

    if sub_type == "updated_private_message":
        msg_id = event.get("message_id")
        content = event.get("content")
        print(f"ЛС обновлено: {msg_id}, новое содержимое: {content}")

    elif sub_type == "deleted_private_message":
        msg_id = event.get("message_id")
        print(f"ЛС удалено: {msg_id}")
```
