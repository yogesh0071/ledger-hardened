import ipaddress
import os
import socket
import hashlib
from urllib.parse import urlparse

import requests
import yaml
from flask import Flask, request, jsonify

app = Flask(__name__)

STRIPE_API_KEY = os.environ.get("STRIPE_API_KEY", "")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")

LEDGER = [
    {"id": "txn_1001", "pan": "4242424242424242", "amount": 4200, "currency": "USD", "status": "captured"},
    {"id": "txn_1002", "pan": "5555555555554444", "amount": 1899, "currency": "EUR", "status": "refunded"},
]

# Only these hosts may be reached via /fetch. Everything else — including
# link-local (169.254.0.0/16, covers cloud metadata endpoints), loopback,
# and RFC1918 private ranges — is rejected before any request is made.
FETCH_ALLOWLIST = {"example.com", "api.example.com"}


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/tokenize", methods=["POST"])
def tokenize():
    payload = request.get_json(silent=True) or {}
    pan = payload.get("pan", "")
    token = "tok_" + hashlib.sha256(pan.encode()).hexdigest()[:24]
    return jsonify(token=token, last4=pan[-4:])


@app.route("/transactions")
def transactions():
    return jsonify(transactions=LEDGER)


@app.route("/import", methods=["POST"])
def import_config():
    # yaml.safe_load only ever builds plain Python dict/list/str/int/etc.
    # It cannot construct arbitrary Python objects, which is what made the
    # original yaml.load() call an unauthenticated remote code execution
    # primitive (PyYAML's default Loader honours !!python/object tags).
    try:
        config = yaml.safe_load(request.data)
    except yaml.YAMLError as exc:
        return jsonify(error="invalid yaml", detail=str(exc)), 400
    return jsonify(loaded=str(config))


def _is_safe_target(hostname: str) -> bool:
    """Reject anything that resolves to a non-public address."""
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            return False
    return True


@app.route("/fetch")
def fetch():
    url = request.args.get("url", "")
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        return jsonify(error="only http/https schemes are allowed"), 400
    if parsed.hostname is None:
        return jsonify(error="url must include a hostname"), 400
    if parsed.hostname not in FETCH_ALLOWLIST:
        return jsonify(error="host not in allowlist"), 403
    if not _is_safe_target(parsed.hostname):
        return jsonify(error="target resolves to a disallowed address"), 403

    resp = requests.get(url, timeout=5, allow_redirects=False)
    return jsonify(status_code=resp.status_code, body=resp.text[:2048])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
