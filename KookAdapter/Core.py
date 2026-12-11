"""Kook 多账户连接、消息发送与 OneBot12 动作映射。"""

import asyncio
import json
import random
import zlib
from dataclasses import dataclass, field
from typing import Any, Dict
from urllib.parse import unquote, urlparse

from ErisPulse.Core import client
from ErisPulse.Core.Bases.adapter import BaseAdapter
from ErisPulse.Core.Bases import BaseConfig, BotAccountConfig
from ErisPulse.Core.Bases.websocket import WSMessage

from .CallApi import CallApi
from .Converter import KookAdapterConverter


def _forward_node_text(node: Dict) -> str:
    """提取合并转发节点 content 中全部 text 段文本（段间直接连接）"""
    data = node.get("data") or {}
    return "".join(
        str(seg.get("data", {}).get("text") or "")
        for seg in (data.get("content") or [])
        if isinstance(seg, dict) and seg.get("type") == "text"
    )


def _forward_nodes_plain(nodes, separator: str = "\n") -> str:
    """合并转发节点降级纯文本：每条「昵称: 正文」"""
    lines = []
    for node in nodes if isinstance(nodes, list) else [nodes]:
        if not isinstance(node, dict):
            continue
        data = node.get("data") or {}
        nickname = str(data.get("nickname") or "").strip()
        text = _forward_node_text(node).strip()
        if nickname and text:
            lines.append(f"{nickname}: {text}")
        elif text:
            lines.append(text)
    return separator.join(lines)


def _kmd_escape(text: str) -> str:
    """转义 KMarkdown 特殊字符，避免用户内容破坏卡片排版"""
    for ch in ("\\", "*", "_", "~", "`", ">", "[", "]"):
        text = text.replace(ch, "\\" + ch)
    return text


def _split_text(text: str, limit: int) -> list:
    """按 limit 字符顺序切分文本为多片；不超过 limit 时返回原单片

    :param text: [str] 待切分文本。
    :param limit: [int] 单片最大字符数（<=0 时不切分）。
    :return: [list] 文本片列表（顺序拼接还原原文）。
    """
    if limit <= 0 or len(text) <= limit:
        return [text]
    return [text[i:i + limit] for i in range(0, len(text), limit)]


def _build_forward_kook_card(nodes, title: str = "合并聊天记录", max_nodes: int = 40):
    """渲染合并转发为 Kook 卡片（header 标题 + 每条消息一个 section）"""
    modules = [
        {"type": "header", "text": {"type": "plain-text", "content": title}}
    ]
    count = 0
    for node in nodes if isinstance(nodes, list) else [nodes]:
        if not isinstance(node, dict):
            continue
        data = node.get("data") or {}
        nickname = str(data.get("nickname") or "").strip()
        text = _forward_node_text(node).strip()
        if not text:
            continue
        if count >= max_nodes:
            modules.append({
                "type": "section",
                "text": {"type": "kmarkdown", "content": "**…（超出部分已截断）**"},
            })
            break
        header = f"**{_kmd_escape(nickname)}**\n" if nickname else ""
        modules.append({
            "type": "section",
            "text": {"type": "kmarkdown", "content": header + _kmd_escape(text)},
        })
        count += 1
    if count == 0:
        return None
    return [{"type": "card", "modules": modules}]

try:
    from ErisPulse.runtime.tasks import spawn_background
except ImportError:  # pragma: no cover
    spawn_background = None

__version__ = "4.3.12"

# 软依赖的框架最低版本（运行时检测，仅提示不强制）
MIN_FRAMEWORK_VERSION = (2, 7, 1)

# OneBot12 分片文件动作名：Kook asset/create 为单次 multipart 上传，无分片接口（返回 retcode=10002）
UNSUPPORTED_FILE_ACTIONS = frozenset(
    {
        "upload_file_fragmented",
        "upload_file_fragmented_prepare",
        "upload_file_fragmented_transfer",
        "upload_file_fragmented_finish",
        "get_file_fragmented",
        "get_file_fragmented_prepare",
        "get_file_fragmented_transfer",
    }
)


@dataclass
class KookGlobalConfig(BaseConfig):
    """Kook 适配器全局配置"""

    strict_detail_type: bool = field(
        default=False,
        metadata={
            "description": "开启后频道类事件 detail_type 使用 channel（需重启生效），默认关闭保持 group 兼容",
            "required": False,
            "ui": {"widget": "switch", "group": "basic", "order": 1},
        },
    )


@dataclass
class KookAccountConfig(BotAccountConfig):
    token: str = field(
        default="",
        metadata={
            "description": "Kook Bot Token",
            "required": True,
            "secret": True,
            "ui": {"widget": "password", "group": "basic", "order": 1},
        },
    )
    bot_id: str = field(
        default="",
        metadata={
            "description": "机器人ID（可选，不填则从token推断）",
            "required": False,
            "ui": {"widget": "text", "group": "basic", "order": 2},
        },
    )
    compress: bool = field(
        default=True,
        metadata={
            "description": "是否启用WebSocket数据压缩",
            "required": False,
        },
    )


class KookAdapter(BaseAdapter):
    """Kook 适配器（多账户）"""

    min_sdk_version = "2.7.1"

    AccountConfigClass = KookAccountConfig
    ConfigClass = KookGlobalConfig

    # ------------------------------------------------------------------
    # 连接行为参数（集中定义；数值变更影响此处列出的调用点）
    # ------------------------------------------------------------------
    # 指数退避基数（秒）：_connect_account 在连续失败/短会话后的首次等待
    RECONNECT_BASE_DELAY = 1.0
    # 指数退避上限（秒）：_reconnect_delay 的基数封顶值
    RECONNECT_MAX_DELAY = 60.0
    # 退避抖动比例：_reconnect_delay 在基数上叠加 [0, 基数*比例) 的随机量
    RECONNECT_JITTER_RATIO = 0.3
    # 连续失败阈值：_connect_account 达到该次数后转入冷却等待
    RECONNECT_COOLDOWN_AFTER = 8
    # 冷却时长（秒）：_reconnect_delay 达阈值时返回；冷却结束后计数归零重新试探
    RECONNECT_COOLDOWN_DELAY = 300.0
    # 会话稳定阈值（秒）：_connect_account 会话持续超过该值后重置退避计数
    STABLE_SESSION_SECONDS = 60.0
    # 心跳发送间隔（秒）：_send_heartbeat
    HEARTBEAT_INTERVAL = 30.0
    # 心跳 PONG[3] 等待超时（秒）：_send_heartbeat；超时判定半开连接并触发重连
    HEARTBEAT_PONG_TIMEOUT = 10.0
    # 接收空闲超时（秒）：_receive_messages；期间无任何数据判定半开连接并触发重连
    RECV_IDLE_TIMEOUT = 90.0
    # HELLO[1] 等待超时（秒）：_wait_server_hello
    HELLO_WAIT_TIMEOUT = 6.0
    # RESUME[6] 应答等待超时（秒）：_try_resume
    RESUME_WAIT_TIMEOUT = 6.0
    # 文本单条最大字符数：Send.Raw_ob12 对 text/markdown 超长按此分片发送
    TEXT_CHUNK_THRESHOLD = 5000

    def __init__(self, sdk_ref=None):
        super().__init__(sdk_ref)

        # 每个账户的运行时状态：sn/buffer/websocket/bot_id/api/converter/tasks
        self._account_runtime: Dict[str, dict] = {}
        # 每个账户的连接任务
        self._connect_tasks: Dict[str, asyncio.Task] = {}
        self._running = False

        self._check_framework_version()
        self._get_logger().info(f"KookAdapter v{__version__} 已加载")

    @staticmethod
    def _parse_version(version_str: str) -> tuple:
        """解析版本号为可比较的三元组（忽略 dev/预发布后缀，如 2.8.0-dev.3 → (2, 8, 0)）"""
        parts = []
        for piece in str(version_str).split("."):
            digits = "".join(ch for ch in piece if ch.isdigit())
            parts.append(int(digits) if digits else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts[:3])

    def _check_framework_version(self):
        """软依赖检测：框架版本过低时打警告（不阻断加载）"""
        try:
            from importlib.metadata import version as _pkg_version

            raw = _pkg_version("ErisPulse")
        except Exception as e:
            # 框架版本不可读（源码运行/未安装元数据）时跳过检测
            self._get_logger().debug(f"框架版本检测跳过(无法读取版本): {e}")
            return
        try:
            if self._parse_version(raw) < MIN_FRAMEWORK_VERSION:
                self._get_logger().warning(
                    f"当前 ErisPulse 版本 {raw} 过低：KookAdapter v{__version__} 需要 >= "
                    f"{'.'.join(map(str, MIN_FRAMEWORK_VERSION))}"
                    "（BaseConverter / Api DSL / spawn_background 等特性），"
                    "部分功能可能不可用，建议升级框架"
                )
        except Exception as e:
            # 版本号解析失败不阻断加载
            self._get_logger().debug(f"框架版本解析失败(跳过比较): {raw!r}: {e}")

    def _get_config_key(self) -> str:
        return "KookAdapter"

    def _migrate_legacy_config(self):
        """将旧版扁平配置（[KookAdapter] token=...）迁移到 accounts 结构"""
        try:
            from ErisPulse.Core import config as config_mgr

            key = self._get_config_key()
            data = config_mgr.getConfig(key)
            if not isinstance(data, dict):
                return
            accounts = data.get("accounts")
            if isinstance(accounts, dict) and accounts:
                return
            token = data.get("token")
            if not token:
                return
            data["accounts"] = {
                "default": {
                    "token": token,
                    "bot_id": data.get("bot_id", ""),
                    "compress": data.get("compress", True),
                    "enabled": True,
                }
            }
            config_mgr.setConfig(key, data)
            self.logger.info("已将旧版扁平配置迁移到 accounts.default")
        except Exception as e:
            self.logger.debug(f"旧配置迁移检查跳过: {e}")

    def _get_runtime(self, account_name: str) -> dict:
        """获取/创建某个账户的运行时状态"""
        if account_name not in self._account_runtime:
            self._account_runtime[account_name] = {
                "sn": 0,
                "buffer": [],
                "need_buffer": False,
                "websocket": None,
                "bot_id": "",
                "api": None,
                "converter": None,
                "heartbeat_task": None,
                "receive_task": None,
                # 收到 PONG[3] 时置位，心跳等待方据此判定连接存活
                "pong_event": asyncio.Event(),
            }
        return self._account_runtime[account_name]

    def _infer_bot_id(self, account) -> str:
        """从配置/token推断 bot_id"""
        bot_id = account.bot_id or ""
        if not bot_id:
            token = account.token or ""
            parts = token.replace("Bot ", "").split("/")
            bot_id = parts[-1] if parts else ""
        return bot_id

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------
    async def start(self):
        """启动适配器，为每个启用的账户创建独立连接

        :return: [None] 无返回值；缺少 token 的账户跳过。
        """
        self._running = True

        for account_name, account in self.enabled_accounts.items():
            if not account.token:
                self.logger.warning(f"账户 {account_name} 缺少token配置，已跳过")
                continue
            rt = self._get_runtime(account_name)

            bot_id = self._infer_bot_id(account)
            rt["bot_id"] = bot_id

            # converter 仅在启动时构造一次，strict_detail_type 修改后需重启生效
            converter = KookAdapterConverter(strict_detail_type=self.cfg.strict_detail_type)
            converter.set_bot_id(bot_id)
            rt["converter"] = converter

            rt["api"] = CallApi(self, account.token)

            await self.emit_meta("connect", bot_id)

            coro = self._connect_account(account_name)
            # 生命周期任务使用 spawn_background（owner 归属，shutdown 自动回收）
            self._connect_tasks[account_name] = (
                spawn_background(coro) if spawn_background is not None else asyncio.create_task(coro)
            )
            self.logger.info(
                f"账户 {account_name} (bot_id: {bot_id}) 已启动"
            )

        self.logger.info(
            f"Kook适配器启动完成，共 {len(self.enabled_accounts)} 个账户"
        )

    async def _connect_account(self, account_name: str):
        """单个账户的连接循环（含 RESUME / HELLO / 指数退避重连）

        :param account_name: [str] 账户名。
        :return: [None] 无返回值；``self._running`` 为 False 时退出循环。
        """
        account = self.accounts.get(account_name)
        if not account:
            return

        rt = self._get_runtime(account_name)
        compress = account.compress
        loop = asyncio.get_running_loop()
        failures = 0

        while self._running:
            # 重连前显式关闭旧 websocket，避免半开连接残留
            await self._close_current_websocket(account_name)
            if failures > 0:
                delay = self._reconnect_delay(failures)
                self.logger.warning(
                    f"[{account_name}] 连续 {failures} 次失败/短会话，{delay:.1f} 秒后重连"
                )
                await asyncio.sleep(delay)
                if failures >= self.RECONNECT_COOLDOWN_AFTER:
                    # 冷却结束：计数归零，从最短退避重新试探（不永久停止重连）
                    failures = 0

            session_start = loop.time()
            try:
                resumed = False
                # 尝试 RESUME（如果 sn > 0）；RESUME 与新建连接共用同一退避约束
                if rt["sn"] > 0:
                    self.logger.info(f"[{account_name}] 尝试使用 RESUME 恢复连接...")
                    resumed = await self._try_resume(account_name)
                    if not resumed:
                        self.logger.info(f"[{account_name}] RESUME 失败，重新获取 gateway...")
                        rt["sn"] = 0
                        rt["buffer"].clear()
                        rt["need_buffer"] = False

                if resumed:
                    self.logger.info(f"[{account_name}] RESUME 成功，恢复消息处理")
                else:
                    # 全新连接（HELLO 流程）
                    url = await rt["api"].get_ws_gateway(compress)
                    ws = await client.ws_connect(url)
                    result = await self._wait_server_hello(ws, account_name)
                    if not result:
                        self.logger.error(f"[{account_name}] HELLO 握手失败，连接已关闭")
                        await self._close_websocket(ws)
                        failures += 1
                        continue

                    rt["websocket"] = ws
                    self.logger.info(f"[{account_name}] 连接成功，开始处理消息")

                await self._start_message_processing(account_name)

            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.logger.error(f"[{account_name}] 连接异常: {e}")
                failures += 1
                continue
            finally:
                await self._close_current_websocket(account_name)

            if loop.time() - session_start >= self.STABLE_SESSION_SECONDS:
                failures = 0
            else:
                failures += 1

    def _reconnect_delay(self, attempt: int) -> float:
        """计算第 attempt 次重连前的等待时长（指数退避 + 抖动 + 冷却）

        :param attempt: [int] 连续失败/短会话次数，从 1 开始计数。
        :return: [float] 等待秒数；达到 ``RECONNECT_COOLDOWN_AFTER`` 时返回冷却时长。
        """
        if attempt >= self.RECONNECT_COOLDOWN_AFTER:
            return self.RECONNECT_COOLDOWN_DELAY
        base = min(
            self.RECONNECT_BASE_DELAY * (2 ** (attempt - 1)),
            self.RECONNECT_MAX_DELAY,
        )
        return base + random.uniform(0, base * self.RECONNECT_JITTER_RATIO)

    async def _close_websocket(self, ws) -> None:
        """关闭 websocket 连接，忽略关闭过程中的异常

        :param ws: [Any] websocket 连接对象。
        :return: [None] 无返回值。
        """
        try:
            await ws.close()
        except Exception as e:
            self.logger.debug(f"关闭 websocket 失败: {e}")

    async def _close_current_websocket(self, account_name: str) -> None:
        """关闭并置空账户当前 websocket（不存在或已关闭时无操作）

        :param account_name: [str] 账户名。
        :return: [None] 无返回值。
        """
        rt = self._get_runtime(account_name)
        ws = rt.get("websocket")
        rt["websocket"] = None
        if ws is not None and not ws.closed:
            await self._close_websocket(ws)

    async def _try_resume(self, account_name: str) -> bool:
        """尝试使用 RESUME[4] 恢复连接

        :param account_name: [str] 账户名。
        :return: [bool] 是否成功恢复。
        """
        rt = self._get_runtime(account_name)
        account = self.accounts.get(account_name)
        if not account:
            return False

        ws = None
        try:
            url = await rt["api"].get_ws_gateway(account.compress)
            ws = await client.ws_connect(url)

            # 发送 RESUME 信令
            resume_payload = {"s": 4, "sn": rt["sn"]}
            await ws.send_text(json.dumps(resume_payload))
            self.logger.info(f"[{account_name}] 发送 RESUME[4] 信令，sn={rt['sn']}")

            # 等待响应（显式超时）
            msg = await asyncio.wait_for(ws.receive(), timeout=self.RESUME_WAIT_TIMEOUT)
            raw = self._decode_ws_message(msg, account.compress)
            if raw is None:
                self.logger.warning(f"[{account_name}] RESUME 失败，无法解析响应")
                await self._close_websocket(ws)
                return False
            data = json.loads(raw)

            if data.get("s") == 6:
                session_id = data.get("d", {}).get("session_id", "")
                self.logger.info(
                    f"[{account_name}] RESUME 成功，session_id: {session_id}"
                )
                rt["websocket"] = ws
                return True
            else:
                self.logger.warning(f"[{account_name}] RESUME 失败，收到响应: {data}")
                await self._close_websocket(ws)
                return False
        except Exception as e:
            self.logger.error(f"[{account_name}] RESUME 尝试失败: {e}")
            if ws is not None:
                await self._close_websocket(ws)
            return False

    async def _start_message_processing(self, account_name: str):
        """启动心跳与接收任务，任一结束即取消另一任务并返回

        :param account_name: [str] 账户名。
        :return: [None] 无返回值；连接结束时返回。
        """
        rt = self._get_runtime(account_name)
        heartbeat_task = asyncio.create_task(self._send_heartbeat(account_name))
        receive_task = asyncio.create_task(self._receive_messages(account_name))
        tasks = {heartbeat_task, receive_task}
        rt["heartbeat_task"] = heartbeat_task
        rt["receive_task"] = receive_task

        try:
            # 任一任务结束（断开/半开判定）即回收另一任务，避免心跳 sleep 拖慢重连
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            rt["heartbeat_task"] = None
            rt["receive_task"] = None

    def _decode_ws_message(self, msg, compress: bool = True) -> "str | None":
        """将 WSMessage 解码为字符串（处理 zlib 压缩）

        :param msg: [WSMessage] 网关帧。
        :param compress: [bool] 是否尝试 zlib 解压。
        :return: [str | None] 解码文本；CLOSE/ERROR 帧返回 None。
        """
        if msg.type in (WSMessage.CLOSE, WSMessage.ERROR):
            return None
        raw = msg.data
        if isinstance(raw, bytes):
            if compress:
                try:
                    raw = zlib.decompress(raw)
                except Exception as e:
                    # 解压失败按未压缩字节继续解码（软降级）；不打印帧内容
                    self.logger.debug(f"WS 帧 zlib 解压失败(按未压缩处理): {e}")
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
        return raw

    async def _wait_server_hello(self, websocket, account_name: str) -> bool:
        """等待服务器发送 hello 消息

        :param websocket: [Any] 新建的 websocket 连接。
        :param account_name: [str] 账户名。
        :return: [bool] 是否完成 HELLO[1] 握手。
        """
        account = self.accounts.get(account_name)
        compress = account.compress if account else True
        try:
            msg = await asyncio.wait_for(
                websocket.receive(), timeout=self.HELLO_WAIT_TIMEOUT
            )
            raw = self._decode_ws_message(msg, compress)
            if raw is None:
                return False
            data = json.loads(raw)
            if data["s"] == 1:
                self.logger.info(
                    f"[{account_name}] 成功接收到服务器信令: HELLO[1], 开始处理消息"
                )
                if data.get("d", {}).get("code", -1) == 0:
                    self.logger.info(f"[{account_name}] 连接成功")
                    return True
                return False
            return False
        except asyncio.TimeoutError:
            self.logger.error(
                f"[{account_name}] 等待服务器发送HELLO[1]信令超时, 请重试"
            )
            await self._close_websocket(websocket)
            return False

    async def _receive_messages(self, account_name: str):
        """持续接收消息（空闲超时判定半开连接）

        :param account_name: [str] 账户名。
        :return: [None] 无返回值；连接关闭或判定半开时返回。
        """
        rt = self._get_runtime(account_name)
        account = self.accounts.get(account_name)
        compress = account.compress if account else True
        websocket = rt["websocket"]

        while self._running and websocket:
            try:
                # 显式空闲超时：超过 RECV_IDLE_TIMEOUT 无任何数据视为半开连接
                msg = await asyncio.wait_for(
                    websocket.receive(), timeout=self.RECV_IDLE_TIMEOUT
                )

                if msg.type in (WSMessage.CLOSE, WSMessage.ERROR):
                    self.logger.warning(f"[{account_name}] WebSocket连接已关闭")
                    return

                raw = self._decode_ws_message(msg, compress)
                if raw is None:
                    return

                data = json.loads(raw)
                signal_type = data.get("s")

                self.logger.debug(f"[{account_name}] 收到消息: {data}")

                if signal_type == 0:
                    # 正常消息事件
                    await self._handle_message_signal(data, account_name)
                elif signal_type == 3:
                    # 心跳响应（PONG）：置位供心跳任务判定连接存活
                    rt["pong_event"].set()
                    self.logger.debug(f"[{account_name}] 收到心跳响应 PONG[3]")
                elif signal_type == 5:
                    # 需要重连
                    code = data.get("d", {}).get("code", "")
                    err = data.get("d", {}).get("err", "")
                    self.logger.error(
                        f"[{account_name}] 收到RECONNECT[5]信令，连接已失效，code={code}, err={err}"
                    )
                    await self._handle_reconnect_signal(account_name)
                    return
                elif signal_type == 6:
                    # RESUME 成功
                    session_id = data.get("d", {}).get("session_id", "")
                    self.logger.info(
                        f"[{account_name}] RESUME成功，session_id: {session_id}"
                    )
                else:
                    self.logger.warning(
                        f"[{account_name}] 收到未知信令类型: {signal_type}"
                    )

            except asyncio.TimeoutError:
                self.logger.warning(
                    f"[{account_name}] {self.RECV_IDLE_TIMEOUT:.0f} 秒内未收到任何数据，"
                    "判定连接半开，触发重连"
                )
                await self._handle_reconnect_signal(account_name)
                return
            except asyncio.CancelledError:
                return
            except Exception as e:
                self.logger.warning(f"[{account_name}] WebSocket接收异常: {e}")
                return

    async def _send_heartbeat(self, account_name: str):
        """发送心跳 PING[2] 并等待 PONG[3]

        等待超时视为半开连接：关闭当前 websocket 并返回，由连接循环按退避重连。

        :param account_name: [str] 账户名。
        :return: [None] 无返回值；连接关闭或 PONG 超时后返回。
        """
        rt = self._get_runtime(account_name)
        websocket = rt["websocket"]

        while (
            self._running
            and websocket
            and not websocket.closed
        ):
            try:
                rt["pong_event"].clear()
                payload = {"s": 2, "sn": rt["sn"]}
                await websocket.send_text(json.dumps(payload))
                self.logger.debug(
                    f"[{account_name}] 发送心跳 PING[2]，sn={rt['sn']}"
                )
                await self.emit_meta("heartbeat", rt["bot_id"])
                try:
                    await asyncio.wait_for(
                        rt["pong_event"].wait(),
                        timeout=self.HEARTBEAT_PONG_TIMEOUT,
                    )
                except asyncio.TimeoutError:
                    self.logger.warning(
                        f"[{account_name}] 心跳 PONG[3] 等待超时"
                        f"（{self.HEARTBEAT_PONG_TIMEOUT:.0f} 秒），判定连接半开，触发重连"
                    )
                    await self._close_current_websocket(account_name)
                    return
                await asyncio.sleep(self.HEARTBEAT_INTERVAL)
            except asyncio.CancelledError:
                return
            except Exception as e:
                self.logger.error(f"[{account_name}] 心跳发送异常: {e}")
                return

    async def _handle_reconnect_signal(self, account_name: str):
        """
        处理 RECONNECT[5] 信令

        Kook 规则:
        1. 收到 RECONNECT 后，必须重新获取 gateway
        2. 清空 sn 计数和消息队列
        3. 重新连接（HELLO 流程）
        """
        rt = self._get_runtime(account_name)
        self.logger.warning(
            f"[{account_name}] 收到 RECONNECT[5] 信令，开始重新连接..."
        )

        # 取消心跳任务
        if rt["heartbeat_task"]:
            rt["heartbeat_task"].cancel()
            try:
                await rt["heartbeat_task"]
            except asyncio.CancelledError:
                # 等待被取消任务结束属清理路径，debug 留痕
                self.logger.debug(f"[{account_name}] 心跳任务取消回收完成")
            rt["heartbeat_task"] = None

        # 关闭当前连接
        ws = rt["websocket"]
        if ws and not ws.closed:
            try:
                await ws.close()
            except Exception as e:
                # 重连前关闭失败不阻塞重连流程，引用随后置空
                self.logger.debug(f"[{account_name}] 重连前关闭连接失败(忽略): {e}")
        rt["websocket"] = None

        # 清空状态
        rt["sn"] = 0
        rt["buffer"].clear()
        rt["need_buffer"] = False

        # 重新连接会在 _connect_account() 方法的循环中自动进行

    async def _handle_message_signal(self, data: dict, account_name: str):
        """
        处理信令[0] - 正常消息接收

        Args:
            data: 消息数据，包含事件类型和事件数据
                  格式: {"s": 0, "d": {...}, "sn": 123}
            account_name: 账户名
        """
        rt = self._get_runtime(account_name)
        msg_sn = data.get("sn", 0)
        expected_sn = rt["sn"] + 1

        if msg_sn != expected_sn:
            if not rt["need_buffer"]:
                rt["need_buffer"] = True
                self.logger.warning(
                    f"[{account_name}] 消息序号不连续，进入暂存模式。"
                    f"期望sn={expected_sn}，实际sn={msg_sn}"
                )
            rt["buffer"].append(data)
            rt["buffer"].sort(key=lambda x: x.get("sn", 0))
            return

        await self._process_message(data, account_name)

        # 处理暂存区中的消息
        while rt["buffer"]:
            next_expected = rt["sn"] + 1
            found = False
            for i, buffered_msg in enumerate(rt["buffer"]):
                if buffered_msg.get("sn", 0) == next_expected:
                    self.logger.debug(
                        f"[{account_name}] 从暂存区处理消息，sn={next_expected}"
                    )
                    await self._process_message(buffered_msg, account_name)
                    rt["buffer"].pop(i)
                    found = True
                    break
            if not found:
                break

        if not rt["buffer"]:
            rt["need_buffer"] = False
            self.logger.debug(f"[{account_name}] 暂存区已清空，退出暂存模式")

    async def _process_message(self, data: dict, account_name: str):
        """
        处理单条消息，转换为OneBot12格式并分发到事件系统

        Args:
            data: 消息数据
            account_name: 账户名
        """
        rt = self._get_runtime(account_name)
        rt["sn"] = data.get("sn", rt["sn"])

        converter = rt["converter"]

        # 检查是否为机器人发送的消息（仅针对消息事件）
        d = data.get("d", {})
        kook_type = d.get("type", 0)
        if kook_type != 255:  # 非 notice 事件才过滤机器人消息
            author = d.get("extra", {}).get("author", {})
            if author.get("bot", False):
                return

        try:
            onebot_event = converter.convert(data)
            onebot_event["self"]["account_id"] = account_name
            await self.sdk.adapter.emit(onebot_event)
            self.logger.debug(
                f"[{account_name}] 事件已分发: "
                f"{onebot_event.get('type')} - {onebot_event.get('detail_type')}"
            )
        except Exception as e:
            self.logger.error(
                f"[{account_name}] 事件处理异常: {e}, 原始数据: {data}"
            )

    async def shutdown(self):
        """关闭适配器，断开所有账户连接

        :return: [None] 无返回值。
        """
        self._running = False

        # 取消连接任务
        for task in self._connect_tasks.values():
            if not task.done():
                task.cancel()
        if self._connect_tasks:
            await asyncio.gather(
                *self._connect_tasks.values(), return_exceptions=True
            )
        self._connect_tasks.clear()

        # 关闭每个账户的资源
        for account_name, rt in self._account_runtime.items():
            # 取消心跳/接收任务
            for key in ("heartbeat_task", "receive_task"):
                t = rt.get(key)
                if t and not t.done():
                    t.cancel()
            try:
                if rt.get("heartbeat_task"):
                    await rt["heartbeat_task"]
            except (asyncio.CancelledError, Exception) as e:
                # 关闭期任务回收属 best-effort 清理，失败不阻塞后续清理
                self.logger.debug(f"[{account_name}] 关闭时回收心跳任务失败(忽略): {e}")

            ws = rt.get("websocket")
            if ws and not ws.closed:
                try:
                    await ws.close()
                except Exception as e:
                    self.logger.error(
                        f"[{account_name}] 关闭连接失败: {e}"
                    )

        # 对每个账户发送 disconnect meta
        for account_name, account in self.enabled_accounts.items():
            rt = self._get_runtime(account_name)
            bot_id = rt.get("bot_id") or account.bot_id or ""
            try:
                await self.emit_meta("disconnect", bot_id)
            except Exception as e:
                # 关闭期 disconnect meta 事件发送失败不阻塞清理
                self.logger.debug(f"[{account_name}] 关闭时发送 disconnect meta 失败(忽略): {e}")

        self.logger.info("Kook适配器已关闭")

    async def call_api(self, endpoint: str, _account_id: str = None, **params):
        """调用平台 API

        根据 endpoint 和 target_type 映射到具体的 API 方法：
        - /message/create + target_type=group -> send_message (频道消息)
        - /message/create + target_type=user -> send_direct_message (私信消息)
        - /message/update + target_type=user -> update_direct_message (更新私信消息)
        - /message/delete + target_type=user -> delete_direct_message (删除私信消息)
        - /asset/create -> upload_asset
        - upload_file -> upload_asset（标准文件动作，file_id 为资源 URL）
        - get_file -> http(s) file_id 原样返回 URL / 下载字节
        - 分片文件动作 -> retcode=10002（asset/create 无分片接口）

        :param endpoint: [str] OneBot12 动作端点或标准动作名。
        :param _account_id: [str | None] 账户名（旧参数名，与 ``params["account_id"]`` 双兼容）。
        :param params: 平台 API 参数。
        :return: [dict] 标准响应或失败响应。
        """
                # 标准字段 account_id 与旧名 _account_id 双兼容（ApiDSL.Using 传标准名）
        account_id = params.pop("account_id", None) or _account_id
        account_name, account = self._resolve_account(account_id)
        rt = self._get_runtime(account_name)
        api = rt.get("api")
        if api is None:
            return self.make_error(
                retcode=33001,
                message=f"账户 {account_name} 的 API 实例未初始化",
                raw=None,
            )

        echo = params.pop("echo", None)
        if endpoint == "upload_file":
            return await self._handle_upload_file(api, params, echo)
        if endpoint == "get_file":
            return await self._handle_get_file(params, echo)
        if endpoint in UNSUPPORTED_FILE_ACTIONS:
            return self._file_action_echo(
                self.make_error(
                    retcode=10002,
                    message=f"Kook 不支持分片文件动作: {endpoint}",
                    raw=None,
                ),
                echo,
            )

        target_type = params.get("target_type", "group")

        # 移除内部使用的 target_type 参数，避免传递给 API
        api_params = {k: v for k, v in params.items() if k != "target_type"}

        if endpoint == "/message/create":
            if target_type in ("private", "user"):
                return await api.send_direct_message(**api_params)
            else:
                return await api.send_message(**api_params)
        elif endpoint == "/message/update":
            if target_type in ("private", "user"):
                return await api.update_direct_message(**api_params)
            else:
                return await api.update_channel_message(**api_params)
        elif endpoint == "/message/delete":
            if target_type in ("private", "user"):
                return await api.delete_direct_message(**api_params)
            else:
                return await api.delete_channel_message(**api_params)
        elif endpoint == "/asset/create":
            return await api.upload_asset(**params)
        else:
            return self.make_error(
                retcode=10002,
                message=f"未知的 API endpoint: {endpoint}",
                raw=None,
            )

    # ------------------------------------------------------------------
    # 标准文件动作（upload_file / get_file）
    # ------------------------------------------------------------------

    @staticmethod
    def _file_action_echo(response: dict, echo) -> dict:
        """为文件动作响应补充 echo 字段

        :param response: 标准响应字典。
        :param echo: 回显字段（None 时不附加）。
        :return: [dict] 原响应字典。
        """
        if echo:
            response["echo"] = echo
        return response

    async def _handle_upload_file(self, api, params: Dict, echo) -> dict:
        """标准 upload_file：经 /asset/create 登记资源，file_id 为返回的 URL

        asset/create 为 multipart 上传，返回的 url 可直接用作发送 file_url。
        type=url/path/data 分别映射 upload_asset 的 file_url/file_path/file；
        headers/sha256 参数不消费。

        :param api: 账户 CallApi 实例。
        :param params: 动作参数（type/name/url/path/data）。
        :param echo: 回显字段。
        :return: [dict] 标准响应，成功时 data.file_id 与 data.url 为资源 URL；
            参数错误 10003，平台失败透传 upload_asset 响应。
        """
        source_type = str(params.get("type") or "")
        name = str(params.get("name") or "") or None
        kwargs: Dict[str, Any] = {"filename": name}
        if source_type == "data":
            data = params.get("data")
            if not isinstance(data, (bytes, bytearray)):
                return self._file_action_echo(
                    self.make_error(
                        retcode=10003, message="type=data 时必须提供 data（bytes）", raw=None
                    ),
                    echo,
                )
            kwargs["file"] = bytes(data)
        elif source_type == "path":
            path = params.get("path")
            if not path:
                return self._file_action_echo(
                    self.make_error(
                        retcode=10003, message="type=path 时必须提供 path", raw=None
                    ),
                    echo,
                )
            kwargs["file_path"] = str(path)
        elif source_type == "url":
            url = params.get("url")
            if not url:
                return self._file_action_echo(
                    self.make_error(
                        retcode=10003, message="type=url 时必须提供 url", raw=None
                    ),
                    echo,
                )
            kwargs["file_url"] = str(url)
        else:
            return self._file_action_echo(
                self.make_error(
                    retcode=10003, message=f"upload_file 不支持的 type: {source_type!r}", raw=None
                ),
                echo,
            )

        result = await api.upload_asset(**kwargs)
        if isinstance(result, dict) and result.get("status") == "ok":
            data = result.get("data") or {}
            url = data.get("url", "")
            if url:
                data["file_id"] = url
        return self._file_action_echo(result, echo)

    async def _handle_get_file(self, params: Dict, echo) -> dict:
        """标准 get_file：http(s) file_id 即资源 URL

        Kook 资源登记产物为 http(s) URL：type=url 原样返回该地址，
        type=data 下载字节，type=path 无法提供本地路径（10004）；
        非 http(s) file_id 无法解析（10002）。

        :param params: 动作参数（file_id/type）。
        :param echo: 回显字段。
        :return: [dict] 标准响应（data.url 或 data.data，附 name）。
        """
        file_id = str(params.get("file_id") or "")
        get_type = str(params.get("type") or "url").lower()
        if not file_id:
            return self._file_action_echo(
                self.make_error(retcode=10003, message="get_file 缺少 file_id", raw=None),
                echo,
            )
        if not file_id.startswith(("http://", "https://")):
            return self._file_action_echo(
                self.make_error(
                    retcode=10002,
                    message=f"Kook 资源仅登记为 http(s) URL，无法解析: {file_id}",
                    raw=None,
                ),
                echo,
            )
        if get_type not in ("url", "data", "path"):
            return self._file_action_echo(
                self.make_error(
                    retcode=10004, message=f"不支持的获取方式: {get_type}", raw=None
                ),
                echo,
            )
        if get_type == "path":
            return self._file_action_echo(
                self.make_error(
                    retcode=10004, message="Kook 远程资源不支持本地 path 获取", raw=None
                ),
                echo,
            )

        name = unquote(urlparse(file_id).path.rsplit("/", 1)[-1]) or "file"
        if get_type == "url":
            return self._file_action_echo(
                self.make_response(data={"url": file_id, "name": name}), echo
            )

        try:
            resp = await client.get(file_id)
            body = await resp.read()
        except Exception as e:
            self.logger.error(f"下载 Kook 资源失败: {e}")
            return self._file_action_echo(
                self.make_error(retcode=33001, message=f"下载文件失败: {e}", raw=None),
                echo,
            )
        return self._file_action_echo(
            self.make_response(data={"data": body, "name": name}), echo
        )

    # ------------------------------------------------------------------
    # Api 类（OneBot12 标准Api动作映射）
    # ------------------------------------------------------------------
    class Api(BaseAdapter.Api):
        """Kook 标准 API 动作实现（ApiDSL）

        {!--< tips >!--}
        1. get_self_info → GET /users/@me
        2. get_user_info → POST /user/view
        3. get_guild_info → POST /guild/view；get_guild_list → POST /guild/list
        4. get_channel_info → POST /channel/view；get_channel_list → POST /channel/list
        5. delete_message → POST /message/delete（Kook 仅需 msg_id）
        {!--< /tips >!--}
        """

        @property
        def _api(self):
            account_name = self._adapter._resolve_account(self._account_id)[0]
            rt = self._adapter._get_runtime(account_name)
            return rt.get("api")

        async def get_self_info(self) -> dict:
            r = await self._api.request("GET", "/users/@me")
            if r.get("status") != "ok":
                return r
            u = r.get("data") or {}
            r["data"] = {
                "user_id": str(u.get("id", "")),
                "user_name": u.get("username", ""),
                "user_displayname": u.get("nickname") or u.get("username", ""),
                "user_avatar": u.get("avatar", ""),
                "bot": bool(u.get("bot", False)),
            }
            return r

        async def get_user_info(self, user_id: str) -> dict:
            """查询用户信息，未提供的用户备注返回空字符串。
            :param user_id: [str] 用户标识。
            :return: [dict] 标准用户信息响应或平台失败响应。
            """
            r = await self._api.request("POST", "/user/view", {"user_id": str(user_id)})
            if r.get("status") != "ok":
                return r
            u = r.get("data") or {}
            r["data"] = {
                "user_id": str(u.get("id", user_id)),
                "user_name": u.get("username", ""),
                "user_displayname": u.get("nickname") or u.get("username", ""),
                "user_remark": "",
                "user_avatar": u.get("avatar", ""),
                "bot": bool(u.get("bot", False)),
            }
            return r

        async def get_guild_info(self, guild_id: str) -> dict:
            r = await self._api.request("POST", "/guild/view", {"guild_id": str(guild_id)})
            if r.get("status") != "ok":
                return r
            g = r.get("data") or {}
            r["data"] = {
                "guild_id": str(g.get("id", guild_id)),
                "guild_name": g.get("name", ""),
                "guild_avatar": g.get("icon", ""),
                "guild_member_count": g.get("user_count", 0),
                "guild_master_id": str(g.get("master_id", "")),
                # 旧字段保留，避免破坏已有调用方
                "group_id": str(g.get("id", guild_id)),
                "group_name": g.get("name", ""),
                "group_avatar": g.get("icon", ""),
                "group_member_count": g.get("user_count", 0),
                "group_master_id": str(g.get("master_id", "")),
            }
            return r

        async def get_guild_list(self, page: int = 1, page_size: int = 50) -> dict:
            r = await self._api.request(
                "POST", "/guild/list", {"page": int(page), "page_size": int(page_size)}
            )
            if r.get("status") != "ok":
                return r
            items = r.get("data", {}).get("items", []) or []
            r["data"] = [
                {
                    "guild_id": str(g.get("id", "")),
                    "guild_name": g.get("name", ""),
                    # 旧字段保留，避免破坏已有调用方
                    "group_id": str(g.get("id", "")),
                    "group_name": g.get("name", ""),
                }
                for g in items
                if isinstance(g, dict)
            ]
            return r

        async def get_channel_info(self, guild_id=None, channel_id=None) -> dict:
            # 兼容旧签名 get_channel_info(channel_id)：只传一个位置参数时视为 channel_id
            if channel_id is None:
                guild_id, channel_id = None, guild_id
            r = await self._api.request("POST", "/channel/view", {"channel_id": str(channel_id)})
            if r.get("status") != "ok":
                return r
            c = r.get("data") or {}
            r["data"] = {
                "channel_id": str(c.get("id", channel_id)),
                "channel_name": c.get("name", ""),
                "channel_type": c.get("type", ""),
                "guild_id": str(c.get("guild_id", "")),
            }
            return r

        async def get_channel_list(
            self, guild_id: str, page: int = 1, page_size: int = 50, *, joined_only: bool = False
        ) -> dict:
            """查询服务器频道，当前实现不支持按加入状态筛选。
            :param guild_id: [str] 服务器标识。
            :param page: [int] 平台分页页码，默认 1。
            :param page_size: [int] 平台每页条数，默认 50。
            :param joined_only: [bool] 默认 False；True 返回 10004，不请求平台。
            :return: [dict] 标准频道列表响应或失败响应。
            """
            if joined_only:
                return self._adapter.make_error(retcode=10004, message="当前实现不支持 joined_only=True")
            r = await self._api.request(
                "POST",
                "/channel/list",
                {"guild_id": str(guild_id), "page": int(page), "page_size": int(page_size)},
            )
            if r.get("status") != "ok":
                return r
            items = r.get("data", {}).get("items", []) or []
            r["data"] = [
                {"channel_id": str(c.get("id", "")), "channel_name": c.get("name", "")}
                for c in items
                if isinstance(c, dict)
            ]
            return r

        async def get_channel_member_list(self, guild_id=None, channel_id=None) -> dict:
            """获取频道内成员列表（扩展动作）"""
            # 兼容旧签名 get_channel_member_list(channel_id)：只传一个位置参数时视为 channel_id
            if channel_id is None:
                guild_id, channel_id = None, guild_id
            return await self._api.request(
                "POST", "/channel/user-list", {"channel_id": str(channel_id)}
            )

        async def get_guild_member_info(self, guild_id: str, user_id: str) -> dict:
            return self._adapter.make_error(retcode=10002, message="Kook 暂不支持获取服务器成员信息")

        async def get_guild_member_list(self, guild_id: str) -> dict:
            return self._adapter.make_error(retcode=10002, message="Kook 暂不支持获取服务器成员列表")

        async def set_guild_name(self, guild_id: str, guild_name: str) -> dict:
            return self._adapter.make_error(retcode=10002, message="Kook 暂不支持修改服务器名称")

        async def leave_guild(self, guild_id: str) -> dict:
            return self._adapter.make_error(retcode=10002, message="Kook 暂不支持退出服务器")

        async def leave_channel(self, guild_id: str, channel_id: str) -> dict:
            return self._adapter.make_error(retcode=10002, message="Kook 暂不支持退出频道")

        async def delete_message(self, message_id: str) -> dict:
            return await self._adapter.call_api(
                endpoint="/message/delete",
                _account_id=self._account_id,
                msg_id=str(message_id),
            )

        async def get_status(self) -> dict:
            ad = self._adapter
            bots = []
            for name, rt in ad._account_runtime.items():
                bots.append({
                    "self": {"platform": ad.platform, "user_id": rt.get("bot_id", ""), "account_id": name},
                    "online": bool(rt.get("websocket") is not None),
                })
            return ad.make_response(data={"good": any(b["online"] for b in bots), "bots": bots})

        async def get_version(self) -> dict:
            from . import __version__

            return self._adapter.make_response(
                data={"impl": "ErisPulse-KookAdapter", "version": __version__, "onebot_version": "12"}
            )

        async def get_supported_actions(self) -> dict:
            actions = {
                "get_self_info", "get_user_info", "get_guild_info", "get_guild_list",
                "get_channel_info", "get_channel_list", "get_channel_member_list",
                "delete_message", "get_status", "get_version", "get_supported_actions",
            }
            return self._adapter.make_response(data=sorted(actions))

    # ------------------------------------------------------------------
    # Send 类
    # ------------------------------------------------------------------
    class Send(BaseAdapter.Send):
        _KOOK_MSG_TYPE_MAP = {
            "text": 1,
            "image": 2,
            "video": 3,
            "file": 4,
            "audio": 8,
            "record": 8,
            "markdown": 9,
            "kook_card": 10,
        }

        def _build_modifiers(self) -> dict:
            modifiers = {}
            if self._at_all:
                modifiers["mention_all"] = True
            if self._at_user_ids:
                modifiers["mention"] = self._at_user_ids
            if self._reply_message_id:
                modifiers["quote"] = self._reply_message_id
            return modifiers

        def _error_response(self, message: str, retcode: int = 10002) -> dict:
            err = self._adapter.make_error(
                retcode=retcode,
                message=message,
                raw=None,
            )
            err["kook_raw"] = None
            return err

        def Text(self, text: str):
            return self.Raw_ob12([{"type": "text", "data": {"text": text}}])

        _keyboard_rows = None

        def Keyboard(self, rows):
            """
            附加按钮/键盘（跨平台交互组件标准）

            :param rows: 通用标准结构 [[{"label": "..", "type": "callback|link", "data": ".."}]]
            :return: Send 实例，支持链式调用

            :example:
            >>> rows = [[{"label": "选项A", "type": "callback", "data": "vote:A"}]]
            >>> await kook.Send.To("channel", cid).Keyboard(rows).Text("请选择")
            """
            self._keyboard_rows = rows
            return self

        def Image(self, file):
            return self.Raw_ob12([{"type": "image", "data": {"file": file}}])

        def Video(self, file):
            return self.Raw_ob12([{"type": "video", "data": {"file": file}}])

        def File(self, file, filename=None):
            return self.Raw_ob12(
                [{"type": "file", "data": {"file": file, "filename": filename}}]
            )

        def Voice(self, file):
            return self.Raw_ob12([{"type": "audio", "data": {"file": file}}])

        def Markdown(self, text: str):
            return self.Raw_ob12([{"type": "markdown", "data": {"markdown": text}}])

        def Card(self, card_data: dict):
            return self.Raw_ob12([{"type": "kook_card", "data": {"card": card_data}}])

        def MergeForward(self, nodes, title: str = "合并聊天记录"):
            """发送合并转发消息（渲染为 Kook 卡片：标题 + 每条消息一个 section）

            :param nodes: go-cqhttp 扩展的 OneBot v11 合并转发节点数组（或单节点 dict）
            :param title: 卡片标题
            :return: asyncio.Task
            """
            if isinstance(nodes, dict):
                nodes = [nodes]
            return asyncio.create_task(
                self._do_send_merge_forward(
                    [n for n in nodes if isinstance(n, dict)], title
                )
            )

        async def _do_send_merge_forward(self, nodes, title: str = "合并聊天记录"):
            card = _build_forward_kook_card(nodes, title)
            if not card:
                return self._error_response("MergeForward: 节点无有效文本内容")
            modifiers = self._build_modifiers()
            return await self._adapter.call_api(
                endpoint="/message/create",
                _account_id=self.send_context.get("account_id"),
                target_type=self._target_type,
                target_id=self._target_id,
                content=json.dumps(card),
                type=10,
                **modifiers,
            )

        async def _upload_file(self, file, filename=None):
            if isinstance(file, bytes):
                upload_result = await self._adapter.call_api(
                    endpoint="/asset/create",
                    _account_id=self.send_context.get("account_id"),
                    file=file,
                    filename=filename,
                )
            elif isinstance(file, str):
                if file.startswith(("http://", "https://")):
                    upload_result = await self._adapter.call_api(
                        endpoint="/asset/create",
                        _account_id=self.send_context.get("account_id"),
                        file_url=file,
                        filename=filename,
                    )
                else:
                    upload_result = await self._adapter.call_api(
                        endpoint="/asset/create",
                        _account_id=self.send_context.get("account_id"),
                        file_path=file,
                        filename=filename,
                    )
            else:
                return None
            if upload_result["retcode"] != 0:
                return None
            return upload_result["data"]["url"]

        def Raw_ob12(self, message):
            """发送 OneBot12 消息段

            text/markdown 段超过 ``TEXT_CHUNK_THRESHOLD`` 字符时按阈值顺序
            分片为多条消息发送，quote/mention 等修饰仅作用于首片；卡片
            （kook_card/keyboard 组合）与媒体段不分片。返回最后一条消息的
            标准响应。

            :param message: OneBot12 消息段列表或单个消息段 dict。
            :return: asyncio.Task（结果为标准响应字典）。
            """
            import asyncio

            async def _send():
                if isinstance(message, dict):
                    segments = [message]
                else:
                    segments = message

                # 标准 keyboard 段（跨平台交互组件标准）→ Kook 卡片 action-group
                keyboard_rows = self._keyboard_rows
                kb_segments = [
                    s for s in segments if isinstance(s, dict) and s.get("type") == "keyboard"
                ]
                if kb_segments:
                    keyboard_rows = kb_segments[-1].get("data", {}).get("rows", [])
                    segments = [
                        s for s in segments
                        if not (isinstance(s, dict) and s.get("type") == "keyboard")
                    ]
                self._keyboard_rows = None

                # node 段解析：纯 node 列表自动路由合并转发卡片；混合列表降级为纯文本
                if segments and all(
                    isinstance(s, dict) and s.get("type") == "node" for s in segments
                ):
                    return await self._do_send_merge_forward(segments)
                segments = [
                    {"type": "text", "data": {"text": _forward_nodes_plain(s)}}
                    if isinstance(s, dict) and s.get("type") == "node"
                    else s
                    for s in segments
                ]

                modifiers = self._build_modifiers()
                # 段级 mention/mention_all/reply 修饰合并进首条消息的修饰参数
                for segment in segments:
                    seg_type = segment.get("type")
                    seg_data = segment.get("data", {})
                    if seg_type == "mention":
                        modifiers.setdefault("mention", [])
                        if seg_data.get("user_id") not in modifiers["mention"]:
                            modifiers["mention"].append(seg_data["user_id"])
                    elif seg_type == "mention_all":
                        modifiers["mention_all"] = True
                    elif seg_type == "reply":
                        modifiers["quote"] = seg_data.get("message_id")

                results = []
                pending_text = ""
                modifiers_used = False

                for segment in segments:
                    seg_type = segment.get("type")
                    seg_data = segment.get("data", {})

                    if seg_type in ("mention", "mention_all", "reply"):
                        continue

                    kook_type = self._KOOK_MSG_TYPE_MAP.get(seg_type)
                    if kook_type is None:
                        self._adapter.logger.warning(f"不支持的消息段类型: {seg_type}")
                        continue

                    if seg_type in ("text", "markdown"):
                        content = seg_data.get("text") or seg_data.get("markdown", "")
                        if kook_type == 10:
                            content = json.dumps(seg_data.get("card", {}))
                        # 携带键盘的文本 → 组合为卡片消息（section + action-group）
                        if keyboard_rows is not None:
                            pending_text = content
                            continue
                        contents = _split_text(content, self._adapter.TEXT_CHUNK_THRESHOLD)
                    elif seg_type == "kook_card":
                        content = json.dumps(seg_data.get("card", {}))
                        kook_type = 10
                        contents = [content]
                    elif seg_type in ("image", "video", "file", "audio", "record"):
                        file_source = seg_data.get("file") or seg_data.get("url", "")
                        filename = seg_data.get("filename")
                        url = await self._upload_file(file_source, filename)
                        if url is None:
                            results.append(
                                self._error_response(f"文件上传失败: {seg_type}")
                            )
                            continue
                        content = url
                        contents = [content]
                    else:
                        content = str(seg_data)
                        contents = [content]

                    for piece in contents:
                        result = await self._adapter.call_api(
                            endpoint="/message/create",
                            _account_id=self.send_context.get("account_id"),
                            target_type=self._target_type,
                            target_id=self._target_id,
                            content=piece,
                            type=kook_type,
                            **({} if modifiers_used else modifiers),
                        )
                        modifiers_used = True
                        results.append(result)

                # 有键盘未消费时，将暂存文本组装为卡片消息发送
                if keyboard_rows is not None:
                    card = self._build_keyboard_card(pending_text, keyboard_rows)
                    result = await self._adapter.call_api(
                        endpoint="/message/create",
                        _account_id=self.send_context.get("account_id"),
                        target_type=self._target_type,
                        target_id=self._target_id,
                        content=json.dumps(card),
                        type=10,
                        **({} if modifiers_used else modifiers),
                    )
                    results.append(result)

                return (
                    results[-1]
                    if results
                    else self._error_response("没有可发送的消息段")
                )

            return asyncio.create_task(_send())

        @staticmethod
        def _build_keyboard_card(text: str, rows) -> list:
            """通用 keyboard rows → Kook 卡片（section + action-group）

            按钮映射：callback → click:return + value；link → click:link + url
            """
            modules = []
            if text:
                modules.append({
                    "type": "section",
                    "text": {"type": "kmarkdown", "content": text},
                })
            elements = []
            for row in rows or []:
                for b in row or []:
                    if not isinstance(b, dict):
                        continue
                    label = b.get("label", "")
                    btn = {"type": "button", "text": {"type": "plain-text", "content": label}}
                    if b.get("type") == "link":
                        btn["click"] = "link"
                        btn["url"] = b.get("data", "")
                    else:
                        btn["click"] = "return"
                        btn["value"] = b.get("data", "")
                    elements.append(btn)
            if elements:
                modules.append({"type": "action-group", "elements": elements})
            return [{"type": "card", "modules": modules}]

        def Edit(self, msg_id: str, content: str):
            """编辑消息（仅支持 KMarkdown 和 CardMessage）"""
            import asyncio

            return asyncio.create_task(
                self._adapter.call_api(
                    endpoint="/message/update",
                    _account_id=self.send_context.get("account_id"),
                    target_type=self._target_type,
                    msg_id=msg_id,
                    content=content,
                )
            )

        def Recall(self, msg_id: str):
            """撤回消息"""
            import asyncio

            return asyncio.create_task(
                self._adapter.call_api(
                    endpoint="/message/delete",
                    _account_id=self.send_context.get("account_id"),
                    target_type=self._target_type,
                    msg_id=msg_id,
                )
            )

        def Upload(self, file_path: str):
            """上传本地文件

            Args:
                file_path: 本地文件路径

            Returns:
                上传结果，包含文件的 URL
            """
            import asyncio

            return asyncio.create_task(
                self._adapter.call_api(
                    endpoint="/asset/create",
                    _account_id=self.send_context.get("account_id"),
                    file_path=file_path,
                )
            )
