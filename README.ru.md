[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src=".github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse KookAdapter" />

# ErisPulse KookAdapter

**Бот-адаптер Kook (KaiHeiLa) — на базе фреймворка ErisPulse.**

<p>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

Бот-адаптер Kook (KaiHeiLa) для открытого бот-фреймворка ErisPulse: поддерживает отправку/получение сообщений каналов и ЛС, KMarkdown, карточные сообщения, @упоминания и ответы.

Проект размещён на PyPI; установка командой:
```bash
pip install ErisPulse-KookAdapter
```
После этого выполните `ep list` — `ErisPulse-KookAdapter` должен появиться в списке установленных адаптеров.

Имя Python-пакета — `KookAdapter`; устаревшее имя пакета `Kook` сохраняется как совместимая прослойка на один переходный период (`from Kook import KookAdapter` по-прежнему работает и выдаёт DeprecationWarning при импорте; будет удалено в следующем мажорном релизе).

## Использование
```python
from ErisPulse import sdk
adapter = sdk.adapter.get("Kook")
```
После этого можно вызывать методы адаптера через переменную adapter.

Адаптер поддерживает цепные вызовы:
```python
# @пользователь
await kook.Send.To("group", "ID-канала").At("ID-пользователя").Text("Hello")

# @несколько пользователей
await kook.Send.To("group", "ID-канала").At("пользователь1").At("пользователь2").Text("Hello")

# @все
await kook.Send.To("group", "ID-канала").AtAll().Text("Объявление")

# Ответ на сообщение
await kook.Send.To("group", "ID-канала").Reply("ID-сообщения").Text("Содержимое ответа")

# Комбинация
await kook.Send.To("group", "ID-канала").At("ID-пользователя").Reply("ID-сообщения").Text("Hello")
```

Также поддерживаются вызовы `SendDSL` для разных типов сообщений:
```python
# Текстовое сообщение
await kook.Send.To("group", "ID-канала").Text("Hello World")

# Сообщение с изображением
await kook.Send.To("group", "ID-канала").Image("http://example.com/image.jpg")

# Сообщение с видео
await kook.Send.To("group", "ID-канала").Video("http://example.com/video.mp4")

# Сообщение с файлом
await kook.Send.To("group", "ID-канала").File("http://example.com/file.pdf")

# Голосовое сообщение
await kook.Send.To("group", "ID-канала").Voice("http://example.com/voice.mp3")

# Сообщение KMarkdown
await kook.Send.To("group", "ID-канала").Markdown("**жирный** *курсив*")

# Карточное сообщение
await kook.Send.To("group", "ID-канала").Card({
    "type": "card",
    "theme": "primary",
    "size": "lg",
    "modules": [
        {"type": "header", "text": {"type": "plain-text", "content": "Заголовок"}},
        {"type": "section", "text": {"type": "kmarkdown", "content": "Содержимое"}}
    ]
})
```

### Личные сообщения
```python
# Отправка ЛС конкретному пользователю
await kook.Send.To("user", "ID-пользователя").Text("Hello")
await kook.Send.To("user", "ID-пользователя").Markdown("**Содержимое ЛС**")
await kook.Send.To("user", "ID-пользователя").Card({...})
```

### Редактирование и отзыв сообщений
```python
# Отправка сообщения и получение его ID
result = await kook.Send.To("group", "ID-канала").Markdown("**исходное содержимое**")
msg_id = result["data"]["msg_id"]

# Редактирование сообщения (только KMarkdown и CardMessage)
await kook.Send.To("group", "ID-канала").Edit(msg_id, "**обновлённое содержимое**")

# Отзыв сообщения
await kook.Send.To("group", "ID-канала").Recall(msg_id)

# Загрузка локального файла и получение URL файла
result = await kook.Send.Upload("C:/path/to/image.jpg")
file_url = result["data"]["url"]
```


## Справочная документация
- [Документация Kook API](https://developer.kookapp.cn/doc)  
- [Документация ErisPulse](https://erisdev.com)  
- [Основной репозиторий ErisPulse](https://github.com/ErisPulse/ErisPulse)
