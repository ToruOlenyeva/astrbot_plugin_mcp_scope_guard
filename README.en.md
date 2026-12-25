[English](README.en.md) | [简体中文](README.md)

<div align="center">
  <img src="assets/logo.svg" width="72" height="72" alt="MCP Scope Guard Logo" />
  <h1>AstrBot MCP Scope Guard</h1>
  <p><b>Zero-Dependency Session-Scoped MCP Isolation for AstrBot</b><br>Route and isolate available MCP servers per chat session UMO with glob wildcards and admin gating</p>

  <a href="https://astrbot.app/"><img src="https://img.shields.io/badge/AstrBot-%3E%3D4.11.0-1D4ED8?style=flat-square&logo=dependabot&logoColor=white" alt="AstrBot >=4.11.0" /></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" /></a>
  <a href="docs/ARCHITECTURE.en.md"><img src="https://img.shields.io/badge/Dependencies-Zero-059669?style=flat-square" alt="Zero Dependencies" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0EA5E9?style=flat-square" alt="MIT License" /></a>
  <a href="https://github.com/ToruOlenyeva/astrbot_plugin_mcp_scope_guard/stargazers"><img src="https://img.shields.io/github/stars/ToruOlenyeva/astrbot_plugin_mcp_scope_guard?style=flat-square&logo=github" alt="GitHub Stars" /></a>
</div>

---

> Built for <b>AstrBot (`>=4.11.0`)</b>: assign distinct MCP servers to admin DMs, ops groups, and regular chats inside a single bot instance using UMO rules, without duplicating personas or risking accidental exposure of privileged tools.

## ✨ Key Features

- <b>Non-Intrusive & Zero Dependencies</b>: Relies solely on the Python standard library and AstrBot's native `on_llm_request(priority=100)` hook without modifying MCP servers or AstrBot core files.
- <b>Three Fallback Policies</b>: Supports `allow_all` (default, safe for existing setups), `allow_list` (expose only `default_mcps`), and `deny_all` (block all MCP servers by default).
- <b>Ordered UMO Rules & Glob Wildcards</b>: Evaluates `session_rules` top-to-bottom on a first-match-wins basis with exact UMO or <code>fnmatch</code> wildcard patterns (such as <code>platform:GroupMessage:&#42;</code>).
- <b>Per-Rule Admin Gate</b>: Each rule includes `require_admin`; non-admins skip admin-only rules and seamlessly fall through to lower rules or the default policy.
- <b>Three-Layer MCP Detection & Built-In Tool Passthrough</b>: Inspects `resource_ref`, `mcp_server_name`, and `mcp__<server>__<tool>` prefixes while always preserving non-MCP built-in and plugin tools.
- <b>Zero-Token Live Diagnostics</b>: Admins can run `/mcp_scope` or `/mcp_scope member` in any chat to inspect matched rules, allowed/blocked MCP servers, and missing server names without spending LLM tokens.
- <b>Clean Defaults, Zero Hardcoded Data</b>: Contains no preset personal IDs, server URLs, or pre-filled rules, ready to publish and configure directly from the WebUI.

---

## 🔄 Core Workflow

```mermaid
flowchart TD
    A["Incoming LLM Request (on_llm_request, priority=100)"] --> B["Read session UMO and is_admin status"]
    B --> C{"Iterate session_rules top-to-bottom"}
    C -->|"require_admin skipped or pattern miss"| C
    C -->|"First matching rule"| D["Use rule's allowed MCP set"]
    C -->|"No rule matched"| E["Fallback to default_policy (allow_all / allow_list / deny_all)"]
    D --> F["filter_toolset updates req.func_tool"]
    E --> F
    F --> G["Keep non-MCP tools and allowed MCP tools"]
```

---

## 🚀 Quick Installation

### Option 1: AstrBot Plugin Marketplace (Recommended)

Open <b>Extensions -> Plugin Marketplace</b> in the AstrBot WebUI, search for `MCP Scope Guard` (or `astrbot_plugin_mcp_scope_guard`), install it, and restart AstrBot.

### Option 2: Manual Git Clone

Clone the repository into your AstrBot `data/plugins/` directory and restart AstrBot:

<b>macOS / Linux (Bash)</b>
```bash
cd /path/to/AstrBot/data/plugins
git clone https://github.com/ToruOlenyeva/astrbot_plugin_mcp_scope_guard.git
```

<b>Windows (PowerShell)</b>
```powershell
Set-Location "C:\path\to\AstrBot\data\plugins"
git clone https://github.com/ToruOlenyeva/astrbot_plugin_mcp_scope_guard.git
```

<b>Windows (CMD)</b>
```cmd
cd /d C:\path\to\AstrBot\data\plugins
git clone https://github.com/ToruOlenyeva/astrbot_plugin_mcp_scope_guard.git
```

---

## 📖 Usage Guide

### 1. Find Your Session UMO

Send AstrBot's built-in `/sid` command in the target DM or group chat to obtain its `unified_msg_origin` (for example `aiocqhttp:FriendMessage:123456` or `aiocqhttp:GroupMessage:987654`).

### 2. Configure Default Policy & Session Rules

Open the <b>MCP Scope Guard</b> settings in the AstrBot WebUI:

- `default_policy`: Behavior when no rule matches:
  - `allow_all`: Allow all connected MCP servers (default);
  - `allow_list`: Expose only servers listed in `default_mcps`;
  - `deny_all`: Disable all MCP servers.
- `default_mcps`: Used only when `default_policy` is `allow_list`; enter exact MCP server names from AstrBot's MCP page (empty means none).
- `session_rules`: Ordered list evaluated top-to-bottom with 4 fields per rule:
  - `name`: Display label shown in the list (for example `Admin DM` or `Ops Group`);
  - `umo`: Exact UMO or glob wildcard pattern (for example <code>platform:GroupMessage:&#42;</code>);
  - `mcps`: Exclusive list of MCP servers allowed in that session (empty disables all MCPs);
  - `require_admin`: When enabled, only admins match this rule; regular members skip to subsequent rules or the default policy.

### 3. Zero-Token Diagnostic Commands

Admins can run directly in any chat:

- `/mcp_scope`: Inspect the matched rule, allowed MCP servers, blocked MCP servers, and any configured names that are currently disconnected or misspelled;
- `/mcp_scope member` (alias `/mcpscope`): Simulate a non-admin member in the current chat to verify `require_admin` gating immediately.

---

## 📚 Documentation Matrix

| Document | Details | Link |
| :--- | :--- | :--- |
| <b>System Architecture (ZH)</b> | Hook timing, routing algorithm, 3-layer detection, contract | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| <b>Architecture Design (EN)</b> | Hook timing, routing algorithm, 3-layer detection, contract | [docs/ARCHITECTURE.en.md](docs/ARCHITECTURE.en.md) |
| <b>Config Schema</b> | Full plugin configuration schema, defaults, and hints | [_conf_schema.json](_conf_schema.json) |
| <b>Plugin Metadata</b> | AstrBot Marketplace manifest and version constraints | [metadata.yaml](metadata.yaml) |

---

## 🤝 Contributing

- <b>Maintainer</b>: [ToruOlenyeva](https://github.com/ToruOlenyeva)
- Issues and Pull Requests for matching enhancements, diagnostics improvements, and documentation updates are welcome.

## 📄 License

Released under the [<b>MIT License</b>](LICENSE).
