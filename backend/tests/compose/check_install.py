"""Opt-in integration test for a disposable Compose project on a clean runner."""

import os
import subprocess
import time
from hashlib import sha256

import httpx
import pytest


def test_rejects_changed_download():
    with pytest.raises(ValueError, match="checksum"):
        verify_download(b"changed", sha256(b"preview").hexdigest())


def test_clean_install():
    project = os.environ["COMPOSE_PROJECT_NAME"]
    if not project.startswith("formata-check-"):
        pytest.fail("Use an isolated formata-check- project")
    compose = ["docker", "compose", "-p", project]
    with httpx.Client(
        base_url="http://127.0.0.1:3000/api/v1/", trust_env=False
    ) as client:
        wait_ready(client)
        sample = b"id,name\n001, Alice \n002,Bob\n002,Bob\n"
        upload = client.post(
            "datasets", files={"file": ("sample.csv", sample, "text/csv")}
        )
        dataset = "datasets/" + upload.raise_for_status().json()["id"]
        # A background-task fallback must not satisfy the worker check.
        subprocess.run(compose + ["stop", "worker"], check=True, timeout=45)
        key = client.post(dataset + "/analyze").raise_for_status().json()["job_id"]
        assert client.get(f"jobs/{key}").raise_for_status().json()["status"] == "queued"
        subprocess.run(compose + ["start", "worker"], check=True, timeout=45)
        assert wait_job(client, key) == upload.json()["id"]
        plan = job(client, dataset + "/plans", json={"hosted": False})
        preview = job(client, f"plans/{plan}/preview?revision=1")
        path = f"previews/{preview}"
        expected = client.get(path + "/diff").raise_for_status().json()["sha"]
        subprocess.run(compose + ["stop"], check=True, timeout=90)
        subprocess.run(
            compose + ["up", "-d", "--no-build", "--wait"], check=True, timeout=150
        )
        wait_ready(client)
        assert client.get(path + "/diff").raise_for_status().json()["sha"] == expected
        download = f"executions/{preview}/download"
        assert client.get(download).status_code == 409
        assert client.post(path + "/approve", json={"confirmed": []}).status_code == 409
        client.post(path + "/approve", json={"confirmed": [0]}).raise_for_status()
        data = client.get(download).raise_for_status().content
        verify_download(data, expected)
        assert data.decode("utf-8-sig").splitlines() == [
            "id,name",
            "001,Alice",
            "002,Bob",
        ]
        print("Preview and download SHA-256 matched", expected)


def verify_download(data, expected):
    if sha256(data).hexdigest() != expected:
        raise ValueError("Download checksum differs from the preview")


def wait_ready(client):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            if client.get("datasets").status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(1)
    pytest.fail("Workspace proxy did not reach the API")


def job(client, path, **kwargs):
    response = client.post(path, **kwargs).raise_for_status()
    assert response.status_code == 202
    return wait_job(client, response.json()["job_id"])


def wait_job(client, key):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        result = client.get(f"jobs/{key}").raise_for_status().json()
        if result["status"] == "completed":
            return result["result"]
        assert result["status"] in ("queued", "running")
        time.sleep(0.5)
    pytest.fail("Worker did not finish the queued job")
