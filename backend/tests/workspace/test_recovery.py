"""Drive real task and API transactions. Only broker delivery is manual."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from multiprocessing import get_context
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.workspace import api, tasks
from app.workspace.store import Record, checksum, db

BASE = "/api/v1/"
CSV = b"id,name\n001, Alice \n002,Bob\n"


def pause_after_output(job_id, channel):
    # Spawned worker inherits the private database and storage from conftest.
    write = tasks.put

    def pause(dataset, content):
        key = write(dataset, content)
        tasks.put = write
        channel.send("written")
        if not channel.poll(30):
            raise TimeoutError("Test did not release worker")
        channel.recv()
        return key

    tasks.put = pause
    tasks.process.run(job_id)


@contextmanager
def running_preview(job_id):
    ctx = get_context("spawn")
    parent, channel = ctx.Pipe()
    worker = ctx.Process(target=pause_after_output, args=(job_id, channel))
    with parent, channel:
        worker.start()
        try:
            assert parent.poll(30), "Worker did not reach the artifact write"
            assert parent.recv() == "written"
            yield worker
        finally:
            if worker.is_alive():
                parent.send("finish")
            worker.join(10)
            if worker.is_alive():
                worker.kill()
                worker.join()
                raise AssertionError("Worker failed to stop")


def enqueue(client, path, **kwargs):
    response = client.post(BASE + path, **kwargs)
    assert response.status_code == 202
    return response.json()["job_id"]


def approve_twice(client, key, output, monkeypatch):
    # Both SQLite requests must observe the unpublished revision before either commits.
    barrier = Barrier(2, timeout=10)
    read = api.read

    def synchronize(blob):
        if blob == output:
            barrier.wait()
        return read(blob)

    def approve():
        return client.post(BASE + f"previews/{key}/approve", json={"confirmed": []})

    with monkeypatch.context() as patch, ThreadPoolExecutor(2) as pool:
        patch.setattr(api, "read", synchronize)
        requests = [pool.submit(approve) for _ in range(2)]
        responses = [request.result() for request in requests]
    assert [r.status_code for r in responses] == [200, 200]
    assert all(r.json() == {"id": key} for r in responses)


@pytest.fixture
def prepared_plan():
    with TestClient(api.app, headers={"x-formata": "workspace"}) as client:
        dataset = client.post(
            BASE + "datasets", files={"file": ("test.csv", CSV)}
        ).json()["id"]
        path = "datasets/" + dataset

        def job(key):
            return client.get(BASE + "jobs/" + key).json()

        assert job(enqueue(client, path + "/analyze"))["status"] == "completed"
        plan = job(enqueue(client, path + "/plans", json={}))["result"]
        preview = f"plans/{plan}/preview?revision=1"
        yield client, dataset, plan, preview


def test_plan_edit_during_approval_is_still_a_conflict(prepared_plan, monkeypatch):
    client, dataset, plan, preview = prepared_plan
    job_id = enqueue(client, preview)
    key = client.get(BASE + "jobs/" + job_id).json()["result"]
    url = BASE + "plans/" + plan
    current = client.get(url).json()
    read = api.read

    def edit_before_commit(blob):
        response = client.patch(url, json={"revision": 1, "plan": current["plan"]})
        assert response.status_code == 200
        return read(blob)

    monkeypatch.setattr(api, "read", edit_before_commit)
    response = client.post(BASE + f"previews/{key}/approve", json={"confirmed": []})
    assert response.status_code == 409
    assert client.get(BASE + f"datasets/{dataset}/history").json() == []
    assert client.get(BASE + f"executions/{key}/download").status_code == 409


def test_preview_recovery(prepared_plan, monkeypatch):
    client, dataset, _, preview = prepared_plan
    history = BASE + f"datasets/{dataset}/history"

    def job(key):
        return client.get(BASE + "jobs/" + key).json()

    deliveries = []
    monkeypatch.setattr(api, "broker", True)
    monkeypatch.setattr(tasks.process, "delay", deliveries.append)

    interrupted = enqueue(client, preview)
    with running_preview(deliveries.pop()) as worker:
        assert job(interrupted)["status"] == "running"
        worker.kill()
        worker.join(10)
    assert worker.exitcode != 0
    assert client.get(history).json() == []
    with Session(db) as session:
        assert (
            not session.query(Record).filter_by(dataset=dataset, kind="preview").count()
        )
        # Exercise the real lease check without waiting six minutes.
        row = session.get(Record, interrupted)
        row.data = {**row.data, "started": row.data["started"] - 361}
        session.commit()

    cancelled = enqueue(client, preview)
    with running_preview(deliveries.pop()) as worker:
        assert client.delete(BASE + "jobs/" + cancelled).json()["status"] == "cancelled"
    assert worker.exitcode == 0
    assert job(cancelled)["status"] == "cancelled"

    tasks.recover.run()
    assert deliveries == [interrupted]
    tasks.process.run(deliveries.pop())
    tasks.process.run(interrupted)  # Duplicate delivery after recovery.
    assert job(cancelled)["status"] == "cancelled"
    assert job(interrupted)["status"] == "completed"
    key = job(interrupted)["result"]
    download = BASE + "executions/" + key + "/download"
    assert client.get(download).status_code == 409
    with Session(db) as session:
        candidate = (
            session.query(Record).filter_by(dataset=dataset, kind="preview").one()
        )
        assert candidate.id == key
        output = candidate.data["output"]

    approve_twice(client, key, output, monkeypatch)
    versions = client.get(history).json()
    assert [v["id"] for v in versions] == [key]
    result = client.get(download)
    assert result.status_code == 200
    assert checksum(result.content) == versions[0]["sha"]
    assert result.content.splitlines() == [b"id,name", b"001,Alice", b"002,Bob"]
