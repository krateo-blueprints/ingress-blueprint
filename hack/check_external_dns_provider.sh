#!/usr/bin/env bash
# The external-dns chart has no default provider. Upstream falls back to `aws` when the
# provider is absent, so external-dns/values.yaml sets provider.name to null to delete that
# default (see the comment there). How Helm treats a null for a subchart value has differed
# between versions, and helm-unittest renders with its own engine, not the installed binary, so
# this runs `helm template` with whichever helm is on PATH. CI runs it under each helm version.
#
# Every refusal must carry the schema's message for provider.name, so an unrelated failure
# (a missing guard value, a network error) cannot pass as a refusal.
#
# Usage: hack/check_external_dns_provider.sh   (from the repo root, Chart.yaml version stamped)
set -uo pipefail

chart=external-dns
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

helm version --short
helm dependency build "$chart" >/dev/null || { echo "FAIL helm dependency build"; exit 1; }

# Everything the chart requires except the provider.
common='  txtOwnerId: ci
  domainFilters: [example.com]
  env:
    - name: CF_API_TOKEN
      valueFrom:
        secretKeyRef: {name: s, key: k}'

fail=0

refused() { # name, provider-yaml
  local name=$1 prov=$2 out
  printf 'external-dns:\n%s\n%s\n' "$prov" "$common" >"$work/v.yaml"
  if out=$(helm template ed "$chart" -f "$work/v.yaml" 2>&1); then
    echo "FAIL $name: rendered, expected a refusal"; fail=1; return
  fi
  if grep -Eq "/external-dns/provider.*missing propert.*'name'" <<<"$out"; then
    echo "ok   $name: refused with the missing-name message"
  else
    echo "FAIL $name: refused, but not with the missing-name message:"; sed 's/^/     /' <<<"$out" | head -8; fail=1
  fi
}

refused "provider omitted" ""
refused "provider: {}" "  provider: {}"
refused "webhook only, no name" "  provider:
    webhook:
      args: [--a]"

printf 'external-dns:\n  provider:\n    name: digitalocean\n%s\n' "$common" >"$work/v.yaml"
if out=$(helm template ed "$chart" -f "$work/v.yaml" 2>&1); then
  n=$(grep -c -- '- --provider=' <<<"$out")
  if [ "$n" = 1 ] && grep -q -- '- --provider=digitalocean$' <<<"$out"; then
    echo "ok   explicit provider renders exactly --provider=digitalocean"
  else
    echo "FAIL explicit provider: expected exactly one --provider=digitalocean, got:"; grep -- '--provider=' <<<"$out"; fail=1
  fi
else
  echo "FAIL explicit provider did not render:"; sed 's/^/     /' <<<"$out" | head -8; fail=1
fi

exit $fail
