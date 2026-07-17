# Architecture

```mermaid
flowchart TB
    subgraph external["Outside the cluster"]
        dev["kubectl / browser"]
    end

    subgraph cluster["kind cluster"]
        subgraph ingress_ns["ingress-nginx namespace"]
            ingress["nginx Ingress Controller"]
        end

        subgraph kyverno_ns["kyverno namespace"]
            kyverno["Kyverno admission controller\n(validates every Pod at create time)"]
        end

        subgraph sealed_ns["kube-system"]
            sealedctl["Sealed Secrets controller\n(holds the private key, decrypts SealedSecrets)"]
        end

        subgraph payments["payments namespace\n(Pod Security: restricted)"]
            direction TB
            ing["Ingress: ledger-api.local"]
            svc["Service: ledger-api"]
            dep["Deployment: ledger-api\nSA: ledger-api (no k8s API access)\nnon-root, read-only rootfs, all caps dropped"]
            cm["ConfigMap: ledger-api-config"]
            sealed["SealedSecret: ledger-api-secrets\n(encrypted, safe to commit)"]
            secret["Secret: ledger-api-secrets\n(created in-cluster by the controller)"]
            rep["Deployment: reporting\nSA: reporting (get/list pods only)"]

            ing --> svc --> dep
            cm --> dep
            sealed -. decrypted by .-> sealedctl
            sealedctl -. writes .-> secret
            secret --> dep
            rep -. RBAC: get/list pods .-> apiserver
        end

        apiserver["kube-apiserver"]

        dev --> ingress --> ing
        kyverno -. admission webhook .-> apiserver
        dep -. proposed spec checked against .-> kyverno
        rep -. proposed spec checked against .-> kyverno
    end
```

## Why it's laid out this way

- **Kyverno sits in front of the API server as an admission webhook**, not
  inside the `payments` namespace. Every Pod spec — from `ledger-api`,
  `reporting`, or anything else — is checked before it's persisted. This is
  also why the original insecure `deployment.yaml` gets rejected: Kyverno
  doesn't care which team or pipeline submitted it.
- **`ledger-api`'s ServiceAccount has no RBAC Role bound to it at all**, and
  `automountServiceAccountToken: false`. It never calls the Kubernetes API,
  so there is nothing to authorize and no token worth stealing if the pod
  is compromised.
- **Secrets never touch git in plaintext.** The `SealedSecret` custom
  resource is safe to commit because only the in-cluster controller's
  private key (which never leaves the cluster) can decrypt it into the
  real `Secret` that `ledger-api`'s Deployment consumes.
