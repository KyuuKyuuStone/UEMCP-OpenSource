# UEMCP — Fab 上架材料（v0.2.0）

状态：材料就绪（第二轮 TRC 整改已完成），**未上架**（上架需用维护者 Fab 账号操作）。
媒体：`assets/fab/banner-1920x1080.png`（16:9）、`assets/fab/cover-1024.png`（方形）、
插件图标 `UEMCPBridge/Resources/Icon128.png`（128×128，同源猫头鹰 identity）。
再生成：`python assets/render-fab-media.py`。

## 基本信息

| 字段 | 值 |
| --- | --- |
| 名称 (EN) | UEMCP - MCP Bridge for Unreal Editor |
| 名称 (CN) | UEMCP – Unreal 编辑器 MCP 桥接 |
| 类别 | Tools / Programming（编辑器工具） |
| 价格 | Free（Fab 标准许可，免费） |
| 支持引擎 | UE 5.4 / 5.7 / 5.8（实测 5.4.4 / 5.7.4 / 5.8.4） |
| 形态 | 编辑器代码插件：Python 桥接核心 + 可选 C++ 模块 `UEMCPRuntime`（首载编译）；MCP Server（Node ≥ 20）为**独立的免费外部依赖**，不随商品包分发 |
| 源码/文档/Issue | https://github.com/KyuuKyuuStone/UEMCP-OpenSource |
| 发布包 | `assets/fab/upload/UEMCPBridge-{5.4,5.7,5.8}-fab.zip`（= Release 插件包，逐版本注入 EngineVersion） |

> **商品文本不得出现任何许可名称**（Fab TRC 第二轮：产品内不得含外部 EULA/许可内容）。
> 仓库根 `LICENSE` 只留在源码仓库，不进商品包；源码头只保留版权行，去掉了 SPDX 行。

## 短描述 (EN, ≤160 chars)

Client-agnostic MCP bridge for the UE 5.4/5.7/5.8 editor: let any AI client build scenes, manage assets, and verify gameplay in PIE. 29 tools, gated and audited.

## 短描述 (CN)

客户端无关的 UE 5.4/5.7/5.8 编辑器 MCP 桥接：让任意 AI 客户端搭场景、管资产、并在 PIE 中验证玩法。29 个工具，双向门禁+审计。

## 长描述 (EN) — 提交到 Fab 的版本（分段 + 项目符号）

UEMCP turns the Unreal Editor you already have open into a tool surface for any MCP client
(Claude Code, Cursor, or your own HTTP/stdio client).

Editor-only and local-first: the bridge binds to 127.0.0.1, every write is gated on both the
server policy and the bridge settings, and every call is audited.

What your AI agent can do with it

- Build and edit scenes: batch actor spawn / transform / delete with transactions and real
  rollback, level open / save / new, viewport camera control.
- Run the asset pipeline: search with dependencies, structured read-only metadata,
  create / import / rename / move / copy / delete / save with existence pre-checks (no modal
  dialogs blocking the editor).
- Materials: instance parameters, node-graph introspection and validated pin wiring.
- Blueprints: structure inspection, compile, and whitelisted graph-node editing
  (add / connect / disconnect / delete) behind a double gate.
- UMG: WidgetBlueprint asset lifecycle and widget-tree editing, plus live refresh and spawn of
  displayed widgets during PIE.
- Verify gameplay without packaging: real PIE start/stop, key and mouse injection with
  input-target diagnostics, live runtime queries (actors, widgets, animation state machines),
  and captures of the actual displayed game frame including UMG.
- Animation reads: AnimSequence / Skeleton / BlendSpace / AnimMontage metadata and AnimGraph
  state machines.
- Safe configuration: whitelisted project-settings and primitive property writes with read-back
  verification, pre-pack readiness checks, bounded event waits, console output capture.

29 MCP tools / 30 RPC methods, client-agnostic (stdio, Streamable HTTP, legacy SSE).

Honesty is a design rule: unsupported operations return explicit errors or reason codes - never
a silent empty success. Without the optional C++ module UEMCPRuntime the affected actions
report CAPABILITY_UNAVAILABLE while asset-level work stays pure Python.

Requirements

- Unreal Engine 5.4, 5.7 or 5.8 (one package per engine version).
- The engine plugins PythonScriptPlugin and EditorScriptingUtilities must be enabled in your
  project.
- Node.js 20 or newer for the MCP server.
- The optional C++ module UEMCPRuntime compiles on first editor load and needs the matching
  engine C++ toolchain.

Setup

1. Unzip the plugin folder into your project's Plugins folder.
2. Install the MCP server (free download, separate from this package):
   npm i -g ./uemcp-server-0.2.0.tgz
   from https://github.com/KyuuKyuuStone/UEMCP-OpenSource/releases/tag/v0.2.0
3. Launch the editor and point any MCP client at http://127.0.0.1:18777/mcp
   (or run uemcp --transport stdio).

The default policy is read-only; write, console, Python and reflection capabilities are
explicit opt-ins on both the server and the bridge.

Verification

Live-verified on Windows with UE 5.4.4, 5.7.4 and 5.8.4. The source repository also carries
41 offline Python self-checks, 96 TypeScript tests and a 90-case server smoke suite.

Source, documentation and issue tracker:
https://github.com/KyuuKyuuStone/UEMCP-OpenSource

About the screenshots

The store images are real editor-viewport captures and real PIE frames driven by UEMCP inside
a third-party demo project (genuine engine frames, not renders or mock-ups). The plugin itself
ships no art, audio or animation assets, and the demo project is not included.

Credits for the demo screenshot content: "Modular Fantasy Castle" by Forge of Fantasy
(Creative Commons Attribution 4.0, https://creativecommons.org/licenses/by/4.0/), used
unmodified; "RPG Hero Squad PBR Polyart" by Dungeon Mason.

Unreal and Unreal Engine are trademarks or registered trademarks of Epic Games, Inc. in the
United States and elsewhere. This project is an independent, community-developed tool and is
not affiliated with, endorsed by, or sponsored by Epic Games, Inc.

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

要求：UE 5.4 / 5.7 / 5.8（每个引擎版本一个包）；工程需启用引擎插件 `PythonScriptPlugin` 与
`EditorScriptingUtilities`；MCP Server 需 Node.js ≥ 20，从项目 GitHub Releases 免费下载后
`npm i -g ./uemcp-server-0.2.0.tgz` 安装（不随本商品包分发）；可选 C++ 模块 `UEMCPRuntime`
首载编译，需对应引擎 C++ 工具链。

诚实是设计红线：不支持的操作明确报错或给原因码，绝不静默空成功。缺可选 C++ 模块时相关动作报
CAPABILITY_UNAVAILABLE，资产级操作仍纯 Python 可用。默认只读；写/控制台/Python/反射逐项显式开启。

已在 Windows + UE 5.4.4 / 5.7.4 / 5.8.4 活体验证；源码仓库另附 41 个离线 Python 自检、96 个 TS
测试与 90 项 server 冒烟。

截图说明：商店图为第三方演示工程中由 UEMCP 驱动的真实编辑器视口截图与真实 PIE 帧（引擎真帧，
非渲染图）；插件本身不含任何美术/音频/动画资产，演示工程不随商品分发。演示截图素材署名：
"Modular Fantasy Castle" by Forge of Fantasy（CC-BY 4.0，未改动）；"RPG Hero Squad PBR Polyart"
by Dungeon Mason。

## 特性 bullets（商店页）

- 29 MCP tools / 30 RPC methods, client-agnostic (stdio / Streamable HTTP / legacy SSE)
- PIE runtime verification loop: real play session, input injection, live state queries, true-frame capture
- Asset pipeline + material graph + blueprint node editing + UMG editor & runtime
- Double-gated writes, audit log, rate limits, atomic rollback, reason codes everywhere
- UE 5.4, 5.7 & 5.8, live-verified; Python core + optional C++ module
- Full source, self-checks and an AI-agent usage guide in the public repository

## 技术细节 / 要求（写入 Fab「额外信息」）

- 代码插件：Python 桥接核心（`Content/Python`）+ 1 个可选 C++ 编辑器模块 `UEMCPRuntime`（1 UCLASS）；
  商品包不含任何美术/音频/动画资产。
- **MCP Server 不随本商品包分发**：`@uemcp/server`（Node.js ≥ 20）是独立免费软件包，用户从项目
  GitHub Releases 下载后用 npm 安装。
- **商品包不再分发任何第三方代码**：server 依赖的 Node.js 与 npm 包（`@modelcontextprotocol/sdk`、
  `express`、`zod`、`zod-to-json-schema`）由用户自行安装。
- 需启用引擎插件：`PythonScriptPlugin`、`EditorScriptingUtilities`（引擎自带）。
- Windows 活体验证：UE 5.4.4 / 5.7.4 / 5.8.4；代码平台中立，macOS / Linux 未做活体验证。
- 源码与文档：https://github.com/KyuuKyuuStone/UEMCP-OpenSource
- 演示截图素材署名（见上）；演示工程本身不属于本商品。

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

1. Fab 卖家后台 → 编辑产品 → 按上文更新描述与「额外信息」（分段、项目符号；不出现任何许可名称）。
2. 媒体沿用已上传的 cover/banner/Icon128 + 10 张截图（无需重传）。
3. **分发方式：文件上传到 Fab，由平台分发**（UE 格式上传含插件文件夹的 .zip，每个引擎版本单独一条）。
   上传包：`assets/fab/upload/UEMCPBridge-5.4-fab.zip` / `-5.7-fab.zip` / `-5.8-fab.zip`
   （= Release 插件包；**三个版本都要替换**，首轮只新增了 5.8）。
   再生成：`python assets/fab/make-upload-zips.py`（内含自校验：无 LICENSE / 无 SPDX / 无 Tests /
   无 Server / Python 仅在 `Content/Python` / `Config/FilterPlugin.ini` 必含）。
4. **代码插件自动编译**：Fab 会按所选引擎版本自动构建；失败会退回 draft 并给错误日志。
   UEMCPRuntime 已在本地 5.4.4 / 5.7.4 / 5.8.4 编译 + 活体验证。
5. **TRC 整改记录**
   - 第一轮（2026-12-08）：① 补最新引擎 5.8 版本；② `.uplugin` 模块加 `PlatformAllowList:["Win64"]`；
     ③ 全部源码/头文件加 `Copyright (c) 2026 KyuuKyuuStone` 版权头。→ 第二轮已 Pass。
   - 第二轮（2026-12-10）：① 描述重排版并修正不实说法；② 去掉包内 `LICENSE` 与全部 SPDX 头、
     商品文本不再出现许可名称；③ 不再分发 `Tests/`（Python 只能在 `Content/Python`）与
     `Server/`（第三方内容须在明确标记目录）；④ 新增 `Config/FilterPlugin.ini` 声明随包文档；
     ⑤ 剪掉 `Tests/.pytest_cache` 等本地缓存目录；⑥ 商品页写明必需的引擎插件。→ 第三轮已 Pass。
   - 第三轮（2026-12-11）：① 随包文档补英文版 `README-EN.md`（审核要求文档必须有英文版）；
     ② 新增 `Source/ThirdParty/README.md`——直接位于 `Source/` 下的明确标记目录，声明本插件
     **不分发任何第三方代码**并列出由用户自行安装的外部依赖；两者均写入 `FilterPlugin.ini`
     与打包自校验。第三方软件表单已于 2026-12-11 重交（5 条：Node.js 20.x、
     `@modelcontextprotocol/sdk` 1.32.x、express 4.21.x、zod 3.25.x、zod-to-json-schema 3.24.x），
     每条描述均写明"不包含在商品文件内、由用户自行安装、不与插件链接、不回传数据"；回执：您的回复已记录。
6. 声明：独立社区工具，与 Epic 无关联（README 商标声明同文）。
7. 提交审核（自动发布 → 确认）；审核问答备料见下节。

## 审核备料（提交时主动写进描述/备注，别等审核问）

- **依赖主动说明**：桥接核心是纯 Python（引擎自带 `PythonScriptPlugin`）；工程还需启用
  `EditorScriptingUtilities`。MCP Server 需独立 Node.js ≥ 20 运行时，**不随本商品包分发**，
  从项目 GitHub Releases 免费下载后 `npm i -g ./uemcp-server-0.2.0.tgz` 安装。
  英文一句：*The bridge core is pure Python; the MCP server requires a separate Node.js >= 20
  runtime and is a free download from the project's GitHub releases (not bundled in this package).*
- 引擎支持：UE 5.4.x / 5.7.x / 5.8.x（实测 5.4.4 / 5.7.4 / 5.8.4）。
- C++ 首载编译：可选模块 `UEMCPRuntime` 随 Source 分发、首载编译；纯 BP 工程也会编译插件模块；
  缺失时相关动作报 `CAPABILITY_UNAVAILABLE`，资产级操作仍纯 Python 可用。
- 安全模型：默认只读；写/控制台/Python/反射逐项显式开启（Server 策略 × Bridge 配置双门）；
  反射默认关（5.7 崩溃风险）；全部调用留审计；不支持的操作给错误/原因码，绝不静默空成功。
- 商标：README 顶部免责声明同文放入描述。
- 第三方软件声明：商品包不再分发第三方代码；server 依赖的 Node.js 与 npm 包由用户安装。
  若审核要求，可在第三方软件表单中按「依赖而非分发」更新条目。
