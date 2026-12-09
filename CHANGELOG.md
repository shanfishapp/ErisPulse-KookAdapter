# 更新日志

## 4.3.5 (2026-12-09)

- 频道消息事件（detail_type=group）新增 `guild_id` 字段，取自事件 `extra.guild_id`；事件未携带时不产生该字段。纯增量变更：`detail_type`、`group_id`、`channel_id` 等既有字段取值与语义不变，旧下游零影响。