# syntax=docker/dockerfile:1
# Pin the base image by digest in CI (see .github/workflows/ci.yml) so the
# tag can't be silently repointed to a different image later.
FROM python:3.12-slim AS builder

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

FROM python:3.12-slim

# Non-root, unprivileged user. UID/GID are fixed and non-zero so Kyverno's
# require-run-as-nonroot policy (and Kubernetes runAsNonRoot: true) can
# actually verify it — Kubernetes can't check an image's Dockerfile USER
# directive at admission time, only the resolved numeric UID, so this has
# to be explicit and numeric, not just a "nonroot" name.
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --no-create-home --shell /usr/sbin/nologin appuser

WORKDIR /app
COPY --from=builder /root/.local /home/appuser/.local
COPY app.py .

ENV PATH=/home/appuser/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN chown -R appuser:appgroup /app

USER 10001:10001

EXPOSE 8080

CMD ["python", "app.py"]
