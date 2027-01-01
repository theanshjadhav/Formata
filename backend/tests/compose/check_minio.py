"""Exercise the optional overlay inside a disposable API container."""

import os
import time
import unittest
from hashlib import sha256

import httpx
from app.workspace import store, tasks
from sqlalchemy.orm import Session


class InventoryTest(unittest.TestCase):
    def test_detects_leaks_and_collateral_deletion(self):
        for actual in ({"live/source", "expired/diff"}, set()):
            with self.assertRaisesRegex(AssertionError, "inventory"):
                check_inventory(actual, {"live/source"})


def check_inventory(actual, expected):
    assert expected == actual, "Unexpected MinIO inventory"


def inventory():
    pages = (
        store.client().get_paginator("list_objects_v2").paginate(Bucket=store.bucket)
    )
    return {obj["Key"] for page in pages for obj in page.get("Contents", [])}


def job(api, path, **kwargs):
    response = api.post(path, **kwargs).raise_for_status()
    key = response.json()["job_id"]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        data = api.get(f"jobs/{key}").raise_for_status().json()
        if data["status"] == "completed":
            return data["result"]
        assert data["status"] in ("queued", "running"), "Worker job failed"
        time.sleep(0.5)
    raise TimeoutError("Worker job timed out")


def publish(api):
    raw = b"id,name\n001, Alice \n002,Bob\n"
    upload = api.post(
        "datasets", files={"file": ("sample.csv", raw)}
    ).raise_for_status()
    key = upload.json()["id"]
    path = f"datasets/{key}"
    assert job(api, path + "/analyze") == key
    plan = job(api, path + "/plans", json={"hosted": False})
    preview = job(api, f"plans/{plan}/preview?revision=1")
    diff = api.get(f"previews/{preview}/diff").raise_for_status().json()
    api.post(f"previews/{preview}/approve", json={"confirmed": []}).raise_for_status()
    download = f"executions/{preview}/download"
    csv = api.get(download).raise_for_status().content
    assert sha256(csv).hexdigest() == diff["sha"]
    assert csv.decode("utf-8-sig").splitlines() == ["id,name", "001,Alice", "002,Bob"]
    with Session(store.db) as session:
        source = session.get(store.Record, key).data["source"]
        candidate = session.get(store.Record, preview).data
        keys = {source, candidate["output"], candidate["diff"]}
        assert len(keys) == 3 and all(k.startswith(key + "/") for k in keys)
        assert store.read(source) == raw
        assert store.read(candidate["output"]) == csv
    return key, download, keys


def verify_removed(api, key, download, remaining):
    assert api.get(f"datasets/{key}").status_code == 404
    assert api.get(download).status_code == 404
    with Session(store.db) as session:
        assert session.query(store.Record).filter_by(dataset=key).count() == 0
    check_inventory(inventory(), remaining)


def verify_lifecycle():
    if (
        not __debug__
        or os.getenv("S3_ENDPOINT") != "http://storage:9000"
        or store.bucket != "formata"
        or tasks.broker != "redis://redis:6379/0"
    ):
        raise RuntimeError("Requires a disposable MinIO Compose stack")
    with Session(store.db) as session:
        assert session.query(store.Record).count() == 0, "Expected an empty database"
    check_inventory(inventory(), set())
    with httpx.Client(
        base_url="http://127.0.0.1:8000/api/v1/",
        headers={"x-formata": "workspace"},
        trust_env=False,
    ) as api:
        first, first_url, first_keys = publish(api)
        second, second_url, second_keys = publish(api)
        check_inventory(inventory(), first_keys | second_keys)
        print("Worker processed both sources and both API downloads matched MinIO")
        api.delete(f"datasets/{first}").raise_for_status()
        verify_removed(api, first, first_url, second_keys)
        api.get(second_url).raise_for_status()
        print("Deletion purged three objects and preserved the other download")
        # Age only the second synthetic dataset, then run normal worker cleanup.
        with Session(store.db) as session:
            session.get(store.Record, second).created = time.time() - 86401
            session.commit()
        tasks.recover.delay()
        deadline = time.monotonic() + 60
        while api.get(second_url).status_code != 404:
            if time.monotonic() >= deadline:
                raise TimeoutError("Worker did not purge the expired dataset")
            time.sleep(0.5)
        verify_removed(api, second, second_url, set())
        print("Expiration purged all remaining objects and workflow records")


if __name__ == "__main__":

    class LifecycleTest(unittest.TestCase):
        def test_minio_lifecycle(self):
            verify_lifecycle()

    unittest.main()
