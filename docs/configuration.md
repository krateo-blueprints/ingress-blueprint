---
type: Configuration
title: ingress-blueprint configuration
description: The curated value surface exposed by each edge blueprint — agentgateway, cert-manager, cert-manager-issuers, trust-manager, internal-ca-bundle, external-dns and gateway-api-crds.
resource: ingress-blueprint
tags:
  - krateo
  - configuration
  - values
  - gateway-api
timestamp: 2026-11-15T00:00:00+00:00
---

# Configuration

Each chart's surface is deliberately small. Anything exposed becomes part of the generated
CRD contract, which is harder to remove later than to add, so upstream defaults apply to
everything not listed. The authoritative contract for each chart is its `values.schema.json`;
see [API](api.md). This page describes the practical surface.

## agentgateway

| Key | Type | Default | Notes |
|---|---|---|---|
| `gatewayClassName` | string | `agentgateway` | Name of the `GatewayClass` this edge creates. Also written to the `agentgateway:` passthrough. |
| `controllerName` | string | `agentgateway.dev/agentgateway` | Written to `GatewayClass.spec.controllerName` **and** the controller's `AGW_CONTROLLER_NAME`; the two must be equal or the class is never reconciled. |
| `gateway.name` | string | `krateo-gateway` | Must match the installer's `exposure.gatewayRef.name` and `cert-manager-issuers`' `acme.gatewayRef.name`. |
| `gateway.listeners` | list | one HTTP `:80` listener | Passed through verbatim to `Gateway.spec.listeners`. The default serves ACME HTTP-01 and HTTP `HTTPRoute`s; add an HTTPS `:443` listener with a cert-manager cert for production. |
| `gateway.addresses` | list | unset (ephemeral) | Optional. Pin the Gateway to a pre-reserved address so it survives a cluster rebuild. Unset lets the cloud assign an ephemeral address that changes on rebuild, invalidating published DNS records. |
| `gateway.annotations` | map | unset | Optional. Set `cert-manager.io/cluster-issuer` here to have cert-manager's gateway-shim issue a Certificate for every listener declaring `tls.certificateRefs`. |

The `agentgateway:` and `agentgateway-crds:` keys are static passthroughs to the upstream
subcharts, set by this blueprint's `values.yaml`. Keep `controllerName`/`gatewayClassName` in
sync between the top-level values and the passthrough — Helm cannot template subchart values.

## cert-manager

Installs the operator and CRDs only; there is no curated top-level surface. Two settings are
fixed in `values.yaml`:

- `cert-manager.crds.enabled: true` — CRDs ship with the operator, so `cert-manager.io/v1` is
  served before any Issuer is applied.
- `cert-manager.config.gatewayAPI.enabled: true` — turns on the gateway-shim. Without it a
  Gateway annotated with `cert-manager.io/cluster-issuer` is silently ignored and HTTPS is
  never served.

## cert-manager-issuers

| Key | Type | Default | Notes |
|---|---|---|---|
| `internalCA.enabled` | boolean | `true` | Always-on self-signed CA chain — the platform trust anchor. Certificates it issues are not publicly trusted. The root `Certificate` lives 10 years, renews 1 year before expiry and **keeps its private key** (`rotationPolicy: Never`), so a renewal never invalidates the certificates it signed. Changing the key is a planned procedure ([usage](usage.md#rotate-the-internal-root-cas-key)). |
| `internalCA.name` | string | `krateo-selfsigned-ca` | Name of the CA `ClusterIssuer`. |
| `internalCA.namespace` | string | `""` (the release namespace) | Where the root CA `Certificate` and its Secret `krateo-root-ca-key-pair` are written. Must be cert-manager's cluster resource namespace (by default the namespace cert-manager runs in), or the CA `ClusterIssuer` never becomes Ready. Set it when cert-manager runs elsewhere; the namespace must exist. trust-manager's trust namespace must be the same, for `internal-ca-bundle`. |
| `acme.enabled` | boolean | `false` | Public HTTP-01 issuer. Enable only once public DNS resolves to the Gateway. |
| `acme.email` | string | `""` | **Required** when `acme.enabled` is true; a render-time guard fails an empty value. |
| `acme.server` | string | Let's Encrypt production | ACME directory URL. |
| `acme.gatewayRef.name` / `.namespace` | string | `krateo-gateway` / `krateo-system` | The Gateway that serves the HTTP-01 challenge (Gateway API, not Ingress). |
| `acmeDns01.enabled` | boolean | `false` | Second ACME issuer solving DNS-01. Required for **wildcard** certificates, which HTTP-01 cannot issue. |
| `acmeDns01.email` | string | `""` | Required when enabled. |
| `acmeDns01.solver` | object | unset | **Required when enabled.** The ACME `dns01` solver, passed verbatim to the ClusterIssuer: exactly one key naming the DNS provider (`cloudflare`, `route53`, `cloudDNS`, `azureDNS`, `webhook`, ...) with that provider's configuration. cert-manager validates the inside; this chart lists no providers. Replaces the removed `acmeDns01.cloudflare` (setting that fails the render): `solver: {cloudflare: {apiTokenSecretRef: {name: cloudflare-api-token, key: api-token}}}`. The Secret lives in cert-manager's cluster resource namespace. |

## trust-manager

Installs the operator, its `Bundle` CRD and admission webhook. Every upstream value goes under
the `trust-manager:` key, and upstream's defaults apply. Two values are typed, because the
platform derives them:

| Key | Type | Default | Notes |
|---|---|---|---|
| `trust-manager.app.trust.namespace` | string (DNS-1123 label) | `cert-manager` (upstream) | The only namespace trust-manager reads `Bundle` sources from. Must be `cert-manager-issuers`' `internalCA.namespace`. |
| `trust-manager.app.targetNamespaces` | array of DNS-1123 labels, unique | unset (upstream) | Namespaces trust-manager may write `Bundle` targets into. Set: its ConfigMap rights are Roles in these namespaces plus the trust and release namespaces. Unset: a ClusterRole grants ConfigMap create, patch and delete in every namespace. List exactly `internal-ca-bundle`'s `target.namespaces`. |

The installer's `features.internalTls` sets both, from `internalTls.certManagerNamespace` and
`internal-ca-bundle.target.namespaces`.

## internal-ca-bundle

| Key | Type | Default | Notes |
|---|---|---|---|
| `name` | string | `krateo-internal-ca` | The `Bundle`'s name, and the name of the ConfigMap written in each target namespace. |
| `target.key` | string | `ca.crt` | The ConfigMap key the CA certificate is written under. |
| `target.namespaces` | array of strings | `[]` | **Required**: the namespaces to write the ConfigMap in. A render-time guard fails an empty list, because a `Bundle` without a namespace selector writes to every namespace. |

The source is fixed, not a value: the Secret `krateo-root-ca-key-pair`, key `ca.crt`, which
`cert-manager-issuers` writes. Only the public certificate is copied. trust-manager reads the
source from its trust namespace (`trust-manager.app.trust.namespace`), which must be `cert-manager-issuers`'
`internalCA.namespace`.

## external-dns

Everything lives under the `external-dns` key, using the upstream chart's own value names,
because Helm cannot carry a curated top-level field into the subchart (see
[Architecture](overview.md)).

| Key (under `external-dns.external-dns`) | Type | Default | Notes |
|---|---|---|---|
| `provider.name` | string | none | **Required, no default** (upstream would silently use `aws`). Any provider the upstream external-dns chart and image support, passed as `--provider=<name>`; `webhook` selects an out-of-tree provider. Not an enum. |
| `provider.webhook` | object | unset | Upstream's out-of-tree provider sidecar, used with `provider.name: webhook`. Passed through untouched. |
| `extraArgs` | object | `{}` | Extra external-dns flags (flag name to value; a list value repeats the flag), for provider settings that are not credentials. Passed through untouched. |
| `domainFilters` | list | none | **Required, no default** (a claim that omits it is refused at admission). Zones this instance may manage. An empty list allows every zone the credential can reach — strongly discouraged. |
| `policy` | string | `sync` | The schema's own default reads `upsert-only`, but `values.yaml` sets `sync` and the generated default follows `values.yaml`. `sync` creates **and deletes** records to match cluster state (records vanish on teardown); `upsert-only` never deletes; `create-only` only adds. |
| `sources` | list | `[gateway-httproute, service]` | Resources to derive records from. `gateway-httproute` is required for the agentgateway edge. |
| `txtOwnerId` | string | none | **Required**, and must be unique per cluster sharing a zone, or clusters overwrite each other's records. |
| `env` | list | none | **Required.** The provider credential as env vars sourced from an out-of-band Secret. Cloudflare expects `CF_API_TOKEN`; other providers use their own names. |

Only the keys in the table above are declared (`provider.name`, `provider.webhook`, `extraArgs`,
`domainFilters`, `policy`, `sources`, `txtOwnerId`, `env`). Any other upstream chart value
(for example `serviceAccount`, `secretConfiguration` or `resources` in the upstream chart) is **not**
declared in the generated definition, so the API server drops it from a claim and it never reaches
the workload. There is no escape hatch: a setting that is needed has to be declared in this
schema first.

## gateway-api-crds

No tunable values. Ships the upstream standard CRDs (bundle-version v1.7.1) verbatim; upgrade
by re-vendoring `files/standard-install.yaml` and bumping the chart `appVersion`.

Every CRD is rendered with `helm.sh/resource-policy: keep`: helm never deletes them, whether a
release is uninstalled or a parent chart stops rendering this one. After an uninstall they stay, with
every Gateway and HTTPRoute, and keep the old release's ownership annotations. Delete them by hand
for a full teardown. To install them from a release of another name or namespace, first move
`meta.helm.sh/release-name` and `meta.helm.sh/release-namespace` on each CRD, or helm refuses with
`invalid ownership metadata`.
