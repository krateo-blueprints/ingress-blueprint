#!/usr/bin/env python3
"""Fail when a default declared in a chart's values.schema.json differs from values.yaml.

Why: core-provider makes the generated definition's defaults follow values.yaml where the schema
declares a default, while the schema's own text is what a reader and the docs see. When the two
disagree, a chart installed on its own (helm install) and a claim through core-provider behave
differently, and one of them is not what the schema promises. external-dns shipped
`policy: upsert-only` in the schema and `policy: sync` in values.yaml, so a chart installed alone
deleted DNS records without anyone choosing it.

Only keys present in BOTH files are compared (a schema default with no values.yaml key is fine:
Helm then has no default and the schema's applies). Object defaults are not compared as a whole;
their leaves are compared one by one.

Usage:  check_schema_defaults_match_values.py [repo-dir]    scan every <chart>/values.schema.json
        check_schema_defaults_match_values.py --self-test   prove the scan accepts and rejects
"""
import glob
import json
import os
import sys

import yaml

MISSING = object()


def lookup(values, path):
    for key in path:
        if not isinstance(values, dict) or key not in values:
            return MISSING
        values = values[key]
    return values


def mismatches(schema, values):
    """(dotted path, schema default, values.yaml value) where both exist and differ."""
    found = []

    def walk(node, path):
        if not isinstance(node, dict):
            return
        if path and "default" in node and not isinstance(node["default"], dict):
            val = lookup(values, path)
            if val is not MISSING and val != node["default"]:
                found.append((".".join(path), node["default"], val))
        for key, child in (node.get("properties") or {}).items():
            walk(child, path + [key])

    walk(schema, [])
    return found


def scan(root):
    bad, charts = [], 0
    for sf in sorted(glob.glob(os.path.join(root, "*", "values.schema.json"))):
        vf = os.path.join(os.path.dirname(sf), "values.yaml")
        if not os.path.exists(vf):
            continue
        charts += 1
        schema = json.load(open(sf))
        values = yaml.safe_load(open(vf)) or {}
        for path, want, got in mismatches(schema, values):
            bad.append(f"{os.path.dirname(sf)}: {path}: schema default {want!r}, values.yaml {got!r}")
    return charts, bad


def self_test():
    schema = {"properties": {
        "a": {"default": "x"}, "b": {"default": [1]}, "c": {"default": "y"},
        "n": {"default": {}, "properties": {"m": {"default": 1}, "o": {"default": 2}}}}}
    assert mismatches(schema, {"a": "x", "b": [1], "n": {"m": 1}}) == []
    assert mismatches(schema, {}) == []                       # no values.yaml key: accepted
    assert mismatches(schema, {"a": "z"}) == [("a", "x", "z")]
    assert mismatches(schema, {"b": []}) == [("b", [1], [])]
    assert mismatches(schema, {"n": {"m": 9}}) == [("n.m", 1, 9)]   # leaves of an object compared
    assert mismatches(schema, {"n": {"x": 1}}) == []           # object default itself not compared
    print("self-test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        sys.exit(0)
    charts, bad = scan(sys.argv[1] if len(sys.argv) > 1 else ".")
    print(f"{charts} charts scanned")
    for b in bad:
        print(f"FAIL {b}")
    if charts == 0:
        print("FAIL no chart scanned")
        sys.exit(1)
    sys.exit(1 if bad else 0)
