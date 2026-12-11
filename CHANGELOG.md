# 更新日志

## [4.3.12] - 2026-12-11

- 声明 `min_sdk_version = "2.7.1"`：ErisPulse 低于该版本时加载期报错并跳过本适配器。

## [4.3.11] - 2026/12/11

- 清除静默吞异常：WS 帧解压失败按未压缩软降级、重连/关闭清理与 meta 事件失败、版本检测异常均分级记录日志（带账户上下文，不打印帧内容），不再静默忽略。

## [4.3.10] - 2026/12/11

- 协议健壮性：全部 Kook REST 调用遇 HTTP 429 按 `Retry-After` 退避重试（最多 3 次、单次等待封顶 60s、缺失时兜底 1s）；text/markdown 超过 5000 字符按阈值顺序分片发送（修饰仅作用首片，卡片与媒体不分片），行为参数集中于类常量。

## [4.3.9] - 2026/12/11

- 标准文件动作落地：`upload_file` 经 `/asset/create` 登记资源（type=url/path/data），`data.file_id` 即返回的资源 URL，可直接用作发送 `file_url`；`get_file` 对 http(s) `file_id` 原样返回 URL（type=url）或下载字节（type=data），非 http(s) `file_id` 返回 10002；分片文件动作返回 10002。
- 语音消息（Kook type=8）转换段由 `record` 改为 OB12 标准 `audio`，`attachments.name` 可得时段内携带 `name`。

## [4.3.8] - 2026/12/11

- 连接层健壮性：重连改为指数退避（1s 起、60s 封顶、叠加抖动，连续 8 次失败/短会话后冷却 300s 再试探，不永久停止）、重连前显式关闭旧连接、RESUME 同受退避约束；心跳等待 PONG 超时与 90s 接收空闲超时判定半开连接并触发重连。行为参数集中于 `KookAdapter` 类常量。

## [4.3.7] - 2026/12/09

- 包目录由 `Kook` 更名为 `KookAdapter`，与项目名去 `ErisPulse-` 前缀一致。entry-point 平台注册名 `kook` 不变，模块路径改为 `KookAdapter:KookAdapter`；配置节、适配器名称与事件/动作行为均不变。
- 旧包名 `Kook` 保留为兼容垫片，作为独立顶层包继续随 wheel 打包：`from Kook import KookAdapter`、`from Kook.Core import ...` 等旧导入路径仍可用，且与新包指向同一对象；导入旧包时发出 `DeprecationWarning`，下个大版本移除。
- 迁移指引：`from Kook import KookAdapter` → `from KookAdapter import KookAdapter`；`Kook.Core` / `Kook.Converter` / `Kook.CallApi` → `KookAdapter.Core` / `KookAdapter.Converter` / `KookAdapter.CallApi`。

## [4.3.6] - 2026/12/09

- 新增全局配置开关 `strict_detail_type`（默认 `false`）。开启后 GROUP 频道消息事件 `detail_type` 由 `group` 改为 `channel`；`group_id`、`channel_id`、`guild_id` 等字段取值不变，私聊不受影响。开关在适配器启动构造转换器时读取一次，修改后需重启生效。默认关闭保持旧行为，旧下游零影响。

## 4.3.5 (2026-12-09)

- 频道消息事件（detail_type=group）新增 `guild_id` 字段，取自事件 `extra.guild_id`；事件未携带时不产生该字段。纯增量变更：`detail_type`、`group_id`、`channel_id` 等既有字段取值与语义不变，旧下游零影响。