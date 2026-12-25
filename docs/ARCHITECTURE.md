[English](ARCHITECTURE.en.md) | [简体中文](ARCHITECTURE.md)

# 技术架构设计 (Architecture)

## 1. 核心架构与钩子拦截时机

`astrbot_plugin_mcp_scope_guard` 面向 <b>AstrBot (`>=4.11.0`)</b> 插件生态设计，仅依赖 Python 标准库（`fnmatch`）与 AstrBot 原生插件 API，通过单个高优先级请求钩子 `on_llm_request(priority=100)` 在发往大模型前就地裁剪 `req.func_tool.tools`：

```mermaid
flowchart TD
    E["AstrMessageEvent + ProviderRequest"] --> H["guard_mcp_tools (priority=100)"]
    H --> R["_evaluate_route(umo, is_admin)"]
    R --> T["filter_toolset(req.func_tool, umo, is_admin)"]
    T --> D["_tool_mcp_server(tool) 三层来源识别"]
    D -->|"srv is None (内置/插件工具)"| K["无条件保留"]
    D -->|"srv in allowed"| K
    D -->|"srv not in allowed"| X["从本轮请求中剔除"]
```

- <b>单次请求级隔离</b>：仅修改当前请求传入的 `req.func_tool.tools` 列表引用，不修改全局 `llm_tool_manager` 注册表，不同聊天窗口并发调用互不干扰。
- <b>安全空值兜底</b>：`req` 或 `req.func_tool` 为空时直接返回；`event.is_admin()` 缺失时按 `False`（非管理员）处理，遵循最小权限原则。

---

## 2. 路由裁决与管理员门控算法

`_evaluate_route(umo, is_admin)` 按严格顺序执行两阶段裁决：

1. <b>有序会话规则匹配（First-Match Wins）</b>：
   - 按配置列表 `session_rules` 从上到下遍历；
   - 跳过非字典项或 `umo` 去空白后为空的无效规则；
   - 若规则开启 `require_admin`（默认 `True`）且当前发言者非管理员，则跳过本条继续向下匹配，避免将高权限规则意外阻断普通成员的后续规则；
   - 使用大小写敏感的 `fnmatch.fnmatchcase(umo, pattern)` 匹配精确 UMO 或通配符模式，命中即刻返回规范化后的允许集合（`set[str]`）及来源描述。
2. <b>默认策略回落（Fallback Policy）</b>：
   - `deny_all`：返回空集合 `set()`，屏蔽全部 MCP 服务器；
   - `allow_list`：返回 `default_mcps` 规范化集合（留空等价于屏蔽全部 MCP）；
   - `allow_all`（默认）：返回 `None`，表示不裁剪任何工具。

---

## 3. MCP 服务器三层来源识别机制

不同版本的 AstrBot 与 MCP 适配器对工具对象的归属字段略有差异，`_tool_mcp_server(tool)` 采用三层递增回退策略确保稳定识别：

1. <b>第一层（`resource_ref` 标准引用）</b>：检查 `tool.resource_ref.source == "mcp"` 且 `source_id` 非空时直接返回 `str(source_id)`。
2. <b>第二层（`mcp_server_name` 属性）</b>：若存在非空 `tool.mcp_server_name`，直接返回该名称。
3. <b>第三层（`mcp__<server>__<tool>` 命名约定）</b>：若工具名以 `mcp__` 开头并可拆分为至少 3 段（`name.split("__", 2)`），提取第 2 段 `<server>` 作为服务器名。
4. <b>非 MCP 工具放行</b>：以上均未命中时返回 `None`，`filter_toolset` 将其视作 AstrBot 内置函数或其他普通插件工具，始终保留。

---

## 4. 配置契约与零 Token 诊断接口

| 组件 / 配置项 | 类型与默认值 | 职责与行为说明 |
| :--- | :--- | :--- |
| `default_policy` | `string`（`"allow_all"`） | 未命中规则时的回落策略：`allow_all` / `allow_list` / `deny_all` |
| `default_mcps` | `list[str]`（`[]`） | 仅 `allow_list` 模式生效，声明默认暴露的 MCP 服务器名 |
| `session_rules` | `template_list`（`[]`） | 每项含 `name`、`umo`、`mcps`、`require_admin`（默认 `True`） |
| `/mcp_scope`（别名 `/mcpscope`） | 管理员指令 | 输出当前 UMO、身份、命中来源、放行/屏蔽列表及未连接名称告警，零 Token 消耗 |
| `/mcp_scope member` | 管理员指令参数 | 支持 `member` / `user` / `nonadmin` / `普通`，以非管理员视角演练当前会话路由结果 |
