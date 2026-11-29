"""Validated Minecraft command lists and shortcuts."""

import re
from dataclasses import dataclass

from .link import LinkError, node_id

PLAYER_NAME = re.compile(r"[A-Za-z0-9_.]{1,32}\Z")
_FIELD = re.compile(
    r"\{([A-Za-z_][A-Za-z0-9_]{0,31})\}|<&([A-Za-z_][A-Za-z0-9_]{0,31})&>"
)
_TOKEN = re.compile(r"[-A-Za-z0-9_.:+~^/]{1,64}\Z")
_COMMAND_ROOT = re.compile(r"[a-z0-9_.-]+(?::[a-z0-9_.-]+)?\Z")
_SCOPED_RULE = re.compile(r"([A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)?)(?::|\s+)(.+)\Z")


def command_root(command: str) -> str:
    root = command.strip().removeprefix("/").partition(" ")[0].lower()
    if not _COMMAND_ROOT.fullmatch(root) or any(
        ord(char) < 32 or 127 <= ord(char) <= 159 for char in command
    ):
        raise LinkError("bad_request", "请输入有效的单行 Minecraft 指令")
    return root


def parse_target_spec(value: str) -> str:
    """Validate a server target like ``survival`` or ``Velocity/survival``.

    Args:
        value: Raw server or ``proxy/backend`` target without leading ``@``.

    Returns:
        Normalized target specification.

    Raises:
        ValueError: If any segment is not a valid node ID.
    """
    left, sep, right = value.partition("/")
    if not sep:
        return node_id(left)
    return f"{node_id(left)}/{node_id(right)}"


def matches_rule(
    rules: frozenset[tuple[str, str]],
    root: str,
    endpoint: str = "",
    backend: str = "",
) -> bool:
    """Check whether a command root on a server target matches any rule.

    Args:
        rules: Parsed ``(scope, command_root)`` rules where an empty scope
            matches every server.
        root: Normalized command root being executed.
        endpoint: Top-level configured server/proxy ID.
        backend: Optional Velocity backend server ID.

    Returns:
        True if at least one rule matches both command root and server scope.
    """
    short = root.partition(":")[2]
    for scope, rule_root in rules:
        if rule_root != root and (not short or rule_root != short):
            continue
        if not scope:
            return True
        if "/" in scope:
            if backend and scope == f"{endpoint}/{backend}":
                return True
        elif scope == (backend or endpoint):
            return True
    return False


@dataclass(frozen=True)
class CommandList:
    mode: str
    rules: frozenset[tuple[str, str]]

    @classmethod
    def parse(cls, section: dict, path: str) -> "CommandList":
        mode = section.get("cmd_white_black_list", "white")
        if mode not in ("white", "black"):
            raise ValueError(f"{path}.cmd_white_black_list 只接受 white 或 black")
        return cls(mode, parse_rules(section.get("cmd_list", []), f"{path}.cmd_list"))

    def allows(self, root: str, endpoint: str = "", backend: str = "") -> bool:
        listed = matches_rule(self.rules, root, endpoint, backend)
        return listed if self.mode == "white" else not listed


def parse_rules(values: object, path: str) -> frozenset[tuple[str, str]]:
    """Parse command allow/deny/admin rules with optional ``@server:`` scope.

    Args:
        values: Configured list of command rules, e.g. ``["list", "@survival:tp"]``.
        path: Config path prefix used in validation error messages.

    Returns:
        Frozen set of ``(scope, root)`` tuples.

    Raises:
        TypeError: If ``values`` is not a list.
        ValueError: If any entry has an invalid target scope or command name.
    """
    if not isinstance(values, list):
        raise TypeError(f"{path} 必须为指令名列表")
    rules: set[tuple[str, str]] = set()
    for value in values:
        text = value.strip() if isinstance(value, str) else ""
        scope = ""
        if text.startswith("@"):
            match = _SCOPED_RULE.fullmatch(text[1:])
            if match is None:
                raise ValueError(
                    f"{path} 格式无效，请填写指令名或 @服务器:指令，例如 list、@survival:tp"
                )
            try:
                scope = parse_target_spec(match[1])
            except ValueError as error:
                raise ValueError(f"{path} 中的服务器 ID 无效：{match[1]}") from error
            root = match[2].strip().removeprefix("/").lower()
        else:
            root = text.removeprefix("/").lower()
        if not _COMMAND_ROOT.fullmatch(root):
            raise ValueError(
                f"{path} 只接受指令名或 @服务器:指令，例如 list、minecraft:time、@survival:tp"
            )
        rules.add((scope, root))
    return frozenset(rules)


def field_name(field: re.Match[str]) -> str:
    return field[1] or field[2]


@dataclass(frozen=True)
class CustomCommand:
    id: str
    trigger: str
    command: str
    parameters: tuple[str, ...]
    trigger_tokens: tuple[str, ...]
    target: str = ""

    @classmethod
    def parse(cls, row: str) -> "CustomCommand":
        if not isinstance(row, str):
            raise TypeError("自定义指令映射必须是文本")
        trigger, sep, rhs = row.partition("<<>>")
        tokens = trigger.split()
        if (
            not sep
            or not tokens
            or _FIELD.search(tokens[0])
            or tokens[0].startswith("@")
        ):
            raise ValueError("自定义指令请使用 触发词 <&参数&><<>>[@目标服] 服务端指令")
        rhs = rhs.strip()
        target = ""
        key = tokens[0].casefold()
        if rhs.startswith("@"):
            target_token, _, rest = rhs.partition(" ")
            target = target_token.removeprefix("@")
            rhs = rest.strip()
            if not target:
                raise ValueError(f"自定义指令 {key} 的目标服务器不能为空")
            probe = _FIELD.sub("x", target)
            try:
                parse_target_spec(probe)
            except ValueError as error:
                raise ValueError(
                    f"自定义指令 {key} 的目标服务器格式无效：{target_token}"
                ) from error
        if not rhs:
            raise ValueError("自定义指令缺少服务端指令")
        try:
            command_root(rhs)
        except LinkError as error:
            raise ValueError(
                f"自定义指令 {key} 需要固定的指令名和单行指令模板"
            ) from error
        command = rhs.removeprefix("/")
        parameters: list[str] = []
        for index, token in enumerate(tokens):
            if _FIELD.search(token):
                field = _FIELD.fullmatch(token)
                if index == 0 or field is None:
                    raise ValueError(f"自定义指令 {key} 的触发词参数须用空格分隔")
                name = field_name(field)
                if name in parameters:
                    raise ValueError(f"自定义指令 {key} 含重复的参数名：{name}")
                parameters.append(name)
        if len(parameters) > 8:
            raise ValueError(f"自定义指令 {key} 最多可配置 8 个参数")
        fields = {field_name(field) for field in _FIELD.finditer(target)} | {
            field_name(field) for field in _FIELD.finditer(command)
        }
        if fields != set(parameters):
            raise ValueError(f"自定义指令 {key} 的占位符与触发词参数不一致")
        return cls(
            key,
            " ".join(tokens),
            command,
            tuple(parameters),
            tuple(tokens),
            target,
        )

    def has_dynamic_target(self) -> bool:
        return bool(self.target and _FIELD.search(self.target))

    def match(self, words: list[str]) -> dict[str, str] | None:
        if not self.trigger_tokens or len(words) != len(self.trigger_tokens):
            return None
        values = {}
        for expected, value in zip(self.trigger_tokens, words, strict=True):
            field = _FIELD.fullmatch(expected)
            if field is not None:
                values[field_name(field)] = value
            elif expected.casefold() != value.casefold():
                return None
        return values

    def validate(self, values: dict[str, str]) -> dict[str, str]:
        if set(values) != set(self.parameters):
            requested = "、".join(self.parameters) or "无"
            raise LinkError(
                "invalid_parameters", f"请提供且仅提供声明的参数：{requested}"
            )
        validated = {}
        for name in self.parameters:
            value = values[name]
            if not isinstance(value, str) or not _TOKEN.fullmatch(value):
                raise LinkError(
                    "invalid_parameters",
                    f"{name} 需要一个参数，可填玩家名、坐标或资源 ID",
                )
            validated[name] = value
        return validated

    def render_target(self, values: dict[str, str]) -> str:
        if not self.target:
            return ""
        rendered = _FIELD.sub(lambda field: values[field_name(field)], self.target)
        try:
            return parse_target_spec(rendered)
        except ValueError as error:
            raise LinkError("invalid_parameters", "目标服务器 ID 格式无效") from error

    def render(self, values: dict[str, str]) -> str:
        return _FIELD.sub(lambda field: values[field_name(field)], self.command)
