#!/usr/bin/env python3
"""Fail when a chart's values.yaml carries an empty placeholder for a key its schema requires.

Why: core-provider builds a chart's definition from values.schema.json and its defaults. A
required key that values.yaml sets to "" or [] or {} (or null) is satisfied by the placeholder,
so a claim that omits the key is accepted and fails only later, at render time. The key must be
absent from values.yaml; the render-time guard stays as the second line.

Usage:  check_required_placeholders.py [repo-dir]     scan every <chart>/values.schema.json
        check_required_placeholders.py --self-test    prove the scan accepts and rejects
"""
import glob
import json
import os
import sys

import yaml

EMPTY = ("", [], {}, None)

# The only null a required key may carry, by chart and path. A null here is not a placeholder: it
# DELETES a default the upstream subchart would otherwise supply, so that an omitted key fails
# instead of silently taking upstream's value. Only null is excused (an empty string at the same
# path is still refused), and only for the exact chart and path named; add nothing here without a
# reason that says what default is being deleted.
NULL_DELETES_UPSTREAM_DEFAULT = {
    ("external-dns", "/external-dns/provider/name"):
        "deletes the upstream external-dns chart's provider.name default (aws), which would "
        "otherwise be used silently when a claim omits the provider",
}


def empty_placeholders(schema, values, path="", chart=None):
    """Paths of required keys that the values set to an empty placeholder."""
    found = []
    if not isinstance(schema, dict):
        return found
    for key in schema.get("required", []):
        if isinstance(values, dict) and key in values and values[key] in EMPTY:
            if values[key] is None and (chart, f"{path}/{key}") in NULL_DELETES_UPSTREAM_DEFAULT:
                continue
            found.append(f"{path}/{key}")
    for key, child in (schema.get("properties") or {}).items():
        sub = values.get(key) if isinstance(values, dict) else None
        found += empty_placeholders(child, sub, f"{path}/{key}", chart)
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
        for p in empty_placeholders(schema, values, "", os.path.basename(os.path.dirname(sf))):
            bad.append(f"{os.path.dirname(sf)}: required {p} is an empty placeholder in values.yaml")
    return charts, bad


def self_test():
    schema = {"required": ["a", "b"], "properties": {"b": {"required": ["c"]}}}
    assert empty_placeholders(schema, {"a": "x", "b": {"c": 1}}) == []
    assert empty_placeholders(schema, {}) == []
    assert empty_placeholders(schema, {"a": ""}) == ["/a"]
    assert empty_placeholders(schema, {"a": "x", "b": {"c": []}}) == ["/b/c"]
    assert empty_placeholders(schema, {"a": {}, "b": {"c": None}}) == ["/a", "/b/c"]
    # The null exception is narrow: that chart and path, and null only.
    chart, path = "external-dns", "/external-dns/provider/name"
    deep = {"required": ["external-dns"], "properties": {"external-dns": {
        "required": ["provider"], "properties": {"provider": {"required": ["name"]}}}}}
    null = {"external-dns": {"provider": {"name": None}}}
    assert empty_placeholders(deep, null, "", chart) == []
    assert empty_placeholders(deep, null, "", "other-chart") == [path]
    assert empty_placeholders(deep, null, "", None) == [path]
    assert empty_placeholders(deep, {"external-dns": {"provider": {"name": ""}}}, "", chart) == [path]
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
