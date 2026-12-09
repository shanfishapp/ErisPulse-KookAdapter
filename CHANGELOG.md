# 更新日志

## [4.3.6] - 2026/12/09

- 新增全局配置开关 `strict_detail_type`（默认 `false`）。开启后 GROUP 频道消息事件 `detail_type` 由 `group` 改为 `channel`；`group_id`、`channel_id`、`guild_id` 等字段取值不变，私聊不受影响。开关在适配器启动构造转换器时读取一次，修改后需重启生效。默认关闭保持旧行为，旧下游零影响。

## 4.3.5 (2026-12-09)

- 频道消息事件（detail_type=group）新增 `guild_id` 字段，取自事件 `extra.guild_id`；事件未携带时不产生该字段。纯增量变更：`detail_type`、`group_id`、`channel_id` 等既有字段取值与语义不变，旧下游零影响。