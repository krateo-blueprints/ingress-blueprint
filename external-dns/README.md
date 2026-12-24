# external-dns

Installs [ExternalDNS](https://kubernetes-sigs.github.io/external-dns/), which creates DNS records for the Services and Gateway routes of the cluster at your DNS provider.

## What must exist first
- **The Gateway API definitions**, for example from the `gateway-api-crds` blueprint, as long as `gateway-httproute` is among the `sources`. It is by default.
- **A Secret with your DNS provider's token**, in the namespace of this installation. Reference it under `env`. Never enter the token itself.

## What you must enter

```yaml
external-dns:
  provider:
    name: cloudflare            # your DNS provider
  domainFilters: [example.org]  # the only zones it may change
  txtOwnerId: my-cluster        # different for every cluster that shares a zone
  env:
    - name: CF_API_TOKEN        # the name your provider expects
      valueFrom:
        secretKeyRef: {name: dns-token, key: token}
```

`policy` decides about deletion: `upsert-only` (default) never deletes a DNS record, `sync` does.

## Delete it
Delete everything that uses it first. The DNS records it created stay at your provider: remove the ones you no longer need there.

**These stay in the cluster:**
- the resource definition `dnsendpoints.externaldns.k8s.io`
