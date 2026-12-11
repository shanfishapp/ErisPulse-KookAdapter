# ErisPulse-KookAdapter 适配器开发事项

你必须遵守以下规则：

## 协议与兼容
- 1. 事件/动作/消息段遵循 OneBot12 基线；ErisPulse 共享扩展与平台扩展分层标注，规范见 SDK `docs/zh-CN/standards/`（standardization-guide / event-conversion / api-action-spec）
- 2. 平台扩展字段随适配器版本发布定义（名称、类型、语义、必填条件、不支持行为），不得让消费者读源码猜测
- 3. 兼容优先：旧方法签名、旧账户参数（account_id/_account_id 双兼容）、失败响应透传不得破坏；detail_type/group_id 等既有字段语义变更须走配置开关+迁移说明
- 4. 框架为软依赖：不声明 ErisPulse 硬依赖，运行时版本检测；新代码尽量兼容旧 ErisPulse（用到新 API 时注明最低版本）

## 代码与测试
- 5. 公共方法完整 docstring（:param/:return/:raises）与类型标注；注释只写客观事实，不写设计缘由与历史叙事
- 6. 修 bug 先有红测试；测试离线运行，禁止真实网络请求与读取用户 config；异常路径与正常路径同等对待
- 7. 行为参数（超时/重试/冷却）集中定义，不散落硬编码

## 文档与发布
- 8. 用户可感知变更更新 CHANGELOG.md 当前条目（净差异，不记过程）；platform-features.md 与实现同步
- 9. 版本号三处一致：pyproject.toml、包内 __version__、CHANGELOG；发布走上游 shanfishapp 仓——上游 GitHub Release 触发其 python-publish.yml（PyPI trusted publishing），本 fork 只同步代码与标签，不发布
- 10. 提交信息一行 conventional+中文概述；不读改自动生成文档