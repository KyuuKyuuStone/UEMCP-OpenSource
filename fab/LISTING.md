# UEMCP — Fab 上架材料（v0.2.0）

状态：材料就绪，**未上架**（上架需用维护者 Fab 账号操作）。
媒体：`assets/fab/banner-1920x1080.png`（16:9）、`assets/fab/cover-1024.png`（方形）、
插件图标 `UEMCPBridge/Resources/Icon128.png`（128×128，同源猫头鹰 identity）。
再生成：`python assets/render-fab-media.py`。

## 基本信息

| 字段 | 值 |
| --- | --- |
| 名称 (EN) | UEMCP – MCP Bridge for Unreal Editor |
| 名称 (CN) | UEMCP – Unreal 编辑器 MCP 桥接 |
| 类别 | Tools / Programming（编辑器工具） |
| 价格 | Free |
| 许可 | MIT（仅项目代码；不含 UE 引擎与用户资产） |
| 支持引擎 | UE 5.4 / 5.7（实测 5.4.4 / 5.7.4） |
| 形态 | 编辑器插件（Python 核心 + 可选 C++ 模块 UEMCPRuntime，首载编译）+ 独立 MCP Server（Node ≥ 20） |
| 源码/文档/Issue | https://github.com/KyuuKyuuStone/UEMCP-OpenSource |
| 发布包 | GitHub Release v0.2.0（UEMCPBridge-5.4.zip / UEMCPBridge-5.7.zip / uemcp-server-0.2.0.tgz / SHA256SUMS.txt） |

## 短描述 (EN, ≤160 chars)

Client-agnostic MCP bridge for the UE 5.4/5.7 editor: let any AI client build scenes, manage assets, and verify gameplay in PIE. 29 tools, gated & audited.

## 短描述 (CN)

客户端无关的 UE 5.4/5.7 编辑器 MCP 桥接：让任意 AI 客户端搭场景、管资产、并在 PIE 中验证玩法。29 个工具，双向门禁+审计。

## 长描述 (EN)

UEMCP turns the Unreal Editor that is currently open into a tool surface for any MCP client
(Claude Code, Cursor, or your own HTTP/stdio client). It is editor-only and local-first:
the bridge binds to 127.0.0.1, every write is gated on both the server policy and the bridge
settings, and every call is audited.

What your AI agent can do with it:

- Build and edit scenes: batch actor spawn/transform/delete with transactions and real rollback,
  level open/save/new, viewport camera control.
- Run the asset pipeline: search with dependencies, structured read-only metadata, create/import/
  rename/move/copy/delete/save with existence pre-checks (no modal dialogs blocking the editor).
- Materials: instance parameters, node-graph introspection and validated pin wiring.
- Blueprints: structure inspection, compile, and whitelisted graph-node editing
  (add/connect/disconnect/delete) behind a double gate.
- UMG: WidgetBlueprint asset lifecycle and widget-tree editing, plus live refresh/spawn of
  displayed widgets during PIE.
- Verify gameplay without packaging: real PIE start/stop, key/mouse injection with input-target
  diagnostics, live runtime queries (actors, widgets, animation state machines), and captures of
  the actual displayed game frame including UMG.
- Animation reads: AnimSequence/Skeleton/BlendSpace/AnimMontage metadata and AnimGraph/state machines.
- Safe configuration: whitelisted project-settings and primitive property writes with read-back
  verification; pre-pack readiness checks; bounded event waits; console output capture.

Honesty is a design rule: unsupported operations return explicit errors or reason codes — never a
silent empty success. Without the optional C++ module the affected actions degrade to
CAPABILITY_UNAVAILABLE while asset-level work stays pure Python.

Verified live on UE 5.4.4 and 5.7.4 with full end-to-end loops; 41 offline Python self-checks,
96 TypeScript tests and a 90-case server smoke suite ship with the source.

## 长描述 (CN)

UEMCP 把**当前打开的 Unreal 编辑器**变成任意 MCP 客户端（Claude Code、Cursor 或自研 HTTP/stdio
客户端）的工具面。仅编辑器、本地优先：桥接只绑定 127.0.0.1，所有写操作受 Server 策略 × Bridge
配置双向门禁，全部调用留审计。

AI 客户端可以用它：搭场景/批量摆 Actor（事务+真回滚）、关卡打开/保存/新建；资产检索+依赖、
结构化只读元数据、创建/导入/改名/移动/复制/删除/保存（存在性预检，不弹覆写框）；材质实例参数与
节点图读+校验连线；蓝图结构查询/编译/白名单节点编辑（双门）；UMG 资产生命周期+控件树编辑+PIE
运行时刷新；**不打包验证玩法**：真 PIE 启停、键鼠注入（带输入目标诊断）、运行时 actors/widgets/
动画状态机查询、真实游戏画面截图（含 UMG）；动画资产与 AnimGraph 只读；白名单工程配置/属性安全写
（回读校验）、打包前校验、有界事件等待、控制台输出捕获。

诚实是设计红线：不支持的操作明确报错或给原因码，绝不静默空成功。缺可选 C++ 模块时相关动作报
CAPABILITY_UNAVAILABLE，资产级操作仍纯 Python 可用。

已在 UE 5.4.4 / 5.7.4 活体全链路验证；随源码附 41 个离线 Python 自检、96 个 TS 测试、90 项 server 冒烟。

## 特性 bullets（商店页）

- 29 MCP tools / 30 RPC methods, client-agnostic (stdio / Streamable HTTP / legacy SSE)
- PIE runtime verification loop: real play session, input injection, live state queries, true-frame capture
- Asset pipeline + material graph + blueprint node editing + UMG editor & runtime
- Double-gated writes, audit log, rate limits, atomic rollback, reason codes everywhere
- UE 5.4 & 5.7, live-verified on both; Python core + optional C++ module
- Free & MIT; full source, self-checks and an AI-agent usage guide included

## 技术细节 / 要求

- UE 5.4.x 或 5.7.x + PythonScriptPlugin + EditorScriptingUtilities（引擎自带）
- 可选 C++ 模块首载编译：需对应引擎 C++ 工具链；纯 BP 工程也会编译插件模块
- MCP Server：Node.js ≥ 20；离线 tgz 安装，不访问 npm registry
- 默认只读策略；写/控制台/Python/反射逐项显式开启；反射默认关（5.7 崩溃风险）
- 仅编辑器进程；不解析离线 .uasset；不驱动打包后游戏

## 截图清单（建议 5–8 张，1920×1080）

1. MCP 客户端 tools/list 29 工具 + 一次 actor.edit 调用（终端/客户端界面）。
2. 编辑器场景：由 MCP 搭建的彩色场景（可用 UEMCPVerify 工程摆色块+灯光）。
3. PIE 真实画面截图（含 UMG HUD）——`Saved/UEMCP/captures/` 现成产物。
4. runtime.query animation 返回（状态机 live 状态）JSON 截图。
5. viewport.capture 返回 + 图像对照（证明截图=玩家所见）。
6. 门禁/审计：bridge-settings + audit jsonl 片段。
7. 打包成品玩法画面（Snake3D / Fighter2D / RGB 游戏截图，证明闭环产出）。

现成素材位置：`C:/UE5_P/5.7/UEMCPVerify/Saved/UEMCP/captures/`、
`C:/UE5_P/5.4/UEMCPVerify54/Saved/UEMCP/captures/`（PIE 真帧）；
其余需按清单补拍（一次性工程内操作，不碰载体游戏资产）。

## 上架步骤（维护者账号）

1. Fab 卖家后台 → 新建产品 → Tools 类 → 填上表基本信息与长短描述。
2. 上传 cover-1024.png / banner-1920x1080.png / Icon128.png + 截图清单产物。
3. 分发方式：链接到 GitHub Release v0.2.0 附件（或按 Fab 要求上传 zip 包）。
4. 声明：独立社区工具，与 Epic 无关联（README 商标声明同文）；MIT 仅覆盖项目代码。
5. 提交审核；审核问答备料：引擎版本支持、C++ 首载编译说明、默认只读安全模型。