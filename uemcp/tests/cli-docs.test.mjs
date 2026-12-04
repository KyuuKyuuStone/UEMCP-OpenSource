/**
 * R4 P0-1：CLI 文档一致性 + 启动冒烟。
 * 背景：AI-USAGE-GUIDE 曾把测试 mock-bridge 的 --allow-write 写进真实 server 启动示例，
 * 新用户照抄直接 "Unknown option" 启动失败。本测试锁两件事：
 *   1) 文档中所有 server 启动命令/内联旗标必须存在于 config.ts KNOWN_ARGS；
 *   2) 用指南原样旗标真实启动构建产物 server（对 mock bridge），tools/list 必须成功。
 * 端口规划：19210..19219（与 blackbox 19101..19199 隔离）。
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const ROOT = new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const REPO = join(ROOT, "..");
const SERVER = join(ROOT, "packages", "server", "dist", "index.js");
const MOCK = join(ROOT, "scripts", "mock-bridge.mjs");
const CONFIG = join(ROOT, "packages", "server", "src", "config.ts");

function knownArgs() {
  const src = readFileSync(CONFIG, "utf8");
  const block = src.match(/KNOWN_ARGS = new Set\(\[([\s\S]*?)\]\)/);
  assert.ok(block, "config.ts must declare KNOWN_ARGS");
  return new Set([...block[1].matchAll(/"(--[a-z0-9-]+)"/g)].map((m) => m[1]));
}

const DOCS = [
  join(REPO, "README.md"),
  join(REPO, "HANDOFF.md"),
  join(REPO, "SECURITY.md"),
  join(REPO, "UEMCPBridge", "README.md"),
  join(REPO, "UEMCPBridge", "AI-USAGE-GUIDE.md"),
  join(ROOT, "README-DEV.md"),
];

/** 收集文档里的 server 旗标：命令行（含反斜杠续行）+ 内联 `--flag ...` 代码段。 */
function docFlags(text) {
  const joined = text.replace(/\\\r?\n/g, " ");
  const flags = new Set();
  for (const line of joined.split(/\r?\n/)) {
    const isServerCmd = /(uemcp-server|uemcp|index\.js)\s+--/.test(line) || /dist\/index\.js/.test(line);
    if (isServerCmd) {
      for (const m of line.matchAll(/--[a-z0-9-]+/g)) flags.add(m[0]);
    }
  }
  // 内联代码段：只校验 server 旗标前缀（--policy/--allow-*/--transport/--bridge-*/
  // --port/--project/--auth-token/--disable-*/--session-*/--max-sessions），
  // 避免把 mock-bridge（--home/--deny-*）或脚本旗标（--generate/--EngineVersion）误判。
  const SERVER_FLAG = /^--(policy|allow-[a-z-]+|transport|bridge-[a-z-]+|port|project|auth-token|disable-[a-z-]+|session-[a-z-]+|max-sessions)$/;
  for (const line of joined.split(/\r?\n/)) {
    // 否定性说明（"没有 --allow-write 参数" / mock-bridge 旗标澄清）不算文档化用法
    if (/没有|不存在|not a server flag|mock-bridge/i.test(line)) continue;
    for (const m of line.matchAll(/`(--[a-z0-9-]+(?:[^`]*))`/g)) {
      for (const f of m[1].matchAll(/--[a-z0-9-]+/g)) {
        if (SERVER_FLAG.test(f[0])) flags.add(f[0]);
      }
    }
  }
  return flags;
}

test("docs: every documented server flag exists in config.ts KNOWN_ARGS", () => {
  const known = knownArgs();
  const offenders = [];
  for (const doc of DOCS) {
    let text;
    try { text = readFileSync(doc, "utf8"); } catch { continue; }
    for (const flag of docFlags(text)) {
      if (!known.has(flag)) offenders.push(`${doc}: ${flag}`);
    }
  }
  assert.deepEqual(offenders, [], `unknown server flags documented:\n${offenders.join("\n")}`);
});

test("docs: --allow-write must not appear as a server flag anywhere", () => {
  const known = knownArgs();
  assert.ok(!known.has("--allow-write"), "--allow-write is a mock-bridge flag, not a server flag");
  for (const doc of DOCS) {
    let text;
    try { text = readFileSync(doc, "utf8"); } catch { continue; }
    const joined = text.replace(/\\\r?\n/g, " ");
    for (const line of joined.split(/\r?\n/)) {
      if (/(uemcp-server|uemcp|index\.js)\s+--/.test(line) || /dist\/index\.js/.test(line)) {
        assert.ok(!line.includes("--allow-write"), `${doc} still documents --allow-write:\n${line}`);
      }
    }
  }
});

// ---------- 启动冒烟：指南原样旗标 ----------

function startBridge(home) {
  return new Promise((resolve, reject) => {
    const p = spawn(process.execPath, [MOCK, "--port", "0", "--home", home, "--allow-write", "--allow-exec", "--allow-console"], {
      stdio: ["ignore", "pipe", "pipe"],
    });
    let out = "";
    const timer = setTimeout(() => reject(new Error("mock bridge did not start")), 10000);
    p.stdout.on("data", (c) => {
      out += c;
      const nl = out.indexOf("\n");
      if (nl >= 0) { clearTimeout(timer); resolve({ proc: p, info: JSON.parse(out.slice(0, nl)) }); }
    });
    p.on("exit", (code) => reject(new Error(`mock bridge exited early: ${code}`)));
  });
}

function stop(p) {
  return new Promise((resolve) => {
    if (!p || p.exitCode !== null) return resolve();
    p.once("exit", resolve);
    p.kill();
    setTimeout(() => { try { p.kill("SIGKILL"); } catch { /* gone */ } resolve(); }, 3000);
  });
}

test("smoke: server starts with the exact AI-USAGE-GUIDE flag set and lists 29 tools", async () => {
  const home = mkdtempSync(join(tmpdir(), "uemcp-cli-docs-"));
  const bridge = await startBridge(home);
  // 指南 §2 原样旗标（--bridge-url/--bridge-token 指向 mock）
  const args = [
    "--transport", "http", "--port", "19210",
    "--policy", "full", "--allow-exec", "--allow-console",
    "--bridge-url", bridge.info.url, "--bridge-token", bridge.info.token,
  ];
  const srv = spawn(process.execPath, [SERVER, ...args], {
    env: { USERPROFILE: home, UEMCP_AUDIT_DIR: join(home, "audit"), UEMCP_BRIDGE_PORT: "18999" },
  });
  let stderr = "";
  srv.stderr.on("data", (c) => { stderr += c; });
  try {
    let health = null;
    const t0 = Date.now();
    while (Date.now() - t0 < 12000) {
      try {
        const res = await fetch("http://127.0.0.1:19210/health");
        if (res.ok) { health = await res.json(); break; }
      } catch { /* not up */ }
      await new Promise((r) => setTimeout(r, 250));
    }
    assert.ok(health, `server did not become healthy; stderr:\n${stderr}`);
    assert.ok(!/Unknown option/.test(stderr), `server rejected documented flags:\n${stderr}`);

    const initRes = await fetch("http://127.0.0.1:19210/mcp", {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "cli-docs", version: "0" } } }),
    });
    const sid = initRes.headers.get("mcp-session-id");
    assert.ok(sid);
    await fetch("http://127.0.0.1:19210/mcp", {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json, text/event-stream", "mcp-session-id": sid },
      body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }),
    });
    const listRes = await fetch("http://127.0.0.1:19210/mcp", {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json, text/event-stream", "mcp-session-id": sid },
      body: JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/list", params: {} }),
    });
    const text = await listRes.text();
    const json = JSON.parse(text.match(/^data: (.*)$/m)?.[1] ?? text);
    const names = json.result.tools.map((t) => t.name);
    assert.equal(names.length, 29, `full policy must expose 29 tools, got ${names.length}`);
    assert.ok(names.includes("ue_policy_explain"));
  } finally {
    await stop(srv);
    await stop(bridge.proc);
  }
});