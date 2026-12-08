#!/usr/bin/env python3
# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""README <-> code consistency check (batch-2 item 11: documentation generation).

The README restates four sets of facts that live in code:

* the plugin version (``settings.PLUGIN_VERSION``, also the title line),
* the RPC method set (``rpc.HANDLERS``, section 5 table),
* the self-check script set (``Tests/check_*.py`` + ``Tests/test_*.py``,
  section 10.2 table),
* the derived counts quoted in the tree / section 8 / section 10.2 headings.

Hand-maintained prose drifts from code silently; this script turns the drift
into a non-zero exit.  It parses the two Python sources with ``ast`` instead of
importing them, so it runs under a bare CPython with no ``unreal`` module and
never touches the editor.

Usage:
    python check_readme_tables.py            # verify (exit 0 pass / 1 fail)
    python check_readme_tables.py --emit      # print section 5 rows from code

``--emit`` prints one row per ``rpc.HANDLERS`` entry using the tool/permission
columns already present in the README, so adding a method and re-running
``--emit`` yields the row to paste into the table.  The tool-name and
permission columns are policy facts maintained by hand; only the method column
is generated.
"""

import ast
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(HERE)
README_PATH = os.path.join(PLUGIN_DIR, "README.md")
PKG_DIR = os.path.join(PLUGIN_DIR, "Content", "Python", "uemcp_bridge")
SETTINGS_PATH = os.path.join(PKG_DIR, "settings.py")
RPC_PATH = os.path.join(PKG_DIR, "rpc.py")

SELF_CHECK_RE = re.compile(r"^(check_|test_)")
METHOD_ROW_RE = re.compile(r"^\|\s*`([a-z][a-z0-9_.]*)`\s*\|")
SCRIPT_ROW_RE = re.compile(r"^\|\s*(\d+)\s*\|\s*`([A-Za-z0-9_]+\.py)`\s*\|")
NUMBERED_RE = re.compile(r"^##\s*5\.")

# (pattern, what it used to say).  These are the exact stale strings reported in
# bridge-verification.md item 11; they must not survive anywhere in the README.
STALE_PATTERNS = [
    ("v0.1.0", "title version before 0.1.5"),
    ("11/11", "self-check tally before the test set grew"),
    ("12 个 RPC", "RPC count before object.reflect/object.call/log.query"),
    ("10 个工具", "tool count before ue_reflect/ue_call_function/ue_log_query"),
    ("14 个无编辑器自检", "section 8 count"),
    ("11 个无编辑器自检", "tree count"),
    ("11 个脚本", "section 10.2 expectation"),
    ("预期 11 个", "section 10.2 expectation"),
]


def read_text(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def module_constant(path, name):
    """Return the literal value of a module-level ``name = <constant>``."""
    tree = ast.parse(read_text(path), path)
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == name:
                try:
                    return ast.literal_eval(node.value)
                except (ValueError, SyntaxError):
                    return None
    return None


def dict_literal_keys(path, name):
    """Return the string keys of a module-level ``name = {...}`` dict literal."""
    tree = ast.parse(read_text(path), path)
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == name:
                if not isinstance(node.value, ast.Dict):
                    return None
                keys = []
                for key in node.value.keys:
                    if not isinstance(key, ast.Constant) or not isinstance(
                        key.value, str
                    ):
                        return None
                    keys.append(key.value)
                return keys
    return None


def self_check_scripts():
    names = [
        name
        for name in os.listdir(HERE)
        if name.endswith(".py") and SELF_CHECK_RE.match(name)
    ]
    return sorted(names)


def section_lines(lines, heading_prefix):
    """Return the lines of the top-level section starting with ``heading_prefix``."""
    start = None
    for index, line in enumerate(lines):
        if line.startswith(heading_prefix):
            start = index
            break
    if start is None:
        return []
    for index in range(start + 1, len(lines)):
        if lines[index].startswith("## "):
            return lines[start:index]
    return lines[start:]


def split_cells(line):
    parts = line.split("|")
    return [part.strip() for part in parts[1:-1]]


def readme_methods(section):
    """Ordered (method, tool, permission) triples from the section 5 table."""
    rows = []
    for line in section:
        match = METHOD_ROW_RE.match(line)
        if not match:
            continue
        cells = split_cells(line)
        if len(cells) < 3:
            continue
        rows.append((match.group(1), cells[1].strip("`"), cells[2]))
    return rows


def readme_scripts(section):
    """Ordered (number, script) pairs from the section 10.2 table."""
    rows = []
    for line in section:
        match = SCRIPT_ROW_RE.match(line)
        if match:
            rows.append((int(match.group(1)), match.group(2)))
    return rows


def emit(methods, methods_from_readme):
    """Print section 5 rows for every handler, reusing tool/permission columns."""
    known = {method: (tool, perm) for method, tool, perm in methods_from_readme}
    missing = []
    for method in methods:
        tool, perm = known.get(method, ("", ""))
        if not tool or not perm:
            missing.append(method)
            tool, perm = "TODO", "TODO"
        print("| `%s` | %s | %s |" % (method, tool, perm))
    print("README_TABLES_EMIT methods=%d missing=%d" % (len(methods), len(missing)))
    return 0 if not missing else 1


ROOT_README_PATH = os.path.join(os.path.dirname(PLUGIN_DIR), "README.md")
GUIDE_PATH = os.path.join(PLUGIN_DIR, "AI-USAGE-GUIDE.md")
TOOL_NAMES_PATH = os.path.join(
    os.path.dirname(PLUGIN_DIR), "uemcp", "packages", "shared", "src", "toolNames.ts"
)
ROOT_TOOL_ROW_RE = re.compile(r"^\|\s*`(ue_[a-z0-9_]+)`\s*\|")
GUIDE_TOOL_RE = re.compile(r"ue_[a-z0-9_]+")


def check_guide_tools(failures):
    """R4 P2-4: AI-USAGE-GUIDE §3 tool table must cover the catalog exactly,
    one tool per row. Field AIs parse this table to count capabilities; combined
    rows (ue_reflect / ue_call_function) made them read 28 instead of 29."""
    catalog = catalog_tool_names()
    if not catalog:
        return
    try:
        lines = read_text(GUIDE_PATH).splitlines()
    except OSError:
        return
    section = section_lines(lines, "## 3.")
    if not section:
        failures.append("AI-USAGE-GUIDE: section 3 tool table not found")
        return
    seen = []
    for line in section:
        if not line.startswith("|"):
            continue
        cells = split_cells(line)
        if not cells:
            continue
        names = GUIDE_TOOL_RE.findall(cells[0])
        if not names:
            continue
        if len(names) > 1:
            failures.append("AI-USAGE-GUIDE: combined tool row (one tool per row required): %s"
                            % cells[0])
        seen.extend(names)
    expected = set(catalog)
    missing = sorted(expected - set(seen))
    extra = sorted(set(seen) - expected)
    if missing:
        failures.append("AI-USAGE-GUIDE: %d tool(s) missing from table: %s"
                        % (len(missing), ", ".join(missing)))
    if extra:
        failures.append("AI-USAGE-GUIDE: %d row(s) not in catalog: %s"
                        % (len(extra), ", ".join(extra)))
    if len(seen) != len(set(seen)):
        failures.append("AI-USAGE-GUIDE: duplicate tool rows")


def catalog_tool_names():
    """The MCP tool catalog single source: TOOL_NAMES in shared/toolNames.ts."""
    try:
        text = read_text(TOOL_NAMES_PATH)
    except OSError:
        return None
    match = re.search(r"TOOL_NAMES\s*=\s*\[(.*?)\]", text, re.DOTALL)
    if not match:
        return None
    return re.findall(r'"(ue_[a-z0-9_]+)"', match.group(1))


def check_root_readme_tools(failures):
    """P2-14: root README feature tables must match the tool catalog.

    The root README ships inside the server tgz; its CN/EN feature tables and
    claimed tool count drifted before (16 vs 20). Validate both against the
    single-source TOOL_NAMES so the drift is caught, not hand-fixed each round.
    """
    catalog = catalog_tool_names()
    if not catalog:
        return  # source checkout without the TS catalog: skip (not a failure)
    try:
        root_lines = read_text(ROOT_README_PATH).splitlines()
    except OSError:
        return
    expected = set(catalog)
    n = len(catalog)

    # CN table: between "### 特性" and "明确不支持"; EN: "### Features" .. "Explicitly".
    blocks = [
        ("CN", "### 特性", "明确不支持", r"（(\d+) 个工具）"),
        ("EN", "### Features", "Explicitly not supported", r"\((\d+) tools\)"),
    ]
    for label, start_prefix, stop_prefix, count_re in blocks:
        start = next((i for i, ln in enumerate(root_lines)
                      if ln.startswith(start_prefix)), None)
        if start is None:
            failures.append("root README %s: feature heading not found" % label)
            continue
        heading_match = re.search(count_re, root_lines[start])
        if heading_match and int(heading_match.group(1)) != n:
            failures.append("root README %s: heading claims %s tools, catalog has %d"
                            % (label, heading_match.group(1), n))
        rows = []
        for ln in root_lines[start + 1:]:
            if stop_prefix in ln:
                break
            m = ROOT_TOOL_ROW_RE.match(ln)
            if m:
                rows.append(m.group(1))
        row_set = set(rows)
        missing = sorted(expected - row_set)
        extra = sorted(row_set - expected)
        if missing:
            failures.append("root README %s: %d tool(s) missing from table: %s"
                            % (label, len(missing), ", ".join(missing)))
        if extra:
            failures.append("root README %s: %d row(s) not in catalog: %s"
                            % (label, len(extra), ", ".join(extra)))
        if len(rows) != len(row_set):
            failures.append("root README %s: duplicate tool rows" % label)


def generate():
    """P2-14 single-source generation: rewrite the code-derived facts in the
    Bridge README (§5 method table, §10.2 script table, quoted counts) and the
    root README tool-count headings from settings/rpc.HANDLERS/Tests disk/
    TOOL_NAMES. Prose descriptions are preserved where a row already exists.
    Idempotent: running on synced docs is a no-op. The verify mode (default)
    still guards against drift after generation."""
    version = module_constant(SETTINGS_PATH, "PLUGIN_VERSION")
    methods = dict_literal_keys(RPC_PATH, "HANDLERS")
    scripts = self_check_scripts()
    if not version or not methods:
        print("GENERATE_FAIL: cannot read settings.PLUGIN_VERSION / rpc.HANDLERS")
        return 1

    lines = read_text(README_PATH).splitlines()
    existing_methods = {m: (tool, perm) for m, tool, perm in readme_methods(section_lines(lines, "## 5."))}
    existing_scripts = {s: None for _n, s in readme_scripts(section_lines(lines, "### 10.2"))}
    # preserve script descriptions by reading the raw rows
    script_desc = {}
    for line in section_lines(lines, "### 10.2"):
        m = SCRIPT_ROW_RE.match(line)
        if m:
            cells = split_cells(line)
            if len(cells) >= 3:
                script_desc[m.group(2)] = cells[2]

    tool_count = len({tool for tool, _p in existing_methods.values() if tool != "公共"})
    # tool_count must reflect the code catalog, not the stale table; derive from
    # the root catalog when available, else fall back to the table.
    catalog = catalog_tool_names()
    if catalog:
        # Bridge §5 maps RPC->tool; distinct tools excluding 公共 + the no-RPC
        # ue_policy_explain equals len(catalog)-1.
        tool_count = len(catalog) - 1
    method_count = len(methods)
    script_count = len(scripts)

    out = []
    in_sec5 = False
    in_sec102 = False
    sec5_done = False
    sec102_done = False
    for line in lines:
        if line.startswith("## 5."):
            in_sec5 = True
            out.append(line)
            continue
        if line.startswith("### 10.2"):
            in_sec102 = True
            line = re.sub(r"无需编辑器的 (\d+) 个自检",
                          "无需编辑器的 %d 个自检" % script_count, line)
            out.append(line)
            continue
        if line.startswith("## ") and in_sec5:
            in_sec5 = False
        if line.startswith("## ") and in_sec102:
            in_sec102 = False
        # regenerate §5 method rows once (at the first method row)
        if in_sec5 and METHOD_ROW_RE.match(line) and not sec5_done:
            for m in methods:
                tool, perm = existing_methods.get(m, ("TODO", "TODO"))
                out.append("| `%s` | %s | %s |" % (m, tool, perm))
            sec5_done = True
            continue
        if in_sec5 and METHOD_ROW_RE.match(line) and sec5_done:
            continue  # drop old rows
        # regenerate §10.2 script rows once
        if in_sec102 and SCRIPT_ROW_RE.match(line) and not sec102_done:
            for i, s in enumerate(scripts, start=1):
                desc = script_desc.get(s, "TODO")
                out.append("| %d | `%s` | %s |" % (i, s, desc))
            sec102_done = True
            continue
        if in_sec102 and SCRIPT_ROW_RE.match(line) and sec102_done:
            continue
        # rewrite quoted counts
        line = re.sub(r"(\d+) 个工具对应的 (\d+) 个 RPC method",
                      "%d 个工具对应的 %d 个 RPC method" % (tool_count, method_count), line)
        line = re.sub(r"(\d+) 个无编辑器自检", "%d 个无编辑器自检" % script_count, line)
        line = re.sub(r"无需编辑器的 (\d+) 个自检", "无需编辑器的 %d 个自检" % script_count, line)
        line = re.sub(r"预期 (\d+) 个脚本", "预期 %d 个脚本" % script_count, line)
        line = re.sub(r"(\d+)/(\d+) exit 0", "%d/%d exit 0" % (script_count, script_count), line)
        out.append(line)
    with open(README_PATH, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(out) + "\n")

    # root README tool-count headings
    if catalog:
        n = len(catalog)
        root = read_text(ROOT_README_PATH).splitlines()
        root_out = []
        for line in root:
            if line.startswith("### 特性"):
                line = re.sub(r"（\d+ 个工具）", "（%d 个工具）" % n, line)
            elif line.startswith("### Features"):
                line = re.sub(r"\(\d+ tools\)", "(%d tools)" % n, line)
            root_out.append(line)
        with open(ROOT_README_PATH, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(root_out) + "\n")

    print("README_GENERATE methods=%d tools=%d scripts=%d version=%s"
          % (method_count, tool_count, script_count, version))
    return 0


def main(argv):
    if argv and argv[0] == "--generate":
        return generate()
    failures = []
    lines = read_text(README_PATH).splitlines()
    version = module_constant(SETTINGS_PATH, "PLUGIN_VERSION")
    methods = dict_literal_keys(RPC_PATH, "HANDLERS")
    scripts = self_check_scripts()

    if not version:
        print("FAIL: settings.PLUGIN_VERSION not found")
        return 1
    if not methods:
        print("FAIL: rpc.HANDLERS not a string-keyed dict literal")
        return 1

    table_rows = readme_methods(section_lines(lines, "## 5."))
    table_methods = [method for method, _tool, _perm in table_rows]
    table_scripts = readme_scripts(section_lines(lines, "### 10.2"))

    if argv and argv[0] == "--emit":
        return emit(methods, table_rows)

    # 1. Title carries the plugin version from settings.py.
    if not lines:
        failures.append("readme: empty")
    else:
        title = lines[0]
        if "v" + version not in title:
            failures.append(
                "title: %r does not carry settings.PLUGIN_VERSION=%s"
                % (title, version)
            )

    # 2. Section 5 table == rpc.HANDLERS, both directions, no duplicates.
    if len(set(table_methods)) != len(table_methods):
        failures.append("section 5: duplicate method rows")
    missing_rows = [method for method in methods if method not in set(table_methods)]
    extra_rows = [method for method in table_methods if method not in set(methods)]
    if missing_rows:
        failures.append(
            "section 5: %d handler(s) missing from table: %s"
            % (len(missing_rows), ", ".join(missing_rows))
        )
    if extra_rows:
        failures.append(
            "section 5: %d row(s) not in rpc.HANDLERS: %s"
            % (len(extra_rows), ", ".join(extra_rows))
        )
    if table_methods and table_methods != methods:
        failures.append("section 5: row order differs from rpc.HANDLERS order")

    # 3. Section 10.2 table == actual Tests/check_*.py + Tests/test_*.py.
    listed_scripts = [script for _number, script in table_scripts]
    if len(set(listed_scripts)) != len(listed_scripts):
        failures.append("section 10.2: duplicate script rows")
    missing_scripts = [name for name in scripts if name not in set(listed_scripts)]
    extra_scripts = [name for name in listed_scripts if name not in set(scripts)]
    if missing_scripts:
        failures.append(
            "section 10.2: %d script(s) missing from table: %s"
            % (len(missing_scripts), ", ".join(missing_scripts))
        )
    if extra_scripts:
        failures.append(
            "section 10.2: %d row(s) without a script on disk: %s"
            % (len(extra_scripts), ", ".join(extra_scripts))
        )
    numbers = [number for number, _script in table_scripts]
    if numbers and numbers != list(range(1, len(numbers) + 1)):
        failures.append("section 10.2: row numbers are not 1..%d" % len(numbers))

    # 4. Every quoted count agrees with the code.
    method_count = len(methods)
    script_count = len(scripts)
    tool_count = len({tool for _method, tool, _perm in table_rows if tool != "公共"})
    print("README_TABLES method_count=%d tool_count=%d script_count=%d"
          % (method_count, tool_count, script_count))

    for number, text in enumerate(lines, start=1):
        match = re.search(r"(\d+) 个工具对应的 (\d+) 个 RPC method", text)
        if match:
            if int(match.group(1)) != tool_count:
                failures.append(
                    "line %d: %s tools, actual %d" % (number, match.group(1), tool_count)
                )
            if int(match.group(2)) != method_count:
                failures.append(
                    "line %d: %s RPC methods, actual %d"
                    % (number, match.group(2), method_count)
                )
        match = re.search(r"(\d+) 个无编辑器自检", text)
        if match and int(match.group(1)) != script_count:
            failures.append(
                "line %d: %s 无编辑器自检, actual %d"
                % (number, match.group(1), script_count)
            )
        match = re.search(r"无需编辑器的 (\d+) 个自检", text)
        if match and int(match.group(1)) != script_count:
            failures.append(
                "line %d: section 10.2 heading says %s, actual %d"
                % (number, match.group(1), script_count)
            )
        match = re.search(r"预期 (\d+) 个脚本", text)
        if match and int(match.group(1)) != script_count:
            failures.append(
                "line %d: 预期 %s 个脚本, actual %d"
                % (number, match.group(1), script_count)
            )
        match = re.search(r"(\d+)/(\d+) exit 0", text)
        if match and (
            int(match.group(1)) != script_count or int(match.group(2)) != script_count
        ):
            failures.append(
                "line %d: %s/%s exit 0, actual %d"
                % (number, match.group(1), match.group(2), script_count)
            )

    # 5. No stale strings reported by bridge-verification.md item 11.
    for pattern, reason in STALE_PATTERNS:
        for number, text in enumerate(lines, start=1):
            if pattern in text:
                failures.append(
                    "line %d: stale %r (%s)" % (number, pattern, reason)
                )

    # 6. P2-14: root README feature tables match the single-source tool catalog.
    check_root_readme_tools(failures)

    # 7. R4 P2-4: AI-USAGE-GUIDE tool table matches the catalog, one tool per row.
    check_guide_tools(failures)

    for failure in failures:
        print("FAIL: " + failure)
    print(
        "README_TABLES_CHECK methods=%d scripts=%d %s"
        % (method_count, script_count, "PASS" if not failures else "FAIL(%d)" % len(failures))
    )
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))