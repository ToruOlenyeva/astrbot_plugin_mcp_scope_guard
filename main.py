import fnmatch

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.provider import ProviderRequest
from astrbot.api.star import Context, Star, register


def _tool_mcp_server(tool) -> str | None:
    ref = getattr(tool, "resource_ref", None)
    if ref is not None and getattr(ref, "source", None) == "mcp":
        sid = getattr(ref, "source_id", None)
        if sid:
            return str(sid)
    server_name = getattr(tool, "mcp_server_name", None)
    if server_name:
        return str(server_name)
    name = getattr(tool, "name", "") or ""
    if name.startswith("mcp__"):
        parts = name.split("__", 2)
        if len(parts) >= 3 and parts[1]:
            return parts[1]
    return None


def _normalize_str_set(values) -> set[str]:
    if not values:
        return set()
    return {str(x).strip() for x in values if str(x).strip()}


@register(
    "astrbot_plugin_mcp_scope_guard",
    "ToruOlenyeva",
    "按会话 UMO 为不同聊天窗口指定各自可用的 MCP 服务器",
    "2.0.1",
)
class McpScopeGuardPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig | None = None):
        super().__init__(context)
        self.config = config or {}

    def _evaluate_route(self, umo: str, is_admin: bool) -> tuple[set[str] | None, str]:
        rules = self.config.get("session_rules") or []
        for idx, rule in enumerate(rules, 1):
            if not isinstance(rule, dict):
                continue
            pattern = str(rule.get("umo") or "").strip()
            if not pattern:
                continue
            require_admin = bool(rule.get("require_admin", True))
            if require_admin and not is_admin:
                continue
            if fnmatch.fnmatchcase(umo, pattern):
                label = str(rule.get("name") or "").strip() or pattern
                return (_normalize_str_set(rule.get("mcps")), f"规则 #{idx} [{label}]")

        policy = str(self.config.get("default_policy") or "allow_all").strip()
        if policy == "deny_all":
            return (set(), "默认策略 [deny_all: 禁用全部]")
        if policy == "allow_list":
            return (
                _normalize_str_set(self.config.get("default_mcps")),
                "默认策略 [allow_list: 仅允许默认列表]",
            )
        return (None, "默认策略 [allow_all: 放行全部]")

    def _resolve_allowed_mcps(self, umo: str, is_admin: bool) -> set[str] | None:
        return self._evaluate_route(umo, is_admin)[0]

    def _list_loaded_mcp_servers(self) -> list[str]:
        servers: set[str] = set()
        if self.context is None:
            return []
        try:
            mgr = self.context.get_llm_tool_manager()
        except Exception:
            return []
        if mgr is None:
            return []
        client_dict = getattr(mgr, "mcp_client_dict", None)
        if isinstance(client_dict, dict):
            servers.update(str(k) for k in client_dict.keys() if str(k).strip())
        try:
            toolset = mgr.get_full_tool_set()
            for tool in getattr(toolset, "tools", None) or []:
                srv = _tool_mcp_server(tool)
                if srv:
                    servers.add(srv)
        except Exception:
            pass
        return sorted(servers)

    def filter_toolset(self, toolset, umo: str, is_admin: bool) -> tuple[int, int]:
        if toolset is None or not getattr(toolset, "tools", None):
            return (0, 0)
        allowed = self._resolve_allowed_mcps(umo, is_admin)
        before = len(toolset.tools)
        if allowed is None:
            return (before, before)
        kept = []
        for tool in toolset.tools:
            srv = _tool_mcp_server(tool)
            if srv is None or srv in allowed:
                kept.append(tool)
        toolset.tools = kept
        return (before, len(kept))

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("mcp_scope", alias={"mcpscope"})
    async def cmd_mcp_scope(self, event: AstrMessageEvent, mode: str = ""):
        umo = str(getattr(event, "unified_msg_origin", "") or "")
        sim_member = mode.strip().lower() in {"member", "user", "nonadmin", "普通"}
        is_admin = (
            False
            if sim_member
            else (bool(event.is_admin()) if hasattr(event, "is_admin") else False)
        )
        allowed, source = self._evaluate_route(umo, is_admin)
        loaded = self._list_loaded_mcp_servers()

        if allowed is None:
            active = loaded
            blocked: list[str] = []
            missing: list[str] = []
        else:
            active = [s for s in loaded if s in allowed]
            blocked = [s for s in loaded if s not in allowed]
            missing = sorted(allowed - set(loaded))

        identity = "模拟普通成员" if sim_member else ("管理员" if is_admin else "普通成员")
        lines = [
            f"会话 UMO: {umo or '(空)'}",
            f"检测身份: {identity}",
            f"命中来源: {source}",
            f"本会话放行 MCP: {', '.join(active) if active else '无'}",
            f"本会话屏蔽 MCP: {', '.join(blocked) if blocked else '无'}",
        ]
        if missing:
            lines.append(f"提示（已配置但未连接/名称不一致）: {', '.join(missing)}")
        lines.append("提示: 发送 /mcp_scope member 可模拟普通成员身份检测本会话。")
        yield event.plain_result("\n".join(lines))

    @filter.on_llm_request(priority=100)
    async def guard_mcp_tools(self, event: AstrMessageEvent, req: ProviderRequest):
        if req is None or req.func_tool is None:
            return
        umo = str(getattr(event, "unified_msg_origin", "") or "")
        is_admin = bool(event.is_admin()) if hasattr(event, "is_admin") else False
        before, after = self.filter_toolset(req.func_tool, umo, is_admin)
        if before != after:
            logger.debug(
                "[mcp_scope_guard] umo=%s is_admin=%s tools %d -> %d",
                umo,
                is_admin,
                before,
                after,
            )
