import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from astrbot_plugin_minecraft_adapter import main
from astrbot_plugin_minecraft_adapter.core import native_link
from astrbot_plugin_minecraft_adapter.core.config import ServerEntry
from astrbot_plugin_minecraft_adapter.core.link import LinkError
from astrbot_plugin_minecraft_adapter.core.native_link import ProbeEndpoint, ProbeLink
from mcstatus.responses import JavaStatusResponse


@pytest.mark.parametrize(
    "address",
    ["", "ws://host", "abc/path", "host:", "host:0", "host:65536", "host:bad"],
)
def test_probe_rejects_invalid_addresses(address):
    with pytest.raises(ValueError):
        ProbeEndpoint.parse(address)


def test_probe_reads_java_status_once_and_expires(monkeypatch):
    async def check():
        calls = []

        async def serve(reader, writer):
            calls.append(1)
            try:
                # This fixture uses short frames with single-byte VarInts.
                length = (await reader.readexactly(1))[0]
                await reader.readexactly(length)
                assert await reader.readexactly(2) == b"\x01\x00"
                raw = b'{"version":{"name":"1.21","protocol":767},"players":{"online":3,"max":20},"description":"hello"}'
                writer.write(bytes([len(raw) + 2, 0, len(raw)]) + raw)
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        now = 10
        monkeypatch.setattr(native_link, "monotonic", lambda: now)
        async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
            address = f"127.0.0.1:{server.sockets[0].getsockname()[1]}"
            link = ProbeLink(ProbeEndpoint.parse(address))
            assert link.connected is None
            status, players = await asyncio.gather(
                link.request("server.status"), link.request("player.list")
            )
            assert status["motd"] == "hello" and status["online"] == 3
            assert players == {
                "source": "ping",
                "total": 3,
                "players": [],
                "name": "hello",
            }
            assert link.connected and len(calls) == 1
            now += 10
            await link.request("player.list")
            assert len(calls) == 2
        now += 10
        lookup = AsyncMock(side_effect=TimeoutError)
        monkeypatch.setattr(native_link.JavaServer, "async_lookup", lookup)
        for op in ("server.status", "player.list"):
            with pytest.raises(LinkError, match="暂时无法连接"):
                await link.request(op)
        assert link.connected is False
        lookup.assert_awaited_once_with(address)

    asyncio.run(check())


@pytest.mark.parametrize(
    "names, custom", [([], ""), (["Alex", "Steve"], ""), (["Alex", "Steve"], "群友服")]
)
def test_probe_scoping_read_only_and_mixed_status(tmp_path, monkeypatch, names, custom):
    async def check():
        session = "onebot:GroupMessage:1"
        address = "play.example.com"
        row = {
            "__template_key": "probe",
            "address": address,
            "target_sessions": [session],
        }
        if custom:
            row["name"] = custom
        with pytest.raises(ValueError):
            ServerEntry.parse({**row, "target_sessions": []})
        event = SimpleNamespace(
            get_platform_name=lambda: "onebot",
            get_sender_id=lambda: "user",
            unified_msg_origin=session,
            plain_result=str,
            chain_result=lambda chain: chain,
        )
        ping = JavaStatusResponse.build(
            {
                "version": {"name": "1.21", "protocol": 767},
                "players": {
                    "online": 5,
                    "max": 20,
                    "sample": [{"name": n, "id": n} for n in names],
                },
                "description": "\n  §a山海群岛  \n今日开放" if names else "  ",
            },
            latency=25,
        )
        lookup = AsyncMock(
            return_value=SimpleNamespace(async_status=AsyncMock(return_value=ping))
        )
        monkeypatch.setattr(native_link.JavaServer, "async_lookup", lookup)
        monkeypatch.setattr(main.StarTools, "get_data_dir", lambda _: tmp_path)
        plugin = main.MinecraftAdapter(
            SimpleNamespace(), {"mc_servers": [row], "text2image": False}
        )
        await plugin.initialize()
        try:
            assert not plugin.tasks
            probe = plugin.entries[address]
            assert not (
                probe.bridge or probe.ai or probe.player_events or probe.command_enabled
            )
            for operation in ("command.run", "player.detail", "chat.send", "log.query"):
                with pytest.raises(LinkError, match="仅支持"):
                    await plugin.links[address].request(operation)
            event.unified_msg_origin = "other"
            assert (
                json.loads(await plugin.status_tool(event, address))["error"]
                == "unknown_target"
            )
            lookup.assert_not_awaited()
            event.unified_msg_origin = session
            roster = await anext(plugin.players(event, address))
            title = custom or ("山海群岛" if names else address)
            assert roster.startswith(title)
            detail = await anext(plugin.status(event, address))
            assert detail.startswith(title) and address in detail
            if names:
                assert detail.count(title) == 1 and "今日开放" in detail
                assert "山海群岛" in detail
            assert "在线：5" in roster
            assert ("Alex、Steve" if names else "未公开玩家名单") in roster
            plugin.entries["survival"] = ServerEntry.parse(
                {
                    "__template_key": "standalone",
                    "server": {
                        "server_id": "survival",
                        "url": "ws://localhost:8765/astrbot",
                    },
                    "message": {"target_sessions": [session]},
                }
            )
            ready = asyncio.Event()
            ready.set()
            plugin.links["survival"] = SimpleNamespace(
                ready=ready,
                request=AsyncMock(
                    return_value={"online": 2, "capacity": 10, "platform": "Paper"}
                ),
            )
            result = await anext(plugin.status(event))
            assert title in result
            assert (
                "7 / 30" in result
                and "survival" in result
                and "探针延迟 25 ms" in result
            )
            plugin.config["text2image"] = True
            for response in (plugin.status(event), plugin.players(event, address)):
                image = (await anext(response))[0]
                assert image.file.startswith("base64://iVBORw0KGgo")
            lookup.assert_awaited_once_with(address)
        finally:
            await plugin.terminate()

    asyncio.run(check())
