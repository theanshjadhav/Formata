"""Check the resolved private stack without printing environment values."""
import json
import sys

services = json.load(sys.stdin)["services"]
assert not services["web"].get("ports"), "Plain HTTP bypasses TLS"
assert services["web"]["environment"]["FORMATA_BACKEND"] == "http://api:8000"
for name in ("api", "worker"):
    service = services[name]
    assert service["build"]["dockerfile"] == "Dockerfile.workspace"
    assert service["environment"]["SECURE_COOKIE"] == "1"
    assert not service["environment"]["OPENAI_API_KEY"]
assert services["worker"]["depends_on"]["api"]["condition"] == "service_healthy"
assert [k for k, v in services.items() if v.get("ports")] == ["gateway"]
assert [p["host_ip"] for p in services["gateway"]["ports"]] == ["127.0.0.1"]
