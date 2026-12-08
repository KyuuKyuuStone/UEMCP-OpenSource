# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""blueprint.query graph consistency + capability honesty self-check.

Locks feedback round 3:
* P0-2: every graph listed under "graphs" is queryable by graphName (AnimGraph
  was listed via find_graph discovery but graphName=AnimGraph raised
  GRAPH_NOT_FOUND because selection only used the protected lists).
* P1-4: capabilities.blueprintNodeRead reflects ACTUAL node reads, not "the call
  did not throw"; an empty read returns nodeCount=0 + NODES_PROTECTED reason.

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import types

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)


class _Graph(object):
    def __init__(self, name, nodes, raise_on_nodes=False):
        self._name = name
        self._nodes = nodes
        self._raise = raise_on_nodes

    def get_name(self):
        return self._name

    def get_editor_property(self, key):
        if key == "nodes":
            if self._raise:
                raise Exception("nodes protected in engine Python")
            return self._nodes
        raise Exception("protected: %s" % key)


class _Node(object):
    def get_name(self):
        return "K2Node_CallFunction_0"

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "K2Node_CallFunction")

    def get_editor_property(self, key):
        if key == "pins":
            return []
        if key == "node_guid":
            return "GUID-0"
        if key in ("node_pos_x", "node_pos_y"):
            return 0
        return ""


class _Blueprint(object):
    """AnimBlueprint-like: protected graph lists empty, AnimGraph via find_graph."""

    def __init__(self, anim_nodes, raise_on_nodes=False):
        self._anim = _Graph("AnimGraph", anim_nodes, raise_on_nodes)

    def get_editor_property(self, key):
        # ubergraph_pages / function_graphs / macro_graphs are protected/empty.
        return []

    def find(self, name):
        return self._anim if name == "AnimGraph" else None


def _install(anim_nodes, raise_on_nodes=False):
    mod = types.ModuleType("unreal")
    bp = _Blueprint(anim_nodes, raise_on_nodes)

    class BlueprintEditorLibrary(object):
        @staticmethod
        def find_graph(blueprint, name):
            return blueprint.find(name)

    mod.BlueprintEditorLibrary = BlueprintEditorLibrary
    sys.modules["unreal"] = mod

    from uemcp_bridge.handlers import blueprints
    blueprints._load_blueprint = lambda path: bp
    blueprints._registry_tags = lambda path: {}
    return blueprints, bp


class _Settings(object):
    allow_write = True


class _Server(object):
    def __init__(self):
        self.settings = _Settings()
        self.capabilities = {}


def main():
    failures = []
    from uemcp_bridge.errors import RpcError

    # --- P0-2: listed graph is queryable by name (empty/protected nodes) ---
    bp_mod, _bp = _install([])
    srv = _Server()
    res = bp_mod.handle(srv, {"action": "query", "blueprintPath": "/Game/ABP.ABP",
                              "include": ["graphs"]})
    listed = [g["name"] for g in res.data.get("graphs", [])]
    if "AnimGraph" not in listed:
        failures.append("AnimGraph not listed under graphs: %r" % listed)
    else:
        print("GRAPHS_LISTED ok %r" % listed)

    # every listed name must be queryable by graphName (consistency regression)
    for name in listed:
        try:
            r = bp_mod.handle(_Server(), {"action": "query", "blueprintPath": "/Game/ABP.ABP",
                                          "include": ["graphs"], "graphName": name,
                                          "includeNodes": True})
            if r.data.get("nodes") is None:
                failures.append("graphName=%s returned no nodes field" % name)
        except RpcError as exc:
            failures.append("listed graph %s not queryable: %s" % (name, exc.code))
    if not failures:
        print("LISTED_EQUALS_QUERYABLE ok")

    # unknown graph name -> GRAPH_NOT_FOUND with availableGraphs hint
    try:
        bp_mod.handle(_Server(), {"action": "query", "blueprintPath": "/Game/ABP.ABP",
                                  "include": ["graphs"], "graphName": "NoSuchGraph"})
        failures.append("unknown graphName did not raise")
    except RpcError as exc:
        if exc.code != "GRAPH_NOT_FOUND":
            failures.append("unknown graph wrong code: %s" % exc.code)
        elif "AnimGraph" not in (exc.details or {}).get("availableGraphs", []):
            failures.append("GRAPH_NOT_FOUND missing availableGraphs: %r" % exc.details)
        else:
            print("GRAPH_NOT_FOUND_HINT ok")

    # --- P1-4: empty read -> capability False + reason, nodeCount=0 ---
    srv2 = _Server()
    res2 = bp_mod.handle(srv2, {"action": "query", "blueprintPath": "/Game/ABP.ABP",
                                "include": ["graphs"], "graphName": "AnimGraph",
                                "includeNodes": True})
    if res2.data.get("nodeCount") != 0:
        failures.append("empty read nodeCount != 0: %r" % res2.data.get("nodeCount"))
    elif srv2.capabilities.get("blueprintNodeRead") is not False:
        failures.append("empty read should set blueprintNodeRead=False: %r" % srv2.capabilities)
    elif res2.data.get("nodesUnavailable") != "NODES_PROTECTED_IN_ENGINE_PYTHON":
        failures.append("empty read missing reason code: %r" % res2.data.get("nodesUnavailable"))
    elif not any("NODES_PROTECTED_IN_ENGINE_PYTHON" in w for w in res2.warnings):
        failures.append("empty read missing warning: %r" % res2.warnings)
    else:
        print("CAPABILITY_EMPTY_HONEST ok nodeCount=0 flag=False")

    # --- P1-4: real nodes -> capability True ---
    bp_mod3, _ = _install([_Node()])
    srv3 = _Server()
    res3 = bp_mod3.handle(srv3, {"action": "query", "blueprintPath": "/Game/ABP.ABP",
                                 "include": ["graphs"], "graphName": "AnimGraph",
                                 "includeNodes": True})
    if res3.data.get("nodeCount", 0) < 1:
        failures.append("real nodes nodeCount < 1: %r" % res3.data.get("nodeCount"))
    elif srv3.capabilities.get("blueprintNodeRead") is not True:
        failures.append("real nodes should set blueprintNodeRead=True: %r" % srv3.capabilities)
    elif res3.data.get("nodesUnavailable"):
        failures.append("real nodes should not carry nodesUnavailable")
    else:
        print("CAPABILITY_REAL_TRUE ok nodeCount=%d" % res3.data["nodeCount"])

    # --- P1-4: nodes property RAISES (real AnimGraph behaviour) -> still honest ---
    bp_mod4, _ = _install([], raise_on_nodes=True)
    srv4 = _Server()
    res4 = bp_mod4.handle(srv4, {"action": "query", "blueprintPath": "/Game/ABP.ABP",
                                 "include": ["graphs"], "graphName": "AnimGraph",
                                 "includeNodes": True})
    if res4.data.get("nodeCount") != 0:
        failures.append("raising read nodeCount != 0: %r" % res4.data.get("nodeCount"))
    elif srv4.capabilities.get("blueprintNodeRead") is not False:
        failures.append("raising read should set flag False: %r" % srv4.capabilities)
    elif res4.data.get("nodesUnavailable") != "NODES_PROTECTED_IN_ENGINE_PYTHON":
        failures.append("raising read missing reason code: %r" % res4.data.get("nodesUnavailable"))
    elif not any("NODE_INSPECTION_UNSTABLE" in w for w in res4.warnings):
        failures.append("raising read missing NODE_INSPECTION_UNSTABLE warning: %r" % res4.warnings)
    else:
        print("CAPABILITY_RAISE_HONEST ok nodeCount=0 flag=False reason+warning")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("BLUEPRINT_GRAPHS_RESULT FAIL")
        return 1
    print("BLUEPRINT_GRAPHS_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())