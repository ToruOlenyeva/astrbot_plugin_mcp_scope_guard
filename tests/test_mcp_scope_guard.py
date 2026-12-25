"""Offline unit tests for astrbot_plugin_mcp_scope_guard."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_MAIN = REPO_ROOT / "main.py"


def _install_astrbot_stubs() -> None:
    if "astrbot.api.star" in sys.modules:
        return

    astrbot_mod = types.ModuleType("astrbot")
    api_mod = types.ModuleType("astrbot.api")
    api_mod.AstrBotConfig = dict
    api_mod.logger = SimpleNamespace(debug=lambda *_a, **_k: None, info=lambda *_a, **_k: None)

    event_mod = types.ModuleType("astrbot.api.event")

    class AstrMessageEvent:
        pass

    class _PermissionType:
        ADMIN = "admin"

    class _Filter:
        PermissionType = _PermissionType

        @staticmethod
        def permission_type(_perm):
            return lambda fn: fn

        @staticmethod
        def command(_name, alias=None):
            return lambda fn: fn

        @staticmethod
        def on_llm_request(priority=0):
            return lambda fn: fn

    event_mod.AstrMessageEvent = AstrMessageEvent
    event_mod.filter = _Filter()

    provider_mod = types.ModuleType("astrbot.api.provider")
    provider_mod.ProviderRequest = object

    star_mod = types.ModuleType("astrbot.api.star")

    class Context:
        pass

    class Star:
        def __init__(self, context=None):
            self.context = context

    def register(*_args, **_kwargs):
        return lambda cls: cls

    star_mod.Context = Context
    star_mod.Star = Star
    star_mod.register = register

    sys.modules["astrbot"] = astrbot_mod
    sys.modules["astrbot.api"] = api_mod
    sys.modules["astrbot.api.event"] = event_mod
    sys.modules["astrbot.api.provider"] = provider_mod
    sys.modules["astrbot.api.star"] = star_mod


def _load_plugin_module():
    _install_astrbot_stubs()
    spec = importlib.util.spec_from_file_location("mcp_scope_guard_main", PLUGIN_MAIN)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


guard_mod = _load_plugin_module()


def _make_tool(name: str, *, ref_source: str | None = None, ref_id: str | None = None, srv: str | None = None):
    ref = SimpleNamespace(source=ref_source, source_id=ref_id) if ref_source else None
    return SimpleNamespace(name=name, resource_ref=ref, mcp_server_name=srv)


def _sample_tools():
    return [
        _make_tool("builtin_search"),
        _make_tool("read_docs", ref_source="mcp", ref_id="public_mcp"),
        _make_tool("reboot_host", srv="ops_mcp"),
        _make_tool("mcp__admin_mcp__delete_user"),
    ]


class McpScopeGuardTests(unittest.IsolatedAsyncioTestCase):
    def test_default_policies(self) -> None:
        p_all = guard_mod.McpScopeGuardPlugin(None, {"default_policy": "allow_all"})
        ts = SimpleNamespace(tools=_sample_tools())
        self.assertEqual(p_all.filter_toolset(ts, "qq:GroupMessage:1", False), (4, 4))

        p_list = guard_mod.McpScopeGuardPlugin(
            None, {"default_policy": "allow_list", "default_mcps": ["public_mcp", "  "]}
        )
        ts2 = SimpleNamespace(tools=_sample_tools())
        self.assertEqual(p_list.filter_toolset(ts2, "qq:GroupMessage:1", False), (4, 2))
        self.assertEqual([t.name for t in ts2.tools], ["builtin_search", "read_docs"])

        p_empty_list = guard_mod.McpScopeGuardPlugin(
            None, {"default_policy": "allow_list", "default_mcps": []}
        )
        ts3 = SimpleNamespace(tools=_sample_tools())
        self.assertEqual(p_empty_list.filter_toolset(ts3, "qq:GroupMessage:1", False), (4, 1))
        self.assertEqual([t.name for t in ts3.tools], ["builtin_search"])

        p_deny = guard_mod.McpScopeGuardPlugin(None, {"default_policy": "deny_all"})
        ts4 = SimpleNamespace(tools=_sample_tools())
        self.assertEqual(p_deny.filter_toolset(ts4, "qq:GroupMessage:1", True), (4, 1))
        self.assertEqual([t.name for t in ts4.tools], ["builtin_search"])

    def test_ordered_rules_wildcards_and_blank_skip(self) -> None:
        cfg = {
            "default_policy": "deny_all",
            "session_rules": [
                "invalid_entry",
                {"name": "blank", "umo": "   ", "mcps": ["admin_mcp"], "require_admin": False},
                {"name": "Admin DM", "umo": "qq:FriendMessage:1001", "mcps": ["admin_mcp", "ops_mcp"], "require_admin": True},
                {"name": "All Groups", "umo": "qq:GroupMessage:*", "mcps": ["public_mcp"], "require_admin": False},
            ],
        }
        plugin = guard_mod.McpScopeGuardPlugin(None, cfg)

        # Admin DM exact match
        allowed, src = plugin._evaluate_route("qq:FriendMessage:1001", True)
        self.assertEqual(allowed, {"admin_mcp", "ops_mcp"})
        self.assertIn("Admin DM", src)

        # Non-admin skips require_admin rule and falls back to deny_all
        allowed_na, src_na = plugin._evaluate_route("qq:FriendMessage:1001", False)
        self.assertEqual(allowed_na, set())
        self.assertIn("deny_all", src_na)

        # Group wildcard match for both member and admin
        for is_adm in (False, True):
            allowed_g, src_g = plugin._evaluate_route("qq:GroupMessage:8888", is_adm)
            self.assertEqual(allowed_g, {"public_mcp"})
            self.assertIn("All Groups", src_g)

    def test_require_admin_fallthrough_to_lower_rule(self) -> None:
        cfg = {
            "default_policy": "deny_all",
            "session_rules": [
                {"name": "Ops Admin", "umo": "qq:GroupMessage:42", "mcps": ["ops_mcp"], "require_admin": True},
                {"name": "Ops Member", "umo": "qq:GroupMessage:42", "mcps": ["public_mcp"], "require_admin": False},
            ],
        }
        plugin = guard_mod.McpScopeGuardPlugin(None, cfg)
        self.assertEqual(plugin._resolve_allowed_mcps("qq:GroupMessage:42", True), {"ops_mcp"})
        self.assertEqual(plugin._resolve_allowed_mcps("qq:GroupMessage:42", False), {"public_mcp"})

    def test_three_layer_mcp_server_detection(self) -> None:
        self.assertEqual(
            guard_mod._tool_mcp_server(_make_tool("x", ref_source="mcp", ref_id="srv_a", srv="srv_b")),
            "srv_a",
        )
        self.assertEqual(
            guard_mod._tool_mcp_server(_make_tool("x", ref_source="local", ref_id="ignored", srv="srv_b")),
            "srv_b",
        )
        self.assertEqual(guard_mod._tool_mcp_server(_make_tool("mcp__srv_c__run")), "srv_c")
        self.assertIsNone(guard_mod._tool_mcp_server(_make_tool("mcp__broken")))
        self.assertIsNone(guard_mod._tool_mcp_server(_make_tool("plain_tool")))

    async def test_guard_hook_and_diagnostic_command(self) -> None:
        mgr = SimpleNamespace(
            mcp_client_dict={"public_mcp": object(), "admin_mcp": object()},
            get_full_tool_set=lambda: SimpleNamespace(tools=_sample_tools()),
        )
        ctx = SimpleNamespace(get_llm_tool_manager=lambda: mgr)
        cfg = {
            "default_policy": "allow_list",
            "default_mcps": ["public_mcp"],
            "session_rules": [
                {"name": "Admin DM", "umo": "qq:FriendMessage:9", "mcps": ["admin_mcp", "ghost_mcp"], "require_admin": True}
            ],
        }
        plugin = guard_mod.McpScopeGuardPlugin(ctx, cfg)

        # Hook handles None gracefully
        await plugin.guard_mcp_tools(SimpleNamespace(), None)
        await plugin.guard_mcp_tools(SimpleNamespace(), SimpleNamespace(func_tool=None))

        req = SimpleNamespace(func_tool=SimpleNamespace(tools=_sample_tools()))
        ev_admin = SimpleNamespace(
            unified_msg_origin="qq:FriendMessage:9",
            is_admin=lambda: True,
            plain_result=lambda text: text,
        )
        await plugin.guard_mcp_tools(ev_admin, req)
        self.assertEqual([t.name for t in req.func_tool.tools], ["builtin_search", "mcp__admin_mcp__delete_user"])

        # /mcp_scope reports active, blocked, and missing servers
        out_admin = [x async for x in plugin.cmd_mcp_scope(ev_admin)][0]
        self.assertIn("Admin DM", out_admin)
        self.assertIn("本会话放行 MCP: admin_mcp", out_admin)
        self.assertIn("本会话屏蔽 MCP: ops_mcp, public_mcp", out_admin)
        self.assertIn("ghost_mcp", out_admin)

        # /mcp_scope member simulates non-admin fallthrough
        out_member = [x async for x in plugin.cmd_mcp_scope(ev_admin, mode="member")][0]
        self.assertIn("模拟普通成员", out_member)
        self.assertIn("本会话放行 MCP: public_mcp", out_member)
        self.assertIn("admin_mcp", out_member)


if __name__ == "__main__":
    unittest.main()
