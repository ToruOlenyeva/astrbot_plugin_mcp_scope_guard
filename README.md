[English](README.en.md) | [简体中文](README.md)

<div align="center">
  <img src="assets/logo.svg" width="72" height="72" alt="MCP Scope Guard Logo" />
  <h1>AstrBot MCP Scope Guard</h1>
  <p><b>零额外依赖的 AstrBot 会话级 MCP 隔离与路由插件</b><br>按会话 UMO 通配符规则与管理员门控，精准控制不同聊天窗口可见的 MCP 服务器</p>

  <a href="https://astrbot.app/"><img src="https://img.shields.io/badge/AstrBot-%3E%3D4.11.0-1D4ED8?style=flat-square&logo=dependabot&logoColor=white" alt="AstrBot >=4.11.0" /></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" /></a>
  <a href="docs/ARCHITECTURE.md"><img src="https://img.shields.io/badge/Dependencies-Zero-059669?style=flat-square" alt="Zero Dependencies" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0EA5E9?style=flat-square" alt="MIT License" /></a>
  <a href="https://github.com/ToruOlenyeva/astrbot_plugin_mcp_scope_guard/stargazers"><img src="https://img.shields.io/github/stars/ToruOlenyeva/astrbot_plugin_mcp_scope_guard?style=flat-square&logo=github" alt="GitHub Stars" /></a>
</div>

---

> 专为 <b>AstrBot (`>=4.11.0`)</b> 设计：无需复制多套人格或多份配置文件，即可在同一机器人实例下为「管理员私聊」「运维群」「日常群聊」按会话 UMO 分配各自允许调用的 MCP 服务器，彻底防止高权限工具误暴露。

## ✨ 核心特性

- <b>零侵入 · 零额外依赖</b>：仅使用 Python 标准库与 AstrBot 原生 `on_llm_request(priority=100)` 钩子，无需改动任何 MCP 服务器配置或 AstrBot 源码。
- <b>三种默认兜底策略</b>：支持 `allow_all`（默认，放行全部，不破坏既有配置）、`allow_list`（仅放行默认 MCP 列表）与 `deny_all`（默认禁用全部 MCP）。
- <b>有序 UMO 规则与通配符匹配</b>：在 `session_rules` 中从上到下匹配，命中首条即生效；支持精确 UMO 及 <code>fnmatch</code> 星号通配符（如 <code>platform:GroupMessage:&#42;</code>）。
- <b>管理员触发门控</b>：每条规则均带 `require_admin` 开关；开启后普通成员自动跳过该规则，继续向下匹配低权限规则或回落到默认策略。
- <b>三层 MCP 来源识别与内置工具无损放行</b>：依次检查 `resource_ref`、`mcp_server_name` 与 `mcp__<server>__<tool>` 前缀，非 MCP 的 AstrBot 内置工具与其他插件函数调用始终保留不受影响。
- <b>零 Token 实时诊断指令</b>：管理员在任意会话发送 `/mcp_scope` 或 `/mcp_scope member` 即可立即查看命中规则、放行/屏蔽的 MCP 及拼写异常提示，全程不消耗 LLM Token。
- <b>源码零预填开箱即用</b>：仓库代码与默认配置不含任何个人 ID、服务器地址或预设规则，安装后按需填表即可生效。

---

## 🔄 核心工作流原理

```mermaid
flowchart TD
    A["聊天消息触发 LLM 请求 (on_llm_request, priority=100)"] --> B["提取会话 UMO 与 is_admin 身份"]
    B --> C{"从上到下遍历 session_rules"}
    C -->|"require_admin 且非管理员 / UMO 未命中"| C
    C -->|"命中首条规则"| D["使用规则指定的 allowed MCP 集合"]
    C -->|"全部未命中"| E["回落至 default_policy (allow_all / allow_list / deny_all)"]
    D --> F["filter_toolset 过滤 req.func_tool"]
    E --> F
    F --> G["保留非 MCP 内置工具与允许的 MCP 工具"]
```

---

## 🚀 快速安装

### 方式一：AstrBot 插件市场（推荐）

在 AstrBot WebUI 中打开 <b>扩展 -> 插件市场</b>，搜索 `MCP Scope Guard`（或 `astrbot_plugin_mcp_scope_guard`）并点击安装，随后重启或重载插件即可。

### 方式二：手动克隆到插件目录

在 AstrBot 宿主机插件目录（`data/plugins/`）下执行对应系统命令后重启 AstrBot：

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

## 📖 使用方法指南

### 1. 获取目标会话 UMO

在目标私聊或群聊中发送 AstrBot 内置指令 `/sid`，即可获取该窗口的 `unified_msg_origin`（例如 `aiocqhttp:FriendMessage:123456` 或 `aiocqhttp:GroupMessage:987654`）。

### 2. 配置默认策略与会话规则

打开 AstrBot WebUI 中的 <b>MCP Scope Guard</b> 插件配置页：

- `default_policy`：未命中任何规则时的默认行为：
  - `allow_all`：放行全部 MCP（默认）；
  - `allow_list`：仅放行 `default_mcps` 中列出的 MCP；
  - `deny_all`：禁用全部 MCP。
- `default_mcps`：仅在 `allow_list` 模式下生效；填写 AstrBot MCP 页面中已配置的服务器名称，留空表示默认不给任何 MCP。
- `session_rules`：按顺序从上到下匹配的规则列表，每条规则含 4 个字段：
  - `name`：备注（列表直接显示，便于区分如「管理员私聊」「运维群」）；
  - `umo`：精确会话 UMO 或通配符模式（如 <code>platform:GroupMessage:&#42;</code>）；
  - `mcps`：命中后该会话唯一允许使用的 MCP 服务器列表（留空表示禁用全部 MCP）；
  - `require_admin`：开启后仅管理员发言会命中该规则；普通成员自动跳过并继续向下匹配。

### 3. 零 Token 实时自检指令

管理员在目标聊天窗口中发送：

- `/mcp_scope`：以当前真实身份检测本会话命中的规则、放行的 MCP、被屏蔽的 MCP，以及「已配置但未连接/名称不一致」的拼写提示；
- `/mcp_scope member`（别名 `/mcpscope`）：模拟普通成员身份检测当前会话，快速验证 `require_admin` 门控是否生效。

---

## 📚 官方技术文档中心

| 模块名称 | 说明与技术细节 | 链接 |
| :--- | :--- | :--- |
| <b>系统架构设计（中文）</b> | 钩子拦截时机、路由与门控算法、三层 MCP 识别与契约 | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| <b>Architecture Design (EN)</b> | Hook timing, routing algorithm, 3-layer detection, contract | [docs/ARCHITECTURE.en.md](docs/ARCHITECTURE.en.md) |
| <b>配置 Schema 清单</b> | 全部插件配置项类型、默认值与说明 | [_conf_schema.json](_conf_schema.json) |
| <b>插件市场清单</b> | AstrBot 插件元数据与版本声明 | [metadata.yaml](metadata.yaml) |

---

## 🤝 贡献与维护

- <b>维护者</b>：[ToruOlenyeva](https://github.com/ToruOlenyeva)
- 欢迎通过 Issue 与 Pull Request 提交规则匹配增强、诊断体验改进或文档完善。

## 📄 开源协议

本项目基于 [<b>MIT License</b>](LICENSE) 开源。
