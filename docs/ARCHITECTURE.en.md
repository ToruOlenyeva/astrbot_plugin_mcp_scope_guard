[English](ARCHITECTURE.en.md) | [简体中文](ARCHITECTURE.md)

# Architecture Design

## 1. Core Architecture & Hook Timing

`astrbot_plugin_mcp_scope_guard` targets the <b>AstrBot (`>=4.11.0`)</b> plugin ecosystem using only the Python standard library (`fnmatch`) and native AstrBot APIs. A single high-priority hook `on_llm_request(priority=100)` trims `req.func_tool.tools` before the request reaches the LLM provider:

```mermaid
flowchart TD
    E["AstrMessageEvent + ProviderRequest"] --> H["guard_mcp_tools (priority=100)"]
    H --> R["_evaluate_route(umo, is_admin)"]
    R --> T["filter_toolset(req.func_tool, umo, is_admin)"]
    T --> D["_tool_mcp_server(tool) 3-layer detection"]
    D -->|"srv is None (built-in / plugin tool)"| K["Always keep"]
    D -->|"srv in allowed"| K
    D -->|"srv not in allowed"| X["Remove from this request"]
```

- <b>Per-Request Isolation</b>: Replaces only `req.func_tool.tools` on the current request object without mutating the global `llm_tool_manager` registry, keeping concurrent chats isolated.
- <b>Fail-Safe Defaults</b>: Returns early if `req` or `req.func_tool` is `None`; treats missing `event.is_admin()` as `False` to preserve least privilege.

---

## 2. Route Resolution & Admin Gate Algorithm

`_evaluate_route(umo, is_admin)` executes a strict two-stage decision flow:

1. <b>Ordered Session Rules (First-Match Wins)</b>:
   - Iterates `session_rules` from top to bottom;
   - Skips non-dict items and entries whose trimmed `umo` pattern is empty;
   - When `require_admin` is `True` (default) and the caller is not an admin, skips that rule and continues evaluating lower rules;
   - Matches using case-sensitive `fnmatch.fnmatchcase(umo, pattern)` and immediately returns the normalized allowed set (`set[str]`) plus the matched rule label.
2. <b>Fallback Policy</b>:
   - `deny_all`: Returns an empty `set()`, blocking every MCP server;
   - `allow_list`: Returns the normalized `default_mcps` set (empty blocks all MCPs);
   - `allow_all` (default): Returns `None`, leaving the toolset untouched.

---

## 3. Three-Layer MCP Server Detection

Because AstrBot versions and adapters attach MCP origin metadata differently, `_tool_mcp_server(tool)` resolves server identity across three fallbacks:

1. <b>Layer 1 (`resource_ref`)</b>: Checks `tool.resource_ref.source == "mcp"` and returns `str(source_id)` when present.
2. <b>Layer 2 (`mcp_server_name`)</b>: Returns `str(tool.mcp_server_name)` if non-empty.
3. <b>Layer 3 (`mcp__<server>__<tool>` prefix)</b>: Splits tool names starting with `mcp__` via `split("__", 2)` and extracts the second segment as the server name.
4. <b>Non-MCP Tool Passthrough</b>: Returns `None` when none match; `filter_toolset` treats these as built-in or regular plugin tools and always keeps them.

---

## 4. Configuration & Diagnostics Contract

| Component / Key | Type & Default | Behavior |
| :--- | :--- | :--- |
| `default_policy` | `string` (`"allow_all"`) | Fallback behavior when no rule matches: `allow_all` / `allow_list` / `deny_all` |
| `default_mcps` | `list[str]` (`[]`) | Active only in `allow_list` mode; lists allowed MCP server names |
| `session_rules` | `template_list` (`[]`) | Each rule defines `name`, `umo`, `mcps`, and `require_admin` (default `True`) |
| `/mcp_scope` (alias `/mcpscope`) | Admin command | Reports UMO, identity, matched source, allowed/blocked MCPs, and missing server hints at zero LLM token cost |
| `/mcp_scope member` | Admin command arg | Accepts `member` / `user` / `nonadmin` / localized equivalent to simulate a non-admin member |
