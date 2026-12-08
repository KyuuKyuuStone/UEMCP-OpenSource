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

## 截图清单（已备 10 张，1920×1080，位于 `assets/fab/screenshots/`）

1. `01-tools-and-actor-edit.png` — 发行包 server 的 tools/list（29 工具，`--policy full`）+ 一次
   `ue_actor_edit` 批量搭场景的请求/响应（真实 payload）。
2. `02-editor-scene.png` — MCP 搭出的彩色场景在编辑器视口中的真实截图（`ue_viewport_capture`
   `target=level_viewport`，`hideEditorUI=true`）。
3. `03-pie-umg.png` — **PIE 真实游戏画面含 UMG HUD**（HUD 文本经 `ue_umg_runtime set_text`
   运行时刷新；天空/光照/机位均由 MCP 调用搭建）。
4. `04-runtime-animation.png` — `ue_runtime_query action=animation` 的 live 状态机返回
   （PIE 中 `TutorialAnimationBlueprint_C` 机器 0 当前状态 `Static`）。
5. `05-capture-proof.png` — `ue_viewport_capture` 返回元数据（path/sha256/stats）+ 返回 PNG
   打开对照，证明截图=所见。
6. `06-gates-audit.png` — 活体会话 `bridge-settings.json`（`allowReflection:false`）+
   `Saved/UEMCP/rpc-requests.jsonl` 审计尾行。
7. `07-mod-editor.jpg` — 第三方演示工程城堡擂台编辑器全景（game view 高分辨率截图，
   原生 1920×1080；双角色 idle 姿态，无编辑器 gizmo/图标）。
8. `08-mod-pie.jpg` — 同工程 PIE 真实战斗帧含 UMG HUD（血条/计时器/ROUND），
   原生 2549×1309 经 LANCZOS 缩小至 1920×1080。
9. `09-mod-runtime.png` — `ue_runtime_query` 逐字 JSON 证据卡。
10. `10-mod-loop.png` — pie→input→runtime→capture 闭环 meta 卡。

规格说明：缩略图用 `banner-1920x1080.png`（Fab 缩略图最低 1920×1080，cover-1024 不达标）；
03 为 PIE 原生真帧（1280×723）经 LANCZOS 放大至 1920×1080 以满足商店分辨率规格，内容未改动；
07 原生 1920×1080 无缩放，PNG 3.77MB 超 Fab 3MB 限故存 JPG；08 为缩小（画质无损）存 JPG。
再生成：`python assets/fab/make-screenshots.py live`（需一次性验证工程的活体桥接）→
`python assets/fab/make-screenshots.py tools` → `python assets/fab/render-fab-cards.py`。
原始请求/响应留证在 `assets/fab/payloads/`（无令牌、无敏感信息）。

Mod 截图 07–10 来源：第三方演示工程 `jieTuYongDe`（UE 5.7，地图 `/Game/Maps/FabShowcase`），
素材包 ModularFantasyCastle / RPGHeroSquad / UI_Template（授权自查见交付文档）。
演示工程**不随商品分发**；商品描述已加演示免责声明（截图为引擎真帧、插件零美术资产）。

## 上架步骤（维护者账号）

1. Fab 卖家后台 → 新建产品 → Tools 类 → 填上表基本信息与长短描述。
2. 上传 cover-1024.png / banner-1920x1080.png / Icon128.png + 上述 10 张截图。
3. **分发方式：文件上传到 Fab，由平台分发**（官方规则：UE 格式上传含插件文件夹的 .zip，
   每个引擎版本单独添加；外链只能作为描述里的补充资源，不能作分发方式）。
   上传包已备好：`assets/fab/upload/UEMCPBridge-5.4-fab.zip` / `-5.7-fab.zip` / `-5.8-fab.zip`
   （= Release 插件包 + `UEMCPBridge/Server/uemcp-server/` 解包文件夹 + `Server/INSTALL.md`；Fab UE 格式禁内嵌 .tgz，故 server 以文件夹内置，`npm i -g ./UEMCPBridge/Server/uemcp-server` 离线安装，
   再生成 `python assets/fab/make-upload-zips.py`）。描述里可附 GitHub Release 链接作补充。
4. **代码插件自动编译**：Fab 会对上传的代码插件按所选引擎版本自动构建；失败会退回 draft 并给
   错误。UEMCPRuntime 已在本地 5.4.4 / 5.7.4 / 5.8.4 编译+活体验证；若 Fab 构建机报错按日志修后重传。
   **TRC 整改（2026-12-08 首轮审核退回）**：① 补最新引擎 5.8 项目版本（审核硬性要求）；
   ② `.uplugin` 模块加 `PlatformAllowList:["Win64"]`；③ 全部源码/头文件加
   `Copyright (c) 2026 KyuuKyuuStone` + SPDX 头（server dist 经 tsup banner / stamp-dts）。
5. 声明：独立社区工具，与 Epic 无关联（README 商标声明同文）；MIT 仅覆盖项目代码。
6. 提交审核；审核问答备料见下节。

## 审核备料（提交时主动写进描述/备注，别等审核问）

- **Node 依赖主动说明**：桥接核心是纯 Python（引擎自带 PythonScriptPlugin）；MCP Server 需
  独立运行 Node.js ≥ 20，安装包为离线包、已随插件包内置（`UEMCPBridge/Server/uemcp-server/` 文件夹），安装不访问
  npm registry（`npm i -g ./UEMCPBridge/Server/uemcp-server`）。英文一句：*The bridge core is pure Python; the MCP server requires a separate
  Node.js ≥ 20 runtime. Its offline package folder ships inside the plugin zip and installs
  without contacting the npm registry.*
- 引擎支持：UE 5.4.x / 5.7.x（实测 5.4.4 / 5.7.4，双引擎活体全链路）。
- C++ 首载编译：可选模块 UEMCPRuntime 随 Source 分发、首载编译；纯 BP 工程也会编译插件模块；
  缺失时相关动作报 `CAPABILITY_UNAVAILABLE`，资产级操作仍纯 Python 可用。
- 安全模型：默认只读；写/控制台/Python/反射逐项显式开启（Server 策略 × Bridge 配置双门）；
  反射默认关（5.7 崩溃风险）；全部调用留审计；不支持的操作给错误/原因码，绝不静默空成功。
- 商标：README 顶部免责声明同文放入描述。