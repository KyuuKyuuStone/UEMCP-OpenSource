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
5. 门禁配置：`<工程>/Saved/UEMCP/bridge-settings.json`，例如
   `{"allowWrite": true, "allowExec": true, "allowConsole": true}`。
   - **改动需重启编辑器生效**（启动时加载）。
   - `allowReflection` 默认 **false**：`object.call/object.reflect` 在 UE 5.7 可能崩溃编辑器，仅故意诊断时开启。

## 2. 连接（二选一）

**A. MCP server（推荐，工具语义完整）**
```bash
npm i -g ./uemcp-server-0.2.0.tgz      # 或解压后 node dist/index.js
uemcp-server --policy full --allow-write --allow-exec --allow-console \
  --bridge-url http://127.0.0.1:18778 --bridge-token <bridge.json 的 token>
```
不传 `--bridge-url/--bridge-token` 时 server 会自动读 `~/.uemcp/bridge.json` 发现 bridge。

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

## 3. 工具目录（20 个）与 0.2.0 新增

| 工具 | 用途 |
| --- | --- |
| ue_editor_status | 编辑器/PIE/关卡/策略/能力总览 |
| ue_actor_query / ue_actor_edit | 查/改 actor（edit 需 allowWrite） |
| ue_level_control | 关卡 open/save/new（写需 allowWrite） |
| ue_asset_search | 资产检索+依赖 |
| ue_material_params | 材质实例参数 list/get/set/create_instance |
| **ue_material_graph** 🆕 | 材质节点图 nodes/pins + 校验式 connect |
| **ue_runtime_query** 🆕 | PIE 运行时 actors/actor_state/widgets/widget_tree |
| ue_viewport_capture | 截图；**target=pie 现为真实游戏画面(含UMG)** 🆕修复 |
| ue_console_command | 白名单控制台（LiveCoding.Compile 已放行） |
| ue_python_exec | 编辑器 Python（注入 `uemcp` 助手） |
| ue_blueprint | 蓝图查询/编译 |
| ue_pie_control | 真 PIE start/stop/restart/status |
| ue_input | PIE 键鼠注入 |
| ue_umg_control | WidgetBlueprint 资产级 CRUD + 树编辑 |
| ue_reflect / ue_call_function | 通用反射（默认关，5.7 慎开） |
| ue_log_query | 日志检索（可_read 打包成品 log） |
| ue_project_check | 打包前校验 |
| ue_policy_explain | 策略/工具可见性解释 |

## 4. 0.2.0 验证闭环（做游戏时按这个顺序自检）

```
pie.control {action:start}                     # 真启动 PIE
viewport.capture {target:"pie"}                # 真实画面(场景+UMG)，stats.isBlack 应为 false
runtime.query {action:"actors"}                # live actor 坐标/类
runtime.query {action:"widgets"}               # live UMG
input.inject {action:"key", key:"W", pressed:true}   # 注入输入
viewport.capture {target:"pie"}                # 再看一帧确认输入生效
pie.control {action:stop}
```
渲染类 bug（整张精灵表、黑背景、角色叠原点）现在**编辑器内即可定位**，不必反复打包。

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

## 6. 常见错误码速查

- `PERMISSION_DENIED` + gate：门禁未开（allowWrite/allowExec/allowConsole/allowReflection）。
- `EDITOR_UNSAFE_STATE` state=pie：PIE 中做了编辑器写操作 → 先 stop PIE。
- `PIE_NOT_RUNNING`：runtime.query / input / pie capture 需要运行中 PIE。
- `CAPABILITY_UNAVAILABLE`：缺 C++ 模块（编译 UEMCPRuntime）或 headless/PixelStreaming。
- `COMMAND_NOT_ALLOWED`：details 里有 allowlist 与原因；把前缀加进 bridge-settings 的 consoleAllowlist（重启生效）。
- `MATERIAL_NOT_FOUND` 在 PIE 中：见 §5，退出 PIE 再读材质。

## 7. 离线自检（不启动编辑器即可跑）

`UEMCPBridge/Tests/` 下 `check_*.py` + `test_*.py` 共 23 个，任意 Python 3.11+ 逐个执行应全部 exit 0。
真机冒烟见 `Tests/SMOKE-REAL-ENGINE.md`。

---

> 边界诚实：插件不支持的操作会明确报错/降级，不会假成功。遇到 `CAPABILITY_UNAVAILABLE` 先确认 C++ 模块已编译、PIE 状态与门禁，再考虑绕行。