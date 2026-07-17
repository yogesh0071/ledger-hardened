# ledger-api — hardened deployment

Takes `ledger-api` from an insecure starter manifest to a hardened,
policy-enforced deployment on a fully local Kubernetes stack (kind +
Kyverno + Sealed Secrets + ingress-nginx). No cloud account used or
required.

## What was actually wrong, and what I changed

I read `app.py`, not just `deployment.yaml`, before touching anything —
Kubernetes-level hardening only closes off some attack paths, and I
wanted to know which ones it *couldn't* close before claiming this was
"production-grade."

### Application-level (fixed in `app/app.py`, not part of the original task list, but load-bearing)

| Issue | Original code | Risk | Fix |
|---|---|---|---|
| Unsafe YAML deserialization | `yaml.load(request.data)` on PyYAML 5.1 | Unauthenticated remote code execution — PyYAML's default loader honours `!!python/object` tags and can construct arbitrary Python objects | `yaml.safe_load()`, which only builds plain dict/list/str/int/etc. |
| SSRF | `requests.get(url)` with no validation | Pod can be made to hit the kube API server, other in-cluster services, or cloud metadata endpoints via `/fetch?url=` | Hostname allowlist + DNS-resolution check that rejects private/loopback/link-local targets, redirects disabled |
| EOL dependencies | Flask 0.12.2, Werkzeug 0.14.1, PyYAML 5.1, Python 3.6 | Multiple known CVEs, no security patches | Bumped to current stable releases |

**Why this matters for the infra work below:** a `runAsNonRoot` /
`readOnlyRootFilesystem` / dropped-capabilities container still executes
arbitrary attacker-supplied code if `/import` is left as-is — those
controls limit *what the attacker can do after* getting code execution,
they don't stop the RCE itself. Doing only the Kubernetes hardening and
leaving `app.py` untouched would have been checkbox security, not actual
security.

### Infrastructure-level (the core task)

| Requirement | What was done |
|---|---|
| Deployments/Services/ConfigMaps/Ingress | `deploy/base/` — `ledger-api` plus the `reporting` neighbour, both behind an nginx Ingress |
| `securityContext` hardening | `runAsNonRoot`, `readOnlyRootFilesystem`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault` on every container, at both pod and container level |
| Resources + probes | CPU/memory requests and limits, liveness + readiness probes on `ledger-api` (the `reporting` sidecar has no HTTP surface to probe, so it's excluded deliberately — noted inline in its manifest) |
| Dedicated least-privilege ServiceAccount + RBAC | `ledger-api` gets its own SA with **no Role bound and no token mounted** (it never calls the k8s API — see rationale in `deploy/base/rbac.yaml`); `reporting` gets a minimal `get`/`list` Role on Pods only |
| Secrets out of git | Sealed Secrets — `deploy/base/sealedsecret.yaml` is the committed, encrypted artifact; the plaintext template in `secret.local.yaml` is gitignored and only exists so you can generate your own sealed version |
| Admission guardrails | Kyverno `ClusterPolicy` resources rejecting root containers and `:latest`-tagged images, enforced (not just audited) |

### Bonus

- RBAC personas (`developer` / `operator` / `admin`) in
  `deploy/policies/rbac-personas/personas.yaml` — namespace-scoped even
  for `admin`, so no persona can reach into other namespaces or edit the
  Kyverno policies constraining this one.
- Pod Security Standards `restricted` enforced at the namespace level
  (`deploy/base/namespace.yaml`) — this is a second, independent
  enforcement layer from Kyverno, built into Kubernetes itself since 1.25.
- CI (`.github/workflows/ci.yml`) doesn't just build the image — it spins
  up a real kind cluster, applies every policy, and **asserts that
  `deploy/original-insecure/deployment.yaml` is rejected**. If someone
  weakens a policy later, this pipeline goes red.
- `require-signed-images.yaml` — cosign image signature verification.
  Marked as bonus-on-top-of-bonus because it needs a signing step in CI
  that the base pipeline doesn't yet run; see `docs/image-signing.md` for
  what's left to wire up honestly rather than pretending it's finished.

## Running it locally

```bash
git clone <this-repo>
cd ledger-hardened
chmod +x scripts/setup-local.sh
./scripts/setup-local.sh
```

Then, in order:

```bash
kubectl apply -f deploy/base/namespace.yaml
kubectl apply -f deploy/base/serviceaccount.yaml
kubectl apply -f deploy/base/rbac.yaml
kubectl apply -f deploy/base/configmap.yaml

# Seal your own secret (see deploy/base/sealedsecret.yaml header for the
# exact kubeseal command), then:
kubectl apply -f deploy/base/sealedsecret.yaml

kubectl apply -f deploy/base/deployment.yaml
kubectl apply -f deploy/base/deployment-reporting.yaml
kubectl apply -f deploy/base/service.yaml
kubectl apply -f deploy/base/ingress.yaml

kubectl apply -f deploy/policies/kyverno/disallow-root-user.yaml
kubectl apply -f deploy/policies/kyverno/disallow-latest-tag.yaml
kubectl apply -f deploy/policies/rbac-personas/personas.yaml
```

Prove the guardrail works:

```bash
kubectl apply -f deploy/original-insecure/deployment.yaml
# expect: error validating data ... admission webhook "validate.kyverno.svc-fail" denied the request
```

Curl the app through ingress:

```bash
curl http://ledger-api.local:8080/health --resolve ledger-api.local:8080:127.0.0.1
```

## What I'm not claiming

- `require-signed-images.yaml` isn't wired into CI yet — treat it as a
  documented next step, not a finished feature. I'd rather flag that
  clearly than have you find out during a demo.
- The `/fetch` allowlist is a starting point (`example.com`), not a
  real production allowlist — you'd replace it with whatever internal
  services this app is actually meant to reach.
- This hasn't been run against a real production traffic pattern, so the
  resource `requests`/`limits` are reasonable defaults for a small Flask
  app, not numbers derived from load testing.

See `docs/architecture.md` for the full diagram and the reasoning behind
each boundary.
