"""AstrBot entry point and Minecraft session routing."""

import asyncio
import json
from collections.abc import Iterator
from functools import partial
from time import monotonic

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.message_components import Image
from astrbot.api.star import Context, Star, StarTools
from astrbot.core.star.filter.command import GreedyStr

from .core import platform as mc_platform
from .core.actions import CommandList, CustomCommand, command_root, matches_rule
from .core.cards import AvatarCache, render_card, server_icon
from .core.config import ServerEntry, identifiers, object_section
from .core.link import IdentityStore, Link, LinkError, node_id
from .core.native_link import NativeEndpoint, NativeLink, ProbeEndpoint, ProbeLink
from .tools.llm_tools import build_tools


class ForwardingFilter(filter.CustomFilter):
    def filter(self, event: AstrMessageEvent, cfg: AstrBotConfig) -> bool:
        runtime = mc_platform.runtime
        if runtime is None:
            return False
        matches, usages = runtime.shortcuts(event)
        return (
            bool(matches or usages)
            or runtime.numbered_choice(event) is not None
            or next(runtime.forwarding(event), None) is not None
        )


class MinecraftAdapter(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.entries: dict[str, ServerEntry] = {}
        self.links: dict[str, Link | NativeLink | ProbeLink] = {}
        self.tasks: list[asyncio.Task] = []
        self.avatars = AvatarCache()
        self.pending_choices: dict[
            tuple[str, str], tuple[float, tuple[str, ...], str, str]
        ] = {}
        tools = object_section(config, "llm_tools")
        self.selected_tools = identifiers(tools, "enabled_tools")
        self.model_commands = CommandList.parse(tools, "llm_tools")
        self.registered_tools = []

    async def initialize(self) -> None:
        client = node_id(self.config.get("client_id", "astrbot-main"))
        directory = StarTools.get_data_dir("astrbot_plugin_minecraft_adapter") / "v3_2"
        identity = None
        for index, row in enumerate(self.config.get("mc_servers", []), 1):
            if isinstance(row, dict) and not row.get("enabled", True):
                continue
            try:
                if not isinstance(row, dict):
                    raise TypeError("服务器模板必须是对象")
                entry = ServerEntry.parse(row)
                endpoint = entry.endpoint
                if endpoint.id in self.entries:
                    raise ValueError(f"服务器 ID 重复：{endpoint.id}")
                handler = partial(self.on_server_event, entry)
                if isinstance(endpoint, ProbeEndpoint):
                    link = ProbeLink(endpoint)
                elif isinstance(endpoint, NativeEndpoint):
                    link = NativeLink(
                        endpoint, handler if entry.player_events else None
                    )
                else:
                    if identity is None:
                        identity = IdentityStore(directory)
                    link = Link(
                        endpoint,
                        client,
                        identity,
                        handler,
                        partial(
                            self.clear_pairing,
                            row["server"],
                            endpoint.pairing_id,
                            endpoint.pairing_code,
                        ),
                    )
            except (TypeError, ValueError) as error:
                logger.error(f"Minecraft 第 {index} 项配置无效：{error}")
                continue
            self.entries[endpoint.id] = entry
            self.links[endpoint.id] = link
            if not isinstance(link, ProbeLink):
                self.tasks.append(
                    asyncio.create_task(link.serve(), name=f"minecraft:{endpoint.id}")
                )
        mc_platform.runtime = self
        if self.selected_tools:
            available = build_tools(self)
            self.registered_tools = [
                tool
                for key, tools in available.items()
                if key in self.selected_tools
                for tool in tools
            ]
            if self.registered_tools:
                self.context.add_llm_tools(*self.registered_tools)

    async def terminate(self) -> None:
        if mc_platform.runtime is self:
            mc_platform.runtime = None
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.tasks.clear()
        await self.avatars.close()
        if self.registered_tools:
            registry = self.context.provider_manager.llm_tools
            for tool in self.registered_tools:
                if any(current is tool for current in registry.func_list):
                    registry.remove_func(tool.name)
            self.registered_tools.clear()

    def clear_pairing(self, server: dict, pair_id: str, code: str) -> None:
        if not pair_id or (server.get("pairing_id"), server.get("pairing_code")) != (
            pair_id,
            code,
        ):
            return
        server["pairing_id"] = server["pairing_code"] = ""
        try:
            self.config.save_config()
        except OSError:
            logger.exception("Minecraft 已保存节点信任，清理配置中的配对字段失败")

    async def send_to_session(self, session: str, text: str) -> None:
        try:
            if not await self.context.send_message(
                session, MessageChain().message(text)
            ):
                logger.warning(f"Minecraft 找不到目标会话 {session}")
        except Exception:  # noqa: BLE001 - Platform delivery failures are isolated per session.
            logger.exception(f"Minecraft 向会话 {session} 发送消息失败")

    async def on_server_event(
        self, entry: ServerEntry, operation: str, data: dict
    ) -> None:
        endpoint = entry.endpoint.id
        backend = data.get("server", "") if entry.endpoint.role == "velocity" else ""
        route = f"{endpoint}/{backend}" if backend else endpoint
        platform = self.context.get_platform("minecraft")
        publish = getattr(platform, "publish", None)
        if operation == "ai.request" and entry.ai:
            if callable(publish):
                publish(endpoint, data, private=True, wake=True)
            else:
                await self.send_game_reply(
                    endpoint, data["uuid"], "AstrBot 的 Minecraft 平台尚未启用。"
                )
            return
        if operation == "chat.message":
            chat_text = data.get("text", "").strip()
            if entry.ai and chat_text and callable(publish):
                publish(endpoint, data, private=False, wake=bool(data.get("wake")))
            if not entry.bridge or not data.get("bridge", True):
                return
            bridge_text = data.get("bridge_text", chat_text).strip()
            if not bridge_text:
                return
            text = entry.chat_format.format(
                server=route,
                server_id=endpoint,
                backend=backend,
                player=data["name"],
                player_name=data["name"],
                player_id=data["uuid"],
                uuid=data["uuid"],
                message=bridge_text,
            )
        elif entry.player_events and operation in {
            "player.join",
            "player.leave",
            "player.switch",
        }:
            if entry.endpoint.role == "velocity" and not backend:
                return
            if operation == "player.switch":
                text = f"[{route}] {data['name']} 切换到了此子服"
            else:
                action = "加入" if operation == "player.join" else "离开"
                text = f"[{route}] {data['name']} {action}了服务器"
        else:
            return
        await asyncio.gather(
            *(self.send_to_session(session, text) for session in entry.sessions)
        )

    async def send_game_reply(self, endpoint: str, recipient: str, text: str) -> None:
        server, _, backend = endpoint.partition("/")
        link = self.links.get(server)
        if link is None:
            return
        try:
            request = {"kind": "ai", "player": recipient, "text": text[:1500]}
            if backend:
                request["target"] = backend
            await link.request("chat.send", request)
        except LinkError as error:
            logger.warning(f"Minecraft {endpoint} 回复游戏会话失败：{error.code}")

    def visible(self, event: AstrMessageEvent) -> list[ServerEntry]:
        if event.get_platform_name() == "minecraft":
            endpoint = event.session_id.split("/", 1)[0]
            entry = self.entries.get(endpoint)
            return [entry] if entry and entry.endpoint.role != "probe" else []
        return [
            entry
            for entry in self.entries.values()
            if event.unified_msg_origin in entry.sessions
        ]

    async def proxy_backends(self, entry: ServerEntry) -> list[str]:
        try:
            data = await self.links[entry.endpoint.id].request("server.list")
            return data["servers"]
        except LinkError:
            return []

    async def select(
        self,
        event: AstrMessageEvent,
        target: str,
        continuation: tuple[str, str] | None = None,
    ) -> tuple[ServerEntry, str]:
        entries = self.visible(event)
        if continuation and continuation[0] not in ("status", "players"):
            entries = [entry for entry in entries if entry.endpoint.role != "probe"]
        game = event.get_platform_name() == "minecraft"
        parts = event.session_id.split("/") if game else []
        current = parts[1] if len(parts) == 3 else ""
        if target:
            if continuation is not None:
                self.pending_choices.pop(
                    (event.unified_msg_origin, event.get_sender_id()), None
                )
            name, separator, backend = target.removeprefix("@").partition("/")
            for entry in entries:
                if entry.endpoint.id != name:
                    continue
                if not separator:
                    return entry, current
                if (
                    entry.endpoint.role == "velocity"
                    and backend
                    and (not game or not current or backend == current)
                ):
                    try:
                        return entry, node_id(backend)
                    except ValueError:
                        break
            if not separator and name:
                proxies = [
                    entry for entry in entries if entry.endpoint.role == "velocity"
                ]
                if game and current:
                    matches = proxies if name == current else []
                else:
                    names = await asyncio.gather(
                        *(self.proxy_backends(entry) for entry in proxies)
                    )
                    matches = [
                        entry
                        for entry, backends in zip(proxies, names, strict=True)
                        if name in backends
                    ]
                if len(matches) == 1:
                    return matches[0], name
                if matches:
                    choices = tuple(f"@{entry.endpoint.id}/{name}" for entry in matches)
                    raise self.target_choice(event, choices, continuation)
            raise LinkError("unknown_target", "当前会话无法访问该服务器")
        if not entries:
            raise LinkError("no_target", "当前会话未绑定 Minecraft 服务器")
        if len(entries) > 1:
            choices = tuple(f"@{entry.endpoint.id}" for entry in entries)
            raise self.target_choice(event, choices, continuation)
        return entries[0], current

    def target_choice(
        self,
        event: AstrMessageEvent,
        choices: tuple[str, ...],
        continuation: tuple[str, str] | None,
    ) -> LinkError:
        if continuation is None:
            return LinkError("ambiguous_target", "请选择服务器 " + "、".join(choices))
        now = monotonic()
        self.pending_choices = {
            key: value for key, value in self.pending_choices.items() if value[0] > now
        }
        key = (event.unified_msg_origin, event.get_sender_id())
        self.pending_choices[key] = (now + 60, choices, *continuation)
        return LinkError(
            "ambiguous_target",
            "请在 60 秒内回复服务器编号\n"
            + "\n".join(
                f"{index}. {choice}" for index, choice in enumerate(choices, 1)
            ),
        )

    def numbered_choice(self, event: AstrMessageEvent) -> tuple[str, str, str] | None:
        key = (event.unified_msg_origin, event.get_sender_id())
        pending = self.pending_choices.get(key)
        if pending is None:
            return None
        expires, choices, handler, arguments = pending
        if monotonic() >= expires:
            self.pending_choices.pop(key, None)
            return None
        number = event.get_message_str().strip()
        if (
            number.isascii()
            and number.isdecimal()
            and len(number) <= len(str(len(choices)))
        ):
            index = int(number) - 1
            if 0 <= index < len(choices):
                return handler, choices[index], arguments
        return None

    async def query(
        self, entry: ServerEntry, backend: str, operation: str, data: dict | None = None
    ) -> dict:
        if entry.endpoint.role == "velocity" and backend:
            data = {**(data or {}), "target": backend}
        return await self.links[entry.endpoint.id].request(operation, data)

    @staticmethod
    def split_target(arguments: str) -> tuple[str, str]:
        first, _, rest = arguments.strip().partition(" ")
        return (
            (first, rest.strip()) if first.startswith("@") else ("", arguments.strip())
        )

    @staticmethod
    def can_command(event: AstrMessageEvent, entry: ServerEntry) -> bool:
        return entry.command_enabled and event.unified_msg_origin in entry.sessions

    @staticmethod
    def is_command_admin(event: AstrMessageEvent, entry: ServerEntry) -> bool:
        return event.unified_msg_origin in entry.admin_umos or event.is_admin()

    async def execute(
        self,
        event: AstrMessageEvent,
        entry: ServerEntry,
        command: str,
        backend: str = "",
        *,
        source: str = "manual",
    ) -> dict:
        if source == "model":
            if "command" not in self.selected_tools:
                raise LinkError("command_denied", "当前会话未开放模型指令")
        elif not self.can_command(event, entry):
            raise LinkError("command_denied", "当前会话未开启远程指令")
        if not isinstance(command, str) or not command or len(command) > 256:
            raise LinkError("bad_request", "请输入 1 至 256 字符的服务器指令")
        root = command_root(command)
        endpoint = entry.endpoint.id
        if source == "model":
            if not self.model_commands.allows(root, endpoint, backend):
                raise LinkError("command_denied", "此指令不在模型允许执行的范围内")
        elif matches_rule(entry.admin_commands, root, endpoint, backend):
            if not self.is_command_admin(event, entry):
                raise LinkError("admin_required", "此指令仅管理员可执行")
        elif source == "manual" and not entry.commands.allows(root, endpoint, backend):
            raise LinkError("command_denied", "此指令不在当前会话允许执行的范围内")
        try:
            return await self.query(entry, backend, "command.run", {"command": command})
        except LinkError as error:
            if error.code in {"timeout", "disconnected", "command_unknown"}:
                raise LinkError(
                    "command_unknown", "指令结果未知，请先确认游戏服状态。"
                ) from error
            raise

    @staticmethod
    def command_result(data: dict) -> str:
        output = "\n".join(data["output"])
        if data["accepted"]:
            return output or "指令已执行。"
        return f"服务器未接受该指令。\n{output}" if output else "服务器未接受该指令。"

    @staticmethod
    def is_external_message(event: AstrMessageEvent) -> bool:
        return (
            event.get_platform_name() != "minecraft"
            and event.get_sender_id() != event.get_self_id()
        )

    def shortcuts(
        self, event: AstrMessageEvent, text: str | None = None
    ) -> tuple[
        list[tuple[ServerEntry, str, CustomCommand, dict[str, str], bool, bool]],
        list[str],
    ]:
        matches = []
        usages = []
        if not self.is_external_message(event):
            return matches, usages
        target, body = self.split_target(
            event.get_message_str() if text is None else text
        )
        endpoint_name, separator, backend = target.removeprefix("@").partition("/")
        if target:
            try:
                node_id(endpoint_name)
                if separator:
                    node_id(backend)
            except ValueError:
                return matches, usages
        words = body.split()
        if not words:
            return matches, usages
        entries = [
            entry for entry in self.visible(event) if self.can_command(event, entry)
        ]
        direct_entry = bool(
            target
            and not separator
            and any(entry.endpoint.id == endpoint_name for entry in entries)
        )
        for entry in entries:
            endpoint = entry.endpoint.id
            matched_backend = ""
            explicit_target = bool(target)
            shorthand = False
            if target:
                if separator:
                    if endpoint_name != endpoint or entry.endpoint.role != "velocity":
                        continue
                    matched_backend = backend
                elif endpoint_name == endpoint:
                    pass
                elif not direct_entry and entry.endpoint.role == "velocity":
                    matched_backend = endpoint_name
                    shorthand = True
                else:
                    continue
            for action in entry.custom_commands.values():
                if (
                    not action.trigger_tokens
                    or action.trigger_tokens[0].casefold() != words[0].casefold()
                ):
                    continue
                values = action.match(words)
                if values is None:
                    usages.append(f"{target or '@' + endpoint} {action.trigger}")
                else:
                    matches.append(
                        (
                            entry,
                            matched_backend,
                            action,
                            values,
                            explicit_target,
                            shorthand,
                        )
                    )
        return matches, usages

    async def shortcut(self, event: AstrMessageEvent, text: str):
        matches, usages = self.shortcuts(event, text)
        _, body = self.split_target(text)
        if not matches:
            if usages:
                yield event.plain_result("自定义指令用法：\n" + "\n".join(usages))
            return
        shorthand_entries = [
            entry for entry, _, _, _, _, shorthand in matches if shorthand
        ]
        backend_cache: dict[str, list[str]] = {}
        if shorthand_entries:
            unique = list(
                {entry.endpoint.id: entry for entry in shorthand_entries}.values()
            )
            lists = await asyncio.gather(
                *(self.proxy_backends(entry) for entry in unique)
            )
            backend_cache = {
                entry.endpoint.id: names
                for entry, names in zip(unique, lists, strict=True)
            }
            matches = [
                item
                for item in matches
                if not item[5] or item[1] in backend_cache[item[0].endpoint.id]
            ]
            if not matches:
                yield event.plain_result("当前会话无法访问该服务器")
                return

        candidates: list[
            tuple[str, ServerEntry, str, CustomCommand, dict[str, str]]
        ] = []
        try:
            for (
                entry,
                matched_backend,
                custom,
                values,
                explicit_target,
                _,
            ) in matches:
                validated = custom.validate(values)
                endpoint = entry.endpoint.id
                if matched_backend:
                    candidates.append(
                        (
                            f"@{endpoint}/{matched_backend}",
                            entry,
                            matched_backend,
                            custom,
                            validated,
                        )
                    )
                elif custom.target:
                    rule_target = custom.render_target(validated)
                    if entry.endpoint.role == "velocity":
                        if "/" in rule_target:
                            target_ep, _, target_bk = rule_target.partition("/")
                            if target_ep != endpoint:
                                raise LinkError(
                                    "unknown_target", "当前会话无法访问该服务器"
                                )
                            resolved_backend = target_bk
                        elif rule_target == endpoint:
                            resolved_backend = ""
                        else:
                            resolved_backend = rule_target
                        label = (
                            f"@{endpoint}/{resolved_backend}"
                            if resolved_backend
                            else f"@{endpoint}"
                        )
                        candidates.append(
                            (label, entry, resolved_backend, custom, validated)
                        )
                    else:
                        if rule_target != endpoint:
                            raise LinkError(
                                "unknown_target", "当前会话无法访问该服务器"
                            )
                        candidates.append(
                            (f"@{endpoint}", entry, "", custom, validated)
                        )
                elif not explicit_target and entry.endpoint.role == "velocity":
                    backends = backend_cache.get(endpoint)
                    if backends is None:
                        backends = await self.proxy_backends(entry)
                        backend_cache[endpoint] = backends
                    if backends:
                        for backend_name in backends:
                            candidates.append(
                                (
                                    f"@{endpoint}/{backend_name}",
                                    entry,
                                    backend_name,
                                    custom,
                                    validated,
                                )
                            )
                    else:
                        candidates.append(
                            (f"@{endpoint}", entry, "", custom, validated)
                        )
                else:
                    candidates.append((f"@{endpoint}", entry, "", custom, validated))
        except LinkError as error:
            prefix = f"[{matches[0][0].endpoint.id}] " if len(matches) == 1 else ""
            yield event.plain_result(f"{prefix}{error}")
            return

        if len(candidates) > 1:
            choices = tuple(label for label, *_ in candidates)
            yield event.plain_result(
                str(self.target_choice(event, choices, ("shortcut", body)))
            )
            return

        _, entry, backend, custom, validated = candidates[0]
        route = f"{entry.endpoint.id}/{backend}" if backend else entry.endpoint.id
        try:
            command_text = custom.render(validated)
            result = await self.execute(
                event, entry, command_text, backend, source="preset"
            )
            reply = self.command_result(result)
        except LinkError as error:
            reply = str(error)
        yield event.plain_result(f"[{route}] {reply}")

    def forwarding(self, event: AstrMessageEvent) -> Iterator[tuple[ServerEntry, str]]:
        if not self.is_external_message(event):
            return
        text = event.get_message_str().strip()
        for entry in self.visible(event):
            if entry.bridge and entry.prefix and text.startswith(entry.prefix):
                content = text[len(entry.prefix) :].strip()
                if content:
                    yield entry, content

    @filter.custom_filter(ForwardingFilter)
    async def on_message(self, event: AstrMessageEvent):
        if choice := self.numbered_choice(event):
            self.pending_choices.pop(
                (event.unified_msg_origin, event.get_sender_id()), None
            )
            handler, target, arguments = choice
            async for reply in getattr(self, handler)(
                event, f"{target} {arguments}".strip()
            ):
                yield reply
            return
        matches, usages = self.shortcuts(event)
        if matches or usages:
            async for reply in self.shortcut(event, event.get_message_str()):
                yield reply
            return

        mark = False
        for entry, content in self.forwarding(event):
            endpoint = entry.endpoint.id
            try:
                sent = await self.query(
                    entry,
                    "",
                    "chat.send",
                    {
                        "kind": "bridge",
                        "player": "",
                        "text": content[:1500],
                        "platform": event.get_platform_name()[:40],
                        "sender": event.get_sender_name()[:80],
                    },
                )
                mark |= entry.mark_option == "emoji" and sent["delivered"] > 0
            except LinkError as error:
                yield event.plain_result(f"[{endpoint}] {error}")
        if mark:
            await self.mark_forwarded(event)

    @staticmethod
    async def mark_forwarded(event: AstrMessageEvent) -> None:
        try:
            if event.get_platform_name() == "aiocqhttp":
                await event.bot.call_action(
                    "set_msg_emoji_like",
                    message_id=int(event.message_obj.message_id),
                    emoji_id="124",
                )
            elif (
                getattr(type(event), "react", AstrMessageEvent.react)
                is not AstrMessageEvent.react
            ):
                await event.react("OK" if event.get_platform_name() == "lark" else "👌")
        except Exception as error:  # noqa: BLE001 - Reactions are optional platform effects.
            logger.debug(f"Minecraft 消息已转发，表情回应失败：{error}")

    @filter.command_group("mc")
    def mc(self):
        pass

    @mc.command("help")
    async def help(self, event: AstrMessageEvent):
        entries = self.visible(event)
        if not entries:
            yield event.plain_result("当前会话未绑定 Minecraft 服务器。")
            return
        lines = [
            "/mc status [@服务器] · 查看状态",
            "/mc list [@服务器] · 查看在线玩家，默认汇总全部绑定服",
        ]
        if any(entry.endpoint.role != "probe" for entry in entries):
            lines.append("/mc player [@服务器] <玩家> · 查看玩家详情")
        if any(
            entry.endpoint.role in ("standalone", "velocity")
            and self.is_command_admin(event, entry)
            for entry in entries
        ):
            lines.append("/mc logs [@服务器] [行数] [关键词] · 查阅服务器日志")
        for entry in entries:
            if self.can_command(event, entry):
                if (
                    entry.commands.mode == "black"
                    or entry.commands.rules
                    or (entry.admin_commands and self.is_command_admin(event, entry))
                ):
                    lines.append(
                        f"/mc cmd @{entry.endpoint.id} <指令> · 执行控制台指令"
                    )
                for custom in entry.custom_commands.values():
                    if not custom.trigger:
                        continue
                    route = entry.endpoint.id
                    if custom.target and not custom.has_dynamic_target():
                        if "/" in custom.target:
                            route = custom.target
                        elif (
                            entry.endpoint.role == "velocity"
                            and custom.target != entry.endpoint.id
                        ):
                            route = f"{entry.endpoint.id}/{custom.target}"
                    lines.append(f"{custom.trigger} · {route}")
        yield event.plain_result("\n".join(lines))

    def uses_cards(self, event: AstrMessageEvent) -> bool:
        return (
            self.config.get("text2image", True)
            and event.get_platform_name() != "minecraft"
        )

    @staticmethod
    def format_uptime(seconds: int) -> str:
        days, remainder = divmod(seconds, 86400)
        hours, remainder = divmod(remainder, 3600)
        parts = [
            f"{value} {unit}"
            for value, unit in (
                (days, "天"),
                (hours, "小时"),
                (remainder // 60, "分钟"),
            )
            if value
        ]
        return " ".join(parts) or "0 分钟"

    async def display(
        self,
        event: AstrMessageEvent,
        card: dict,
        rows: list[tuple[str, str]],
    ):
        if self.uses_cards(event):
            image = await render_card(card)
            if image is not None:
                return event.chain_result([Image.fromBytes(image)])
        return event.plain_result(
            "\n".join([card["title"], *(f"{label}：{value}" for label, value in rows)])
        )

    @staticmethod
    def format_timestamp(value: str | None) -> str | None:
        if not isinstance(value, str) or not value:
            return None
        return value[:16].replace("T", " ")

    @staticmethod
    def _status_version(node: dict) -> str:
        version = f"{node.get('platform', '')} {node.get('minecraft', '')}".strip()
        if (
            "latency_ms" in node
            and node.get("name")
            and node["name"] != node["server_id"]
        ):
            return f"{node['server_id']} · {version}"
        return version

    def _status_node(
        self,
        node: dict,
        *,
        fallback_icon: str | None = None,
        include_assets: bool = False,
    ) -> dict:
        version = self._status_version(node)
        icon = None
        if include_assets:
            icon = server_icon(node.get("icon"))
            if icon is None and node.get("same_icon"):
                icon = fallback_icon
        memory_pct = node.get("memory_percent")
        memory_mb = node.get("memory_mb")
        if memory_pct is not None:
            memory_text = f"{memory_pct:.1f}%"
        elif memory_mb is not None:
            memory_text = f"{memory_mb} MB"
        else:
            memory_text = None
        return {
            "name": node.get("name") or node["server_id"],
            "server_id": node["server_id"],
            "version": version,
            "latency_ms": node.get("latency_ms"),
            "online": node.get("online", 0),
            "capacity": node.get("capacity"),
            "reachable": bool(node.get("reachable", True)),
            "icon": icon,
            "tps": f"{node['tps']:.2f}" if "tps" in node else None,
            "tps_raw": node.get("tps"),
            "mspt": f"{node['mspt']:.2f}" if "mspt" in node else None,
            "memory": memory_text,
            "uptime": self.format_uptime(node["uptime_seconds"])
            if "uptime_seconds" in node
            else None,
        }

    @staticmethod
    def _format_node_line(node: dict) -> tuple[str, str]:
        parts = [
            f"{node['online']}/{node['capacity']} 人"
            if node["capacity"] is not None
            else f"{node['online']} 人"
        ]
        if node["latency_ms"] is not None:
            if node["name"] != node["server_id"]:
                parts.append(node["server_id"])
            parts.append(f"探针延迟 {node['latency_ms']} ms")
        if node["tps"] is not None:
            parts.append(f"TPS {node['tps']}")
        if node["mspt"] is not None:
            parts.append(f"MSPT {node['mspt']}ms")
        if node["memory"] is not None:
            parts.append(f"内存 {node['memory']}")
        if node["uptime"] is not None:
            parts.append(f"已运行 {node['uptime']}")
        return node["name"], " · ".join(parts)

    @mc.command("status")
    async def status(self, event: AstrMessageEvent, target: str = ""):
        try:
            assets = self.uses_cards(event)
            request = {"include_assets": True} if assets else None
            entries = self.visible(event)
            if not target and len(entries) > 1:
                connected = [
                    entry
                    for entry in entries
                    if isinstance(
                        self.links.get(entry.endpoint.id), (NativeLink, ProbeLink)
                    )
                    or self.links[entry.endpoint.id].ready.is_set()
                ]
                if not connected:
                    raise LinkError("offline", "当前没有已连接的服务器")
                results = await asyncio.gather(
                    *(
                        self.query(entry, "", "server.status", request)
                        for entry in connected
                    ),
                    return_exceptions=True,
                )
                nodes: list[dict] = []
                offline_servers = [
                    entry.endpoint.id for entry in entries if entry not in connected
                ]
                total_online = 0
                total_capacity = 0
                has_capacity = False
                hero_icon = None
                for entry, item in zip(connected, results, strict=True):
                    if isinstance(item, Exception):
                        offline_servers.append(
                            entry.endpoint.label
                            if isinstance(entry.endpoint, ProbeEndpoint)
                            else entry.endpoint.id
                        )
                        continue
                    item_icon = server_icon(item.get("icon")) if assets else None
                    if hero_icon is None and item_icon is not None:
                        hero_icon = item_icon
                    total_online += item.get("online", 0)
                    if item.get("capacity") is not None:
                        total_capacity += item["capacity"]
                        has_capacity = True
                    sub_servers = item.get("servers", [])
                    if sub_servers:
                        for sub in sub_servers:
                            parsed = self._status_node(
                                sub, fallback_icon=item_icon, include_assets=assets
                            )
                            if parsed["reachable"]:
                                nodes.append(parsed)
                            else:
                                offline_servers.append(parsed["server_id"])
                    else:
                        nodes.append(
                            self._status_node(
                                {**item, "server_id": entry.endpoint.id},
                                fallback_icon=item_icon,
                                include_assets=assets,
                            )
                        )
                if not nodes:
                    raise LinkError(
                        "offline", "当前无法连接：" + "、".join(offline_servers)
                    )
                card = {
                    "layout": "status",
                    "title": "服务器总览",
                    "version": f"已连接 {len(nodes)} 台服务器",
                    "online": total_online,
                    "capacity": total_capacity if has_capacity else None,
                    "metrics": [],
                    "icon": hero_icon,
                    "availability": "",
                    "motd": "",
                    "servers": nodes,
                    "offline_servers": offline_servers,
                    "proxy_count": False,
                }
                rows = [
                    (
                        "在线",
                        f"{total_online} / {total_capacity}"
                        if has_capacity
                        else str(total_online),
                    ),
                    *(self._format_node_line(node) for node in nodes),
                ]
                if offline_servers:
                    rows.append(("未连接", "、".join(offline_servers)))
                yield await self.display(event, card, rows)
                return

            entry, backend = await self.select(event, target, ("status", ""))
            data = await self.query(entry, backend, "server.status", request)
            version = self._status_version(data)
            motd = data.get("motd", "")
            if isinstance(entry.endpoint, ProbeEndpoint) and not entry.endpoint.name:
                first, _, rest = motd.strip().partition("\n")
                if " ".join(first.split()) == data["name"]:
                    motd = rest.strip()
            availability = (
                ("可达" if data["reachable"] else "探测不可达")
                if "reachable" in data
                else ""
            )
            if data.get("adapter_error") or data.get("adapter_connected") is False:
                availability = f"{availability} · 后端适配器不可用".strip(" ·")
            capacity = data.get("capacity")
            memory = data.get("memory_percent")
            memory_mb = data.get("memory_mb")
            if memory is not None:
                memory_value = f"{memory:.1f}"
                memory_unit = f"% ({memory_mb} MB)" if memory_mb is not None else "%"
            else:
                memory_value, memory_unit = ("—", "")
            metrics = []
            text_metrics = []
            if "latency_ms" in data:
                latency = str(data["latency_ms"])
                metrics.append(("speed", "延迟", latency, "ms"))
                text_metrics.append(("延迟", latency + " ms"))
            if "uptime_seconds" in data:
                uptime = self.format_uptime(data["uptime_seconds"])
                metrics.extend(
                    [
                        ("memory", "内存", memory_value, memory_unit),
                        ("time", "已运行", uptime, ""),
                    ]
                )
                text_metrics.extend(
                    [("内存", memory_value + memory_unit), ("已运行", uptime)]
                )
            if "tps" in data and "mspt" in data:
                tps, mspt = f"{data['tps']:.2f}", f"{data['mspt']:.2f}"
                label = (
                    "全局区 " if data.get("metrics_scope") == "global_region" else ""
                )
                metrics[:0] = [
                    ("pulse", label + "TPS", tps, ""),
                    ("speed", label + "MSPT", mspt, "ms"),
                ]
                text_metrics.insert(0, (label + "TPS / MSPT", f"{tps} / {mspt}"))
            elif "mspt" in data:
                mspt = f"{data['mspt']:.2f}"
                metrics.insert(0, ("speed", "MSPT", mspt, "ms"))
                text_metrics.insert(0, ("MSPT", f"{mspt} ms"))
            main_icon = server_icon(data.get("icon")) if assets else None
            connected_children = []
            offline_children = []
            for node in data.get("servers", []):
                parsed = self._status_node(
                    node, fallback_icon=main_icon, include_assets=assets
                )
                if parsed["reachable"]:
                    connected_children.append(parsed)
                else:
                    offline_children.append(parsed["server_id"])
            card = {
                "layout": "status",
                "title": data["name"],
                "version": version,
                "online": data["online"],
                "capacity": capacity,
                "metrics": metrics,
                "icon": main_icon,
                "availability": availability,
                "motd": motd,
                "servers": connected_children,
                "offline_servers": offline_children,
                "proxy_count": bool(backend) and data.get("source") != "adapter",
            }
            count = (
                str(data["online"])
                if card["proxy_count"] or capacity is None
                else f"{data['online']} / {capacity}"
            )
            rows = [
                ("版本", version),
                ("代理在线" if card["proxy_count"] else "在线", count),
                *text_metrics,
            ]
            if availability:
                rows.append(("探测", availability))
            if "proxy_online" in data:
                rows.append(("代理在线", str(data["proxy_online"])))
            if motd:
                rows.append(("MOTD", motd))
            if data.get("reported_online") is not None and capacity is not None:
                rows.append(("子服报告", f"{data['reported_online']} / {capacity}"))
                card["reported_players"] = f"{data['reported_online']} / {capacity}"
            rows.extend(self._format_node_line(node) for node in connected_children)
            if offline_children:
                rows.append(("未连接", "、".join(offline_children)))
            yield await self.display(event, card, rows)
        except LinkError as error:
            yield event.plain_result(str(error))

    async def _roster_section(
        self, entry: ServerEntry, backend: str, assets: bool
    ) -> tuple[dict, list[tuple[str, str]]]:
        data = await self.query(
            entry,
            backend,
            "player.list",
            {"include_ping": True, "include_assets": assets},
        )
        players = data["players"][:30]
        avatars = (
            await self.avatars.avatars([player.get("skin") for player in players])
            if assets
            else [None] * len(players)
        )
        roster = [
            {
                "name": player["name"],
                "avatar": avatar,
                "server": player.get("server", "") if not backend else "",
                "ping": f"{player['ping']} ms"
                if player.get("ping") is not None
                else None,
            }
            for player, avatar in zip(players, avatars, strict=True)
        ]
        remaining = max(0, data["total"] - len(roster))
        notice = ""
        if data.get("source") == "ping" and len(data["players"]) < data["total"]:
            notice = (
                f"仅展示服务器公开的 {len(roster)} 名玩家"
                if data["players"]
                else "服务器未公开玩家名单"
            )
        grouped_map: dict[str, list[dict]] = {}
        if not backend and any(item["server"] for item in roster):
            for item in roster:
                key = item["server"] or "未分配"
                grouped_map.setdefault(key, []).append(item)
        groups = [
            {"server": name, "players": members}
            for name, members in sorted(grouped_map.items())
        ]
        title = f"{entry.endpoint.id}/{backend}" if backend else entry.endpoint.id
        card = {
            "layout": "roster",
            "title": title,
            "online": data["total"],
            "players": roster,
            "groups": groups,
            "remaining": remaining,
            "notice": notice,
        }
        if entry.endpoint.role == "probe" and data["name"] != entry.endpoint.id:
            card.update(
                title=f"{data['name']} · {title}", name=data["name"], address=title
            )
        rows = []
        if groups:
            for group in groups:
                members = [
                    f"{p['name']}（{p['ping']}）" if p["ping"] else p["name"]
                    for p in group["players"]
                ]
                rows.append(
                    (
                        f"{group['server']}（{len(group['players'])} 人）",
                        "、".join(members),
                    )
                )
            if remaining:
                rows.append(("其他", f"另有 {remaining} 人"))
        else:
            names = [
                f"{p['name']}（{p['ping']}）" if p["ping"] else p["name"]
                for p in roster
            ]
            if remaining:
                names.append(notice or f"另有 {remaining} 人")
            rows.append(("玩家", "、".join(names) or "暂无"))
        return card, rows

    @mc.command("list")
    async def players(self, event: AstrMessageEvent, target: str = ""):
        try:
            assets = self.uses_cards(event)
            entries = self.visible(event)
            if target or len(entries) <= 1:
                entry, backend = await self.select(event, target, ("players", ""))
                card, rows = await self._roster_section(entry, backend, assets)
                rows.insert(0, ("在线", str(card["online"])))
                yield await self.display(event, card, rows)
                return

            results = await asyncio.gather(
                *(self._roster_section(entry, "", assets) for entry in entries),
                return_exceptions=True,
            )
            sections = []
            offline = []
            rows = []
            for entry, result in zip(entries, results, strict=True):
                if isinstance(result, Exception):
                    endpoint = entry.endpoint
                    offline.append(
                        endpoint.label
                        if isinstance(endpoint, ProbeEndpoint)
                        else endpoint.id
                    )
                    if not isinstance(result, LinkError):
                        logger.warning(
                            f"Minecraft {endpoint.id} 玩家名单查询失败：{result}"
                        )
                    continue
                section, details = result
                sections.append(section)
                rows.append((section["title"], f"{section['online']} 人"))
                rows.extend(details)

            if not sections:
                raise LinkError("offline", "无法获取玩家名单：" + "、".join(offline))
            total = sum(section["online"] for section in sections)
            rows.insert(0, ("在线合计", f"{total} 人"))
            if offline:
                rows.append(("查询失败", "、".join(offline)))
            card = {
                "layout": "roster",
                "title": f"服务器总览 · 已查询 {len(sections)}/{len(entries)} 台",
                "online": total,
                "sections": sections,
                "offline_servers": offline,
            }
            yield await self.display(event, card, rows)
        except LinkError as error:
            yield event.plain_result(str(error))

    @mc.command("player")
    async def player(self, event: AstrMessageEvent, arguments=GreedyStr):
        try:
            target, name = self.split_target(arguments)
            if not name:
                raise LinkError(
                    "bad_request", "用法：/mc player [@服务器] <玩家名称或 UUID>"
                )
            entry, backend = await self.select(event, target, ("player", name))
            request: dict[str, str | bool] = {"player": name}
            assets = self.uses_cards(event)
            if assets:
                request["include_assets"] = True
            data = await self.query(entry, backend, "player.detail", request)
            coordinates = [f"{value:.1f}" for value in data.get("position", [])]
            health_raw = data.get("health")
            health = (
                f"{health_raw:.1f}" if isinstance(health_raw, (int, float)) else None
            )
            max_health = data.get("max_health")
            food_level = data.get("food_level")
            level = data.get("level")
            exp_raw = data.get("exp")
            exp_percent = (
                round(exp_raw * 100) if isinstance(exp_raw, (int, float)) else None
            )
            play_time = (
                self.format_uptime(int(data["play_time_seconds"]))
                if "play_time_seconds" in data
                else None
            )
            first_played = self.format_timestamp(data.get("first_played"))
            last_seen = self.format_timestamp(data.get("last_seen"))
            mode = data.get("game_mode")
            offline = bool(data.get("offline"))
            is_op = bool(data.get("is_op"))
            server = entry.endpoint.id
            if data.get("server"):
                server += f"/{data['server']}"
            avatar = (
                (await self.avatars.avatars([data.get("skin")]))[0] if assets else None
            )
            card = {
                "layout": "player",
                "title": data["name"],
                "offline": offline,
                "is_op": is_op,
                "uuid": data.get("uuid"),
                "server": server,
                "world": data.get("world"),
                "biome": data.get("biome"),
                "mode": mode,
                "health": health,
                "health_raw": health_raw,
                "max_health": max_health,
                "food_level": food_level,
                "level": level,
                "exp_percent": exp_percent,
                "play_time": play_time,
                "first_played": first_played,
                "last_seen": last_seen,
                "ping": str(data["ping"]) if "ping" in data else None,
                "coordinates": coordinates,
                "avatar": avatar,
            }
            health_text = (
                f"{health} / {max_health:.1f}"
                if health is not None and isinstance(max_health, (int, float))
                else health
            )
            level_text = (
                f"Lv.{level} ({exp_percent}%)"
                if level is not None and exp_percent is not None
                else (f"Lv.{level}" if level is not None else None)
            )
            rows = [
                ("状态", "离线" if offline else "在线"),
                ("服务器", server),
                ("UUID", data.get("uuid")),
                ("OP 权限", "是" if is_op else None),
                ("世界", card["world"]),
                ("生物群系", card["biome"]),
                ("模式", mode),
                ("生命值", health_text),
                ("饥饿值", f"{food_level} / 20" if food_level is not None else None),
                ("经验等级", level_text),
                ("延迟", f"{data['ping']} ms" if "ping" in data else None),
                ("累计游玩", play_time),
                ("坐标", " / ".join(coordinates) or None),
                ("首次加入（UTC）", first_played),
                ("最后在线（UTC）", last_seen),
            ]
            rows = [(label, value) for label, value in rows if value is not None]
            yield await self.display(event, card, rows)
        except LinkError as error:
            yield event.plain_result(str(error))

    @mc.command("cmd")
    async def command(self, event: AstrMessageEvent, arguments=GreedyStr):
        try:
            target, command = self.split_target(arguments)
            entry, backend = await self.select(event, target, ("command", command))
            output = await self.execute(event, entry, command, backend)
            yield event.plain_result(self.command_result(output))
        except LinkError as error:
            yield event.plain_result(str(error))

    @mc.command("logs")
    async def logs(self, event: AstrMessageEvent, arguments: GreedyStr = ""):
        try:
            target, remainder = self.split_target(arguments)
            count, _, keyword = remainder.partition(" ")
            if count and (
                not count.isascii()
                or not count.isdecimal()
                or len(count) > 3
                or not 1 <= int(count) <= 100
            ):
                raise LinkError(
                    "bad_request", "用法：/mc logs [@服务器] [1～100 行] [关键词]"
                )
            entry, backend = await self.select(event, target, ("logs", remainder))
            if not self.is_command_admin(event, entry):
                raise LinkError("admin_required", "日志仅管理员可查")
            data = await self.query(
                entry,
                backend,
                "log.query",
                {"tail_lines": int(count or 20), "keyword": keyword[:128]},
            )
            yield event.plain_result("\n".join(data["lines"]) or "没有匹配的日志。")
        except LinkError as error:
            yield event.plain_result(str(error))

    async def query_tool(
        self,
        event: AstrMessageEvent,
        target: str,
        operation: str,
        data: dict | None = None,
    ) -> str:
        try:
            entry, backend = await self.select(event, target)
            return json.dumps(
                await self.query(entry, backend, operation, data),
                ensure_ascii=False,
            )
        except LinkError as error:
            return json.dumps(
                {"error": error.code, "message": str(error)}, ensure_ascii=False
            )

    async def targets_tool(self, event: AstrMessageEvent) -> str:
        entries = self.visible(event)
        game = event.get_platform_name() == "minecraft"

        async def describe(entry):
            endpoint = entry.endpoint.id
            backends = []
            if entry.endpoint.role == "velocity":
                if game:
                    _, current = await self.select(event, "")
                    backends = (
                        [current] if current else await self.proxy_backends(entry)
                    )
                else:
                    backends = await self.proxy_backends(entry)
            link = self.links[endpoint]
            return {
                "target": endpoint,
                "role": entry.endpoint.role,
                "connected": link.connected
                if isinstance(link, ProbeLink)
                else link.ready.is_set(),
                "backends": [f"{endpoint}/{backend}" for backend in backends],
            }

        targets = await asyncio.gather(*(describe(entry) for entry in entries))
        return json.dumps({"targets": targets}, ensure_ascii=False)

    async def status_tool(self, event: AstrMessageEvent, target: str = "") -> str:
        return await self.query_tool(event, target, "server.status")

    async def players_tool(
        self, event: AstrMessageEvent, target: str = "", with_latency: bool = False
    ) -> str:
        data = {"include_ping": True} if with_latency else None
        return await self.query_tool(event, target, "player.list", data)

    async def player_tool(
        self, event: AstrMessageEvent, target: str = "", player: str = ""
    ) -> str:
        return await self.query_tool(event, target, "player.detail", {"player": player})

    async def command_tool(
        self,
        event: AstrMessageEvent,
        command: str,
        target: str = "",
    ) -> str:
        try:
            entry, backend = await self.select(event, target)
            return json.dumps(
                await self.execute(event, entry, command, backend, source="model"),
                ensure_ascii=False,
            )
        except LinkError as error:
            return json.dumps(
                {"error": error.code, "message": str(error)}, ensure_ascii=False
            )
