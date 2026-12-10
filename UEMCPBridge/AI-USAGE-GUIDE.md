# UEMCPBridge 给 AI 的使用说明（v0.2.0 · UE 5.4 / 5.7）

本文件面向**接手做游戏/场景任务的 AI agent**。读完即可独立安装、连接、调用插件，并避开已知坑。
配套：`UEMCPBridge-5.7.zip`（插件本体）、`uemcp-server-0.2.0.tgz`（MCP server）、`README.md`（完整契约）、`COMPAT-UE57.md`（5.7 兼容性）。

---

## 0. 一句话架构

插件 = **编辑器内 Python bridge（HTTP JSON-RPC）** + **可选 C++ 模块 UEMCPRuntime**（PIE 控制/输入注入/运行时查询/PIE 截图/材质图）。
外部 AI 通过 **MCP server（uemcp）** 或**直接 HTTP RPC** 驱动编辑器。

**正确分工（实证结论，务必遵守）：**
- **MCP/bridge 负责**：搭场景、摆 actor、导资产、建材质/改参数、关卡保存、编辑器侧 UMG 资产编辑、PIE 截图与运行时读取、日志/自检。
- **C++/Blueprint 负责**：运行时玩法逻辑、运行时 UMG 控件树与菜单流程。**打包后的游戏没有编辑器 Python**，玩法必须 C++/BP。
- 不要试图用 bridge 写运行时 gameplay；也不要用 C++ 重做 bridge 已能做的场景搭建。

---

## 1. 安装（UE 5.7 或 5.4）

1. 解压 `UEMCPBridge-5.7.zip`，把 `UEMCPBridge/` 整个放进 `<你的工程>/Plugins/UEMCPBridge/`。
2. 工程 `.uproject` 的 `Plugins` 里启用：`UEMCPBridge`、`PythonScriptPlugin`、`EditorScriptingUtilities`。
3. 启动编辑器。首次加载会**编译 C++ 模块 UEMCPRuntime**（需要本机有对应引擎的 C++ 编译环境；纯 BP 工程也会编译插件模块）。
4. bridge 随编辑器自动启动，写发现文件：`~/.uemcp/bridge.json`（含 `pid / port / url / token / pluginVersion`）。
   - **每次编辑器重启 pid/port/token 都会轮换**：每个会话开始先重读 `bridge.json`，不要缓存旧 token。
   - **直连 RPC 前先验活**：确认 `pid` 进程存在且 `port` 在监听（编辑器被强杀/崩溃会留下陈旧文件；MCP server 会自动 pid/health 校验跳过，直连脚本需自行检查）。
5. 门禁配置：`<工程>/Saved/UEMCP/bridge-settings.json`，例如
   `{"allowWrite": true, "allowExec": true, "allowConsole": true}`。
   - **改动需重启编辑器生效**（启动时加载）。
   - `allowReflection` 默认 **false**：`object.call/object.reflect` 在 UE 5.7 可能崩溃编辑器，仅故意诊断时开启。

## 2. 连接（二选一）

**A. MCP server（推荐，工具语义完整）**
```bash
npm i -g ./uemcp-server-0.2.0.tgz      # 或解压后 node dist/index.js
uemcp-server --policy full --allow-exec --allow-console \
  --bridge-url http://127.0.0.1:18778 --bridge-token <bridge.json 的 token>
```
不传 `--bridge-url/--bridge-token` 时 server 会自动读 `~/.uemcp/bridge.json` 发现 bridge。
**注意：没有 `--allow-write` 参数**（那是测试 mock-bridge 的旗标）。写权限 = server `--policy standard|full` **加上** bridge 侧 `allowWrite:true`，两边都要开；`--allow-exec/--allow-console` 只控制 Python/控制台两个高危面。

**B. 直接 HTTP RPC（无 MCP 客户端时）**
```python
import json, urllib.request
cfg = json.load(open(os.path.expanduser("~/.uemcp/bridge.json")))
def call(method, params=None):
    body = json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or {}}).encode()
    req = urllib.request.Request(cfg["url"]+"/rpc", data=body, headers={
        "Content-Type":"application/json", "X-UEMCP-Token":cfg["token"]})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())
# 成功: resp["result"] = {"ok":true,"data":{...},"warnings":[...],"meta":{...}}
# 失败: resp["error"]  = {"code":...,"data":{"errorCode":...,"details":{...}}}
```

## 3. 工具目录（29 个）与 0.2.0 新增

| 工具 | 用途 |
| --- | --- |
| ue_editor_status | 编辑器/PIE/关卡/策略/能力总览 |
| ue_actor_query | 查 actor（坐标/类/组件） |
| ue_actor_edit | 改 actor：spawn/删除/变换（需 allowWrite，批量真回滚） |
| ue_level_control | 关卡 open/save/new（写需 allowWrite） |
| ue_asset_search | 资产检索+依赖 |
| ue_material_params | 材质实例参数 list/get/set/create_instance |
| **ue_material_graph** 🆕 | 材质节点图 nodes/pins + 校验式 connect |
| **ue_animation_inspect** 🆕 | 动画资产 introspection：AnimSequence/Skeleton/BlendSpace/AnimMontage（帧数/帧率/notifies/骨骼树/轴/采样/section/slot 需 C++ 模块，缺失给原因码） |
| **ue_animation_blueprint** 🆕 | AnimBlueprint introspection：targetSkeleton + AnimGraph 节点/状态机（需 C++ 模块）；variables 受保护给原因码 |
| **ue_runtime_query** 🆕 | PIE 运行时 actors/actor_state/widgets/widget_tree/**animation**（动画状态：AnimInstance/蒙太奇+位置+速率+section/曲线/状态机当前状态） |
| ue_viewport_capture | 截图；**target=pie 现为真实游戏画面(含UMG)** 🆕修复；返回 `captureTarget` 窗口标识；`strictSize:true` 尺寸不符→错误 🆕R4 |
| ue_console_command | 白名单控制台（LiveCoding.Compile 已放行）；`captureOutput:true` 捕获同步输出 🆕R4 |
| ue_python_exec | 编辑器 Python（注入 `uemcp` 助手，含 `pie_world()`/`editor_world()` 🆕R4） |
| ue_blueprint | 蓝图查询/编译 |
| ue_pie_control | 真 PIE start/stop/restart/status |
| ue_input | PIE 键鼠注入；`action:context` 只读输入目标诊断 🆕R4；注入返回体带 context+送达≠消费警告 |
| ue_umg_control | WidgetBlueprint 资产级 CRUD + 树编辑 |
| ue_reflect | 通用反射 object.reflect（默认关，5.7 慎开） |
| ue_call_function | 通用函数调用 object.call（默认关，5.7 慎开） |
| ue_log_query | 日志检索（可_read 打包成品 log） |
| ue_project_check | 打包前校验 |
| **ue_asset_detail** 🆕B3 | 任意资产结构化只读元数据：类/包名/diskSize + 属性（C++ ExportText）+ 依赖/引用；缺模块给原因码 |
| **ue_project_settings** 🆕B3 | 工程配置 read + 白名单标量键 set（默认地图/GameMode 等，回读校验）+ 白名单数组键 array_add/array_remove 🆕R4（DirectoriesToAlwaysCook）；read-only 收窄为 read |
| **ue_set_property** 🆕B3 | 安全 primitive UPROPERTY 写（bool/int/float/string/name/enum/byte，类型校验+回读）；object/struct/array 拒绝；object.call 低风险替代 |
| **ue_asset_manage** 🆕B4 | 资产管线 create/import/rename/move/copy/delete/save；blueprint 类不自动编译；create 预检 CONFLICT 不弹覆写框；delete 需 confirm |
| **ue_blueprint_edit** 🆕B4 | 蓝图图节点编辑（AI 改逻辑总闸门）：add_node/connect/disconnect/delete_node；C++ 事务+指针校验；allowWrite+confirm；不自动编译/保存 |
| **ue_umg_runtime** 🆕B4 | 运行时刷新已上屏控件（需 PIE）：list/get_text/set_text/spawn；改动不持久化；持久绑定归 C++ |
| **ue_event_wait** 🆕B4 | 有界事件面：轮询日志 marker 直到命中或超时（TIMEOUT 原因码）；等异步操作完成标记，不阻塞 PIE |
| ue_policy_explain | 策略/工具可见性解释 |

## 4. 0.2.0 验证闭环（做游戏时按这个顺序自检）

```
pie.control {action:start}                     # 真启动 PIE
viewport.capture {target:"pie"}                # 真实画面；看 containsUMG / captureMethod
runtime.query {action:"actors"}                # live actor 坐标/类
runtime.query {action:"widgets"}               # live UMG
input.inject {action:"key", key:"W", pressed:true}   # 注入输入
viewport.capture {target:"pie"}                # 再看一帧确认输入生效
pie.control {action:stop}
```
- 截图返回体带 `captureMethod`（`slate_gamelayer` / `slate_window_crop` / `slate_widget` / `readpixels`）与 `containsUMG`。
  `slate_gamelayer`/`slate_window_crop` 为合成路径，**会包含已显示的 UMG/HUD**；`containsUMG` 表示"该路径合成游戏层"，不代表画面里一定有 UI 像素。
- **重要诊断**：截图与玩家所见一致。若 `runtime.query widgets` 显示某 widget visibility=Visible，但截图**和 OS 截屏都**看不到它，
  说明该 widget 从未真正 `AddToViewport`（游戏侧问题），**不是插件截图缺陷**。先用 OS 截屏对照再归因。
- 渲染类 bug（整张精灵表、黑背景、角色叠原点）现在**编辑器内即可定位**，不必反复打包。

### 4.1 动画读子系统（Batch 2，P0-1）

动画「资产侧」与「运行时侧」分开读，受保护字段由 UEMCPRuntime C++ 模块补全；**缺模块时返回 `unavailable` 原因码 + 警告，绝不静默空成功**。

```
# 资产侧（非 PIE）：先确认动画资产本身是否正确
animation.inspect {assetPath:"/Game/Anim/Run.Run"}        # 帧数/帧率/notifies/骨骼轨道/曲线/rootMotion
animation.inspect {assetPath:"/Game/Anim/Hero_Skeleton"}  # 骨骼树（index/name/parentIndex）
animation.blueprint {blueprintPath:"/Game/ABP_Hero"}      # AnimGraph 节点 + 状态机状态列表

# 运行时侧（PIE 中）：角色当前到底在播什么
runtime.query {action:"animation", actorName:"Hero"}      # 每个 SkeletalMeshComponent：
                                                          # animInstanceClass / montage(path,position,playRate,section)
                                                          # curves(name,value) / states(machineIndex,state)
```
- `animation.inspect` 支持 AnimSequence/BlendSpace/AnimMontage/Skeleton；其它类报 `UNSUPPORTED_ANIM_CLASS`。
- `animation.blueprint` 的 `variables` 在引擎 Python 受保护，返回 `variablesUnavailable=NEW_VARIABLES_PROTECTED_IN_ENGINE_PYTHON`（不是空列表冒充成功）。
- `runtime.query animation` 的**状态机当前状态**（`GetCurrentStateName`）是 Python 读不到、必须 C++ 的关键字段——诊断「角色卡在 Idle/动画不切换」直接看它。
- 无 C++ 模块时：Python 可达字段（playLength/skeleton/targetSkeleton）仍返回，其余带 `CPP_MODULE_UNAVAILABLE` 原因码。

## 5. python.exec 助手与护栏（重要）

- 注入模块 **`uemcp`**：
  - `uemcp.load_or_create_asset(name, packagePath, cls, factory)` 幂等（已存在绝不返回 None）；
  - `uemcp.save_asset(pathOrObject)`（走 EditorAssetSubsystem 实例）；`uemcp.purge(path)` 删除+GC；
  - `uemcp.material_expressions(mat)` / `expression_pins(expr)` / `connect(...)` 读图+校验连接。
- **stdout 可靠**：`print` 已被注入捕获；但回传值优先用 `resultExpression`。
- `mode:"eval"` 只接受**单个表达式**（不能 import/赋值）；多行用 `mode:"exec"`。
- **Rotator 顺序坑**：`unreal.Rotator` 位置参数是 (Roll,Pitch,Yaw)，与 C++ 相反；**一律用关键字** `unreal.Rotator(pitch=..,yaw=..,roll=..)`。
- **材质引脚名按类不同**：TextureSample 的 UV 输入可能叫 `UVs` 或 `Coordinates`；**先 `material.graph pins` 读真实引脚名再 connect**，错名会报错（不再静默 False）。
- **PIE 期间编辑器 world/资产加载返回 None**：`actor.query`/`material.graph`/`load_asset` 请在**非 PIE** 上下文用；PIE 内读状态用 `ue_runtime_query`。
- 打包成品无编辑器 Python：运行时逻辑写 C++/BP。
- **UMG 树编辑**：`className` 现在支持短名（`TextBlock`/`CanvasPanel`）或全路径（`/Script/UMG.TextBlock`）；
  错类名→`INVALID_ARGUMENT`、重名→`ALREADY_EXISTS`、父节点缺失→`INVALID_ARGUMENT`（不再合并成一句 EXECUTION_ERROR）。
  **`create` 不再自动编译**（第二轮 P0：重场景下自动编译新 WBP 会崩溃编辑器）；返回 `compiled:false` + `CREATE_NOT_COMPILED` 警告。
  树编辑/`list_widgets` 直接读 `UWidgetBlueprint::WidgetTree`（已落盘资产也能读到原有控件，不再静默空树）；
  需要运行时实例化时**显式 `action:compile`，且尽量在搭场景之前/干净场景里编译**。
  `add_widget` 传空 `parentName` 但树已有根 → `INVALID_ARGUMENT`（`root_exists`），不会覆盖原有 RootWidget；请显式指定 `parentName`。
  `describe.generatedClass` 取不到时给 warning 而非 null。
- **材质 set 误报已修**（第二轮 P1）：UE 5.7 setter 可能返回 False 但值已写入；现在回读校验，
  值已生效→成功 + `SET_RETURNED_FALSE_BUT_APPLIED` 警告（不再误报 `EXECUTION_ERROR`）；真失败才报错。
- **atomic 真回滚**（第二轮 P1）：UE 5.7 `transaction.cancel()` 不撤销已 spawn 的 actor；
  现在批量失败时显式销毁本批 spawn，`rolledBack` 如实反映（销毁不干净→`rolledBack:false` + `ROLLBACK_INCOMPLETE`）。
- **Niagara 保存护栏**（第二轮 P0-2）：`python.exec` spawn NiagaraActor 后 `level.control save_current` 会崩溃编辑器（引擎侧）。
  现在保存前检测关卡内 Niagara actor：未传 `confirm:true` → `CONFIRMATION_REQUIRED`（附 `niagaraActors`）；
  传 `confirm:true` 才保存并回 `NIAGARA_SAVE_RISK` 警告。**安全做法：场景火焰/特效改由 C++ 运行时生成，不要经 bridge 生成 Niagara actor 再落盘。**
- **PIE 截图尺寸/目标**（第二轮 P2）：native 截图按 Slate 视口实际尺寸输出，请求尺寸不符→`SIZE_MISMATCH` 警告（以返回体 `width/height` 为准）；
  返回体带 `pieWorldPath` 标识被截的 PIE world（空关卡 PIE 可能抓到编辑器主视口，用它确认目标）。
- **editor.status PIE 关卡**（第二轮 P2）：PIE 运行时 `level` 段回退到 play world，带 `isPieWorld:true` 与真实路径（不再恒空）。
- **log.query 级别过滤**（第二轮 P3）：`pattern` 是整行正则，`Error|Warning` 会命中含这些词的普通 Log 行（如 `GetLastError=126`）；
  按级别过滤请用 `levels:["Error","Warning"]`（结构化），含级别词的 pattern 会回 `PATTERN_MATCHES_LEVEL_WORDS` 提示。
- **blueprint.query graphName 一致性**（第三轮 P0-2）：`graphs` 列出的每个图现在都能按 `graphName` 查到（含 AnimGraph，经 `find_graph` 发现）；
  查不到时 `GRAPH_NOT_FOUND` 带 `availableGraphs`。`includeNodes` 读不到节点时（如 AnimGraph 受保护）返回 `nodeCount:0` + `nodesUnavailable:NODES_PROTECTED_IN_ENGINE_PYTHON`，
  `capabilities.blueprintNodeRead` 按实绩赋值（不再「没抛异常就 true」）。
- **editor.status instances**（第三轮 P2-11）：`sections:["instances"]` 列出当前可发现的活体 bridge 实例（pid/port/工程/版本）；
  启动时会保守清理其它工程的死发现条目（无法证明 stale 就不删）。
- **限流**：bridge 默认 30 req/s；MCP server 对 429 `RATE_LIMITED` 已内建指数退避重试（ honoring retryAfterMs ）。
  直连 RPC 的调用方需自行按 `retryable:true` + `retryAfterMs` 退避重试。
- **输入送达≠消费**（第四轮 P1-3）：`input.inject` 的 `injected:true` 只表示事件送达 PlayerController/Slate，
  不代表玩法响应。返回体带 `context`（foreground/viewportFocused/playerController/pawn/mouseCaptureMode/targetWorld），
  也可单独 `action:context` 只读快照。窗口失焦/角色死亡/UI-only 输入模式都会"注入成功但无响应"——先看 context，
  再用 `runtime.query` + `viewport.capture` 确认玩法效果。引擎不回报"输入被消费"，插件不做假字段。
- **控制台输出捕获**（第四轮 P1-7）：`console.command captureOutput:true` 经 C++ 捕获**同步**日志输出
  （`output:[{category,verbosity,message}]`，`outputAvailable:true`）；异步命令输出稍后才进日志，用
  `log.query`/`event.wait_for` 等。缺 C++ 模块时仍 fire-and-forget（`OUTPUT_CAPTURE_UNSUPPORTED`）。
- **UE 数组配置**（第四轮 P1-2/P1-8）：`project.check` 正确识别 `+DirectoriesToAlwaysCook=...` 多条数组项
  （不再误报 COOK_BASICSHAPES）；`project.settings` 新 `array_add`/`array_remove`（白名单
  `CookerSettings.DirectoriesToAlwaysCook`，值格式 `(Path="/Engine/BasicShapes")`，幂等+回读校验），
  `read` 的 `arrays` 字段给规范化后的数组值。
- **PIE world 助手**（第四轮 P2-9）：`python.exec` 里 `uemcp.pie_world()` 返回运行中的 PIE world
  （非 PIE 时 None）；`uemcp.editor_world()` 返回编辑器世界。PIE 对象瞬态，只读调试用，别往里写持久内容。
- **严格截图尺寸**（第四轮 P2-6）：`viewport.capture strictSize:true` 时原生 PIE 尺寸与请求不符 →
  `SIZE_MISMATCH` 错误（details 带请求/实际尺寸）；默认仍是警告+以返回体 width/height 为准。

## 6. 常见错误码速查

- `PERMISSION_DENIED` + gate：门禁未开（allowWrite/allowExec/allowConsole/allowReflection）。
- `EDITOR_UNSAFE_STATE` state=pie：PIE 中做了编辑器写操作 → 先 stop PIE。
- `PIE_NOT_RUNNING`：runtime.query / input / pie capture 需要运行中 PIE。
- `CAPABILITY_UNAVAILABLE`：缺 C++ 模块（编译 UEMCPRuntime）或 headless/PixelStreaming。
- `COMMAND_NOT_ALLOWED`：details 里有 allowlist 与原因；把前缀加进 bridge-settings 的 consoleAllowlist（重启生效）。
- `MATERIAL_NOT_FOUND` 在 PIE 中：见 §5，退出 PIE 再读材质。
- `UNSUPPORTED_ANIM_CLASS`：animation.inspect 只支持 AnimSequence/BlendSpace/AnimMontage/Skeleton；details.supported 列出可用类。
- `NOT_AN_ANIM_BLUEPRINT`：animation.blueprint 的目标不是 AnimBlueprint；details.class 给出实际类。
- `SIZE_MISMATCH`（错误形态，第四轮 P2-6）：仅 `strictSize:true` 时出现；原生 PIE 视口尺寸≠请求尺寸，details 带 requestedWidth/Height 与 width/height。
- 动画 `unavailable` 原因码（非错误，随成功返回）：`CPP_MODULE_UNAVAILABLE`（缺 C++ 模块）、`ANIM_DATA_MODEL_UNAVAILABLE`、`ANIM_GRAPH_NOT_FOUND`、`NEW_VARIABLES_PROTECTED_IN_ENGINE_PYTHON`——见 §4.1。

## 7. 离线自检（不启动编辑器即可跑）

`UEMCPBridge/Tests/` 下 `check_*.py` + `test_*.py` 共 41 个，任意 Python 3.11+ 逐个执行应全部 exit 0。
其中 `test_020_round2.py` 锁定第二轮修复（材质回读、atomic 真回滚、PIE 截图尺寸/UMG/world、status PIE 关卡、Niagara 保存护栏、UMG 不自动编译+根护栏、log 级别提示）；
`test_animation.py` 锁定 Batch2 动画读子系统（inspect/blueprint 降级原因码 + runtime animation 解析）；`test_pie_capture_identity.py` 锁定 P2-12 截图窗口标识；
第四轮新增 `test_project_check_arrays.py`（UE ini 数组）、`test_input_context.py`（输入诊断）、`test_console_capture.py`（控制台捕获）、`test_settings_arrays.py`（数组白名单）、`test_strict_size_pie_world.py`（严格尺寸+PIE world 助手）。
真机冒烟与全链路活体回归脚本（`Tests/` 目录，含真机验证说明与 `e2e_regression.py`）仅在源码仓库中提供：<https://github.com/KyuuKyuuStone/UEMCP-OpenSource>（需活体 bridge，无则 E2E_SKIP）。

---

> 边界诚实：插件不支持的操作会明确报错/降级，不会假成功。遇到 `CAPABILITY_UNAVAILABLE` 先确认 C++ 模块已编译、PIE 状态与门禁，再考虑绕行。