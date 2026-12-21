# AstrBot Minecraft 适配器

连接 Minecraft 服务器与 AstrBot 的官方适配插件（v3），支持 **Paper / Folia / Fabric 独立服**、**Velocity 群组服**以及免装插件的**原生直连（Ping / Query / RCON）**。

![:name](https://count.getloli.com/@astrbot_plugin_minecraft_adapter?name=astrbot_plugin_minecraft_adapter&theme=minecraft&padding=6&offset=0&align=top&scale=1&pixelated=1&darkmode=auto)

## 核心特性

- **跨平台双向互通**：支持群聊与 MC 公屏双向转发（默认 `*` 前缀）、进退服与 Velocity 换服通知，消息送达后可自动给原消息贴表情回应。
- **Typst 查询卡片**：`/mc status`（汇总多服状态、真实 `server-icon.png` 图标、TPS/MSPT、内存、运行时间）、`/mc list`（按子服分组、玩家皮肤头像与延迟）、`/mc player`（在线/离线状态、OP 徽章、生命/饥饿/经验进度条、世界/生物群系/坐标/游玩时长等）。关闭 `text2image` 或在游戏内查询时自动回退纯文本。
- **游戏内 AI 聊天**：内建 `minecraft` 消息平台适配器。公屏聊天全量接入 AstrBot 群聊会话（像 OneBot 群聊一样支持 MC 侧触发词与 AstrBot 触发词，AI 可感知公屏上下文）；游戏内 `/ai <消息>` 走独立私聊会话。
- **受控远程指令与分服权限**：支持普通指令名单、管理员指令名单与 LLM 模型工具指令名单，三者均支持 `@服务器:指令` / `@代理/子服:指令` 精细分服授权。
- **自定义快捷指令**：把群聊里的简短消息直接映射为预设 MC 指令，支持写死默认目标服、目标服作为参数，以及缺目标服时弹出 60 秒编号选择。
- **原生直连与安全协议**：适配器模式采用 Ed25519 + X25519 + AES-256-GCM 加密通道；也支持对未装插件的纯净服通过 Ping / UDP Query / RCON 接入。

## 环境要求

- **AstrBot**：`>= 4.30.0`
- **Python 依赖**（见 `requirements.txt`）：`aiohttp>=3.11`、`cryptography>=44.0.3`、`mcstatus>=15.0,<16`、`Pillow`、`typst>=0.13`
- **服务端插件**（使用适配器模式时）：[AstrBotAdapter v3.0.0+](https://github.com/Railgun19457/AstrBotAdapter)

## 快速开始

### 1. 连接服务器（适配器模式）

1. 在服务端安装并启动 [AstrBotAdapter](https://github.com/Railgun19457/AstrBotAdapter)，在 MC 控制台运行：
   ```text
   astrbot pair create astrbot astrbot-main
   ```
   （`astrbot-main` 需与插件配置中的 `client_id` 一致。）
2. 打开 AstrBot 插件配置，在 **MC 服务器列表** 中新增 **独立服（Paper / Folia / Fabric）** 或 **Velocity 群组服** 模板：
   - 填写与服务端一致的 `server_id`、WebSocket 地址（默认 `ws://127.0.0.1:8765/astrbot`，支持 `ws://` 与 `wss://`）以及配对 ID 与配对码。
   - 在 `message.target_sessions` 中填入要绑定的群聊/私聊 UMO（如 `onebot:GroupMessage:123456`）。
3. 保存后插件将自动完成配对并清理配置中的一次性配对字段。可在绑定会话发送 `/mc help` 检查可用指令。

### 2. 启用游戏内 AI 聊天

1. 确保服务器条目中开启了 `enable_ai_chat`（默认开启）。
2. 在 AstrBot 的 **消息平台管理** 中新增并启用一个 **Minecraft** 平台（`type: minecraft`），为其配置对话模型。
3. 玩家在游戏公屏发言会同步进入 AstrBot 群聊会话（使用服务端配置的 `ai.group_triggers` 默认 `@`，或直接说 AstrBot 唤醒词均可触发）；使用 `/ai <问题>` 可发起独立私聊。

### 3. 原生直连模式（无需服务端插件）

在 **MC 服务器列表** 中选择 **原生直连（Ping / Query / RCON）** 模板：

- 仅填主机和游戏端口（TCP）即可查询版本、MOTD、人数与服务器图标。
- 在服务端 `server.properties` 开启 `enable-query=true` 并填写相同 `query_port`（UDP），可获取在线玩家名单。
- 开启 `enable-rcon=true` 并填写 `rcon_port` 与 `rcon_password`（建议仅在私网或环回地址使用），可启用远程指令、模型指令与群聊转游戏（通过 `tellraw`）；进退服通知会每约 20 秒轮询一次名单。
- 游戏内公屏上报、游戏内 AI 与服务端日志查询需使用适配器模式。

### 4. 服务器探针（Java 版，只读）

在 **MC 服务器列表 → 添加条目 → 服务器探针（Java 版）** 中填写服务器地址和至少一个绑定会话 UMO（例如 `onebot:GroupMessage:123456`）。地址可以是域名、IP 或带端口的地址。省略端口时尝试 SRV，未找到记录时默认使用 25565。多个会话可共用同一条目。

- `/mc status` 在同一张卡片中汇总会话绑定的适配器服和探针服。可选填**服务器名称**。留空时使用 MOTD 的首个非空行，没有 MOTD 时显示地址。使用 `/mc status play.example.com:25565` 单独查询，地址与配置保持一致。
- `/mc list play.example.com:25565` 显示在线人数和服务器公开的玩家样本。服务器可以隐藏或自定义名单，名单不一定完整。
- 探针仅按需发起 Java 版状态查询，状态和名单共用 10 秒缓存。连接失败也缓存 10 秒。无需配对、Query 或 RCON，不提供消息转发、远程指令、玩家详情或上下线通知。

## 常用指令与交互

| 指令 / 消息 | 说明 |
| --- | --- |
| `/mc help` | 查看当前会话绑定的服务器、可用指令及已配置的自定义快捷指令 |
| `/mc status [@服务器]` | 查看服务器状态卡片（Velocity 下汇总代理与全部子服的图标、TPS、MSPT、内存等） |
| `/mc list [@服务器]` | 默认汇总当前会话绑定的所有服务器，Velocity 内按子服分组。每服最多展示 30 名玩家，查询失败的服务器单独列出，不计入合计。指定目标可只查一服。 |
| `/mc player [@服务器] <玩家>` | 查看在线玩家详情或服务端保存的离线快照（Velocity 查询离线玩家需指定子服） |
| `/mc cmd [@服务器] <指令>` | 在控制台执行指令（需开启 `cmd.enabled` 并通过名单检查） |
| `/mc logs [@服务器] [行数] [关键词]` | 管理员查看服务端近期日志（1–100 行，默认 20 行；需服务端开启 `features.log_query`） |
| `*消息` | 将平台消息转发至绑定游戏服（前缀由 `message.auto_forward_prefix` 控制） |

- **多服与子服定位**：支持 `@代理ID`（如 `@Velocity`）、`@代理/子服`（如 `@Velocity/survival`），当子服名在当前会话绑定的入口中唯一时可简写为 `@survival`。若存在多个候选目标，插件会弹出 **60 秒编号菜单**，直接回复数字即可执行。
- **游戏聊天转发格式**：`message.forward_chat_format` 支持 `{player}`、`{player_id}` / `{uuid}`、`{server}`（独立服 ID 或 `代理/子服`）、`{server_id}`、`{backend}`、`{message}`。
- **转发提醒**：`message.mark_option` 设为 `emoji` 时，消息被至少一名在线玩家收到后会给原消息贴表情（需平台支持）；设为 `none` 关闭。

## 远程指令、分服权限与模型工具

远程指令默认关闭，模型工具默认不注册。所有指令均限于当前会话可访问的服务器，且最终仍须经过服务端自身的白名单检查。

- **普通指令**：开启条目内的 `cmd.enabled` 后，绑定会话成员可通过 `/mc cmd` 执行符合 `cmd.cmd_white_black_list`（白/黑名单）与 `cmd.cmd_list` 策略的指令。白名单为空表示禁止全部指令；黑名单为空表示交由服务端白名单决定。
- **管理指令**：在 `cmd.admin_commands` 配置，优先级高于普通名单。AstrBot 管理员自动拥有权限，也可在 `cmd.admin_umos` 额外授权指定私聊或群聊 UMO（填群聊 UMO 将授权该群所有成员）。
- **模型工具**：在根级 `llm_tools.enabled_tools` 勾选需要暴露给 LLM 的工具（`targets` / `status` / `player` / `command`）。模型执行指令独立遵循 `llm_tools.cmd_white_black_list` 与 `llm_tools.cmd_list`，不会借用触发玩家的管理员身份。

### 指令名单的分服限定格式

上述三个名单（`cmd.cmd_list`、`cmd.admin_commands`、`llm_tools.cmd_list`）均支持用 `@` 前缀按目标服务器精细授权（使用 `@` 以区别于 Minecraft 原生 `minecraft:time` 命名空间）：

| 写法 | 生效范围 |
| --- | --- |
| `list`、`minecraft:time` | 不加目标前缀，对所有服务器及全部子服生效 |
| `@survival:tp` | 仅对 `survival` 生效（独立服 `survival` 或 Velocity 下的 `survival` 子服） |
| `@Velocity/survival:give` | 仅对 `Velocity` 代理下的 `survival` 子服生效 |
| `@Velocity:glist` | 仅对 `Velocity` 代理本身生效，不包含其下子服 |

> 同样支持空格分隔写法（如 `@survival tp`），文档与配置推荐统一使用 `@服务器:指令`。

### 自定义指令（快捷指令）

自定义指令可将群聊中的简短消息直接映射为预设 MC 控制台指令（无需 `/mc cmd` 前缀，也无需在 `cmd_list` 中开放整个高危指令）。在 `cmd.custom_commands` 中逐条添加或批量导入，每条格式如下：

```text
触发词 [参数...]<<>>[@目标服务器] 服务端指令
```

- **参数声明与引用**：左侧用 `<&参数名&>` 或 `{参数名}` 声明参数（空格分隔，最多 8 个），右侧用 `<&参数名&>` 或 `{参数名}` 引用，支持嵌在物品 NBT/组件内。
- **写死默认目标服**：在 `<<>>` 右侧开头写 `@子服`、`@代理/子服` 或 `@代理`（如 `@survival`、`@Velocity`）。群聊直接发触发词时自动发往默认目标，也可用 `@creative 触发词 ...` 或 `@Velocity/creative 触发词 ...` 临时覆盖。
- **目标服作为参数**：在右侧开头写 `@<&server&>` 或 `@{server}`，发消息时把子服名当作参数传入。
- **不写目标服**：独立服直接执行；Velocity 群组服或多服命中同一触发词时，自动弹出 60 秒编号选择菜单，回复编号后在对应目标执行。

示例（服务端白名单需开放对应指令，可用 `/mc help` 查看已生效的快捷指令）：

```text
时间 <&kind&><<>>@survival time query {kind}
head <&target&> <&player&><<>>@survival give <&target&> minecraft:player_head[minecraft:profile='<&player&>'] 1
tp <&server&> <&target&> <&x&> <&y&> <&z&><<>>@<&server&> tp <&target&> <&x&> <&y&> <&z&>
tp <&target&> <&x&> <&y&> <&z&><<>>tp <&target&> <&x&> <&y&> <&z&>
```

- 发 `head Alex Steve` 直接在 `survival` 执行；发 `@creative head Alex Steve` 临时改在 `creative` 执行。
- 发 `tp survival Alex 0 100 0` 按参数路由到 `survival`。
- 使用最后一条不带 `@目标服` 的 `tp` 时，发 `tp Alex 0 100 0` 会自动列出 Velocity 下的子服编号供选择。

## 协议与相关项目

- [Minecraft 服务端插件（`AstrBotAdapter`）](https://github.com/Railgun19457/AstrBotAdapter)
- [v3 通信协议规范（`doc/protocol.md`）](https://github.com/Railgun19457/AstrBotAdapter/blob/main/doc/protocol.md)
- [Forge 适配项目（`AstrBotAdapter_Forge`）](https://github.com/OMSociety/AstrBotAdapter_Forge)
- [更新日志](CHANGELOG.md) · [MIT 许可证](LICENSE)
