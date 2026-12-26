# cert-manager

Installs [cert-manager](https://cert-manager.io/), which issues and renews TLS certificates in the cluster. **Install it only once per cluster.** Krateo doesn't refuse a second copy yet, and two of them would work on the same certificates. To check first, `kubectl get deployments -A -l app.kubernetes.io/name=cert-manager` must show nothing.
It brings no certificate issuer: that's the `cert-manager-issuers` blueprint.

## What must exist first
**The Gateway API definitions**, for example from the `gateway-api-crds` blueprint. This chart switches on cert-manager's Gateway API support, and
without the definitions cert-manager doesn't start. If you don't use the Gateway API, set this instead:

```yaml
cert-manager:
  config:
    gatewayAPI:
      enabled: false
```

## Delete it
Delete everything that uses it first. Without cert-manager nothing renews your certificates, and they expire.

**These stay in the cluster:**
- cert-manager's 6 resource definitions, and with them your issuers and certificates
- the Secrets with your certificates, and cert-manager's own Secret, whose name ends in `-webhook-ca`
