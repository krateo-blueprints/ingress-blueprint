#!/usr/bin/env python3
"""Two contradictions between a chart's values.schema.json and its defaults, for a required key.

1. values.yaml sets the key to an empty placeholder ("", [], {} or null). Helm validates the
   merged values against the schema, so the placeholder satisfies `required` for a direct
   `helm install` or `helm template` and hides the omission from the schema check. (core-provider
   does not copy values.yaml into the generated definition: it only replaces defaults the schema
   already declares and adds none, so this is about Helm's own check, not the CRD.)
2. The schema itself declares an empty `default` for the key. That one DOES reach the generated
   definition: the apiserver fills the default in, `required` never fires, and the chart's
   render-time guard then refuses the empty value, so the claim is accepted at admission and fails
   later.

Either way the key must be absent / without a default, so an omitted claim is refused up front;
the render-time guard stays as the second line.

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


def empty_schema_defaults(schema, path=""):
    """Paths of required keys whose schema declares an empty default."""
    found = []
    if not isinstance(schema, dict):
        return found
    props = schema.get("properties") or {}
    for key in schema.get("required", []):
        child = props.get(key)
        if isinstance(child, dict) and "default" in child and child["default"] in EMPTY:
            found.append(f"{path}/{key}")
    for key, child in props.items():
        found += empty_schema_defaults(child, f"{path}/{key}")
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
        for p in empty_schema_defaults(schema):
            bad.append(f"{os.path.dirname(sf)}: required {p} has an empty default in values.schema.json")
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
    # A required key with an empty schema default is refused; a non-empty default, a default on a
    # key that is not required, and no default are accepted.
    sch = {"required": ["a", "b", "c"], "properties": {
        "a": {"default": []}, "b": {"default": "x"}, "c": {}, "d": {"default": []},
        "n": {"required": ["m"], "properties": {"m": {"default": ""}}}}}
    assert empty_schema_defaults(sch) == ["/a", "/n/m"]
    assert empty_schema_defaults({"properties": {"d": sch["properties"]["d"]}}) == []
    assert empty_schema_defaults({"required": ["a"], "properties": {"a": {"default": False}}}) == []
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
