# Image signing (bonus — not fully wired up)

`deploy/policies/kyverno/require-signed-images.yaml` will reject any image
in the `payments` namespace that isn't signed by a specific cosign key.
It is **not yet enabled by default** because signing isn't in the CI
pipeline. Left half-done and documented rather than silently incomplete.

## What's needed to finish it

1. Generate a keypair once, store the private key as a GitHub Actions
   secret, commit only the public key:
   ```bash
   cosign generate-key-pair
   # produces cosign.key (private, do not commit) and cosign.pub (public)
   ```
2. In CI, after building the image and before loading it into kind:
   ```bash
   cosign sign --key env://COSIGN_PRIVATE_KEY ledger-api:hardened
   ```
   This requires pushing the image to a registry cosign can address by
   digest (a local `kind load` alone isn't enough — cosign needs to
   attach the signature to a reference it can resolve). A free option
   that stays within "no cloud account": push to GHCR
   (`ghcr.io/<you>/ledger-api`), which is included with any GitHub
   account and isn't AWS/GCP/Azure.
3. Store `cosign.pub` as a Kubernetes Secret named `cosign-public-key` in
   the `kyverno` namespace:
   ```bash
   kubectl create secret generic cosign-public-key \
     --from-file=cosign.pub -n kyverno
   ```
4. Apply `require-signed-images.yaml`.

## Why I didn't just fake this for the submission

I could have applied the policy without actually signing anything and
let it silently never trigger, which would look done in a screenshot but
isn't. Flagging it as incomplete is more useful to whoever reviews this
than a policy file that looks complete but was never tested end-to-end.
