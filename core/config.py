"""Parse the user-authored server template list."""

from dataclasses import dataclass
from string import Formatter

from .actions import CommandList, CustomCommand, command_root, matches_rule, parse_rules
from .link import Endpoint, LinkError, endpoint_url, node_id
from .native_link import NativeEndpoint, ProbeEndpoint

DEFAULT_CHAT_FORMAT = "[{server}] {player}：{message}"
CHAT_FIELDS = {
    "server",
    "server_id",
    "backend",
    "player",
    "player_name",
    "player_id",
    "uuid",
    "message",
}


def object_section(data: dict, name: str) -> dict:
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise TypeError(f"{name} must be an object")
    return value


def identifiers(data: dict, name: str) -> frozenset[str]:
    result = data.get(name, [])
    if not isinstance(result, list) or any(
        not isinstance(item, str) or not item.strip() for item in result
    ):
        raise ValueError(f"{name} must be a list of strings")
    return frozenset(item.strip() for item in result)


def flag(data: dict, name: str, default: bool = False) -> bool:
    value = data.get(name, default)
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a boolean")
    return value


@dataclass(frozen=True)
class ServerEntry:
    endpoint: Endpoint | NativeEndpoint | ProbeEndpoint
    sessions: frozenset[str]
    prefix: str
    bridge: bool
    player_events: bool
    ai: bool
    chat_format: str
    mark_option: str
    command_enabled: bool
    commands: CommandList
    admin_commands: frozenset[tuple[str, str]]
    admin_umos: frozenset[str]
    custom_commands: dict[str, CustomCommand]

    @classmethod
    def parse(cls, row: dict) -> "ServerEntry":
        role = row.get("__template_key")
        if role == "probe":
            sessions = identifiers(row, "target_sessions")
            if not sessions:
                raise ValueError("请为服务器探针绑定至少一个会话")
            return cls(
                endpoint=ProbeEndpoint.parse(row.get("address"), row.get("name", "")),
                sessions=sessions,
                prefix="",
                bridge=False,
                player_events=False,
                ai=False,
                chat_format=DEFAULT_CHAT_FORMAT,
                mark_option="none",
                command_enabled=False,
                commands=CommandList.parse({}, "cmd"),
                admin_commands=frozenset(),
                admin_umos=frozenset(),
                custom_commands={},
            )
        server = object_section(row, "server")
        message = object_section(row, "message")
        commands = object_section(row, "cmd")
        if role == "native":
            endpoint = NativeEndpoint.parse(server)
        elif role in ("standalone", "velocity"):
            pair_id, pair_code = (
                server.get("pairing_id", ""),
                server.get("pairing_code", ""),
            )
            if (
                not isinstance(pair_id, str)
                or not isinstance(pair_code, str)
                or bool(pair_id) != bool(pair_code)
            ):
                raise ValueError(
                    "server.pairing_id 和 server.pairing_code 必须一起填写"
                )
            endpoint = Endpoint(
                node_id(server.get("server_id", "")),
                role,
                endpoint_url(server.get("url", "")),
                pair_id,
                pair_code,
            )
        else:
            raise ValueError("请选择独立服、Velocity 群组服、服务器探针或原生直连模板")
        prefix = message.get("auto_forward_prefix", "*")
        if not isinstance(prefix, str):
            raise TypeError("message.auto_forward_prefix must be text")
        chat_format = message.get("forward_chat_format", DEFAULT_CHAT_FORMAT)
        try:
            if (
                not isinstance(chat_format, str)
                or not chat_format.strip()
                or any(
                    field is not None
                    and (field not in CHAT_FIELDS or spec or conversion)
                    for _, field, spec, conversion in Formatter().parse(chat_format)
                )
            ):
                raise ValueError("unsupported format")
        except ValueError as error:
            raise ValueError(
                "message.forward_chat_format 含无效的消息占位符"
            ) from error
        mark_option = message.get("mark_option", "emoji")
        if mark_option not in ("emoji", "none"):
            raise ValueError("message.mark_option 只接受 emoji 或 none")
        rules = CommandList.parse(commands, "cmd")
        admin_commands = parse_rules(
            commands.get("admin_commands", []), "cmd.admin_commands"
        )
        custom_list = commands.get("custom_commands", [])
        if not isinstance(custom_list, list):
            raise TypeError("cmd.custom_commands must be a list")
        custom_commands = {}
        triggers = set()
        for item in custom_list:
            if not isinstance(item, str):
                raise TypeError("cmd.custom_commands must contain strings")
            command = CustomCommand.parse(item)
            try:
                root = command_root(command.command)
            except LinkError as error:
                raise ValueError(f"自定义指令 {command.id} 的指令名无效") from error
            conflict_endpoint, conflict_backend = "", ""
            if command.target and not command.has_dynamic_target():
                if "/" in command.target:
                    conflict_endpoint, _, conflict_backend = command.target.partition(
                        "/"
                    )
                elif role == "velocity" and command.target != endpoint.id:
                    conflict_endpoint, conflict_backend = endpoint.id, command.target
                else:
                    conflict_endpoint = command.target
            elif role != "velocity":
                conflict_endpoint = endpoint.id
            if matches_rule(admin_commands, root, conflict_endpoint, conflict_backend):
                raise ValueError(f"自定义指令 {command.id} 与 cmd.admin_commands 冲突")
            if command.id in custom_commands or command.trigger.casefold() in triggers:
                raise ValueError(f"cmd.custom_commands 含重复的触发词：{command.id}")
            custom_commands[command.id] = command
            triggers.add(command.trigger.casefold())
        return cls(
            endpoint,
            identifiers(message, "target_sessions"),
            prefix,
            flag(message, "forward_chat_to_game")
            if role == "native"
            else flag(message, "forward_chat_to_astrbot", True),
            flag(message, "forward_join_leave_to_astrbot"),
            role != "native" and flag(row, "enable_ai_chat", True),
            chat_format,
            mark_option,
            flag(commands, "enabled"),
            rules,
            admin_commands,
            identifiers(commands, "admin_umos"),
            custom_commands,
        )
