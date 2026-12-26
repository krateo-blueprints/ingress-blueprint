# trust-manager

Installs [trust-manager](https://cert-manager.io/docs/trust/trust-manager/), which distributes trusted CA certificates to the namespaces of the cluster.
**Install it only once per cluster.** Krateo doesn't refuse a second copy yet: the copy takes over the objects of the first, and deleting the copy
removes the first trust-manager with them. To check first, `kubectl get deployments -A -l app.kubernetes.io/name=trust-manager` must show nothing. It brings no `Bundle`: the platform's own is in the `internal-ca-bundle` blueprint.

## What must exist first
- **cert-manager**, which issues trust-manager's own certificate.
- **The namespace it reads CA certificates from**, `cert-manager` by default (`trust-manager.app.trust.namespace`).

## Delete it
Delete everything that uses it first. Without trust-manager nothing updates the distributed certificates any more.

**These stay in the cluster:**
- the resource definition `bundles.trust.cert-manager.io`, and with it your Bundles
- the Secret `trust-manager-tls` with its own certificate
