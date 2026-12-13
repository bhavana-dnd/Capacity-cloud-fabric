import time

import server


def test_worker_record_normalises_live_base_node():
    now = time.time()
    worker = server._normalise_worker_record(
        "worker:local-worker-1",
        {
            "worker_id": "local-worker-1",
            "status": "IDLE",
            "healthy": "true",
            "last_heartbeat": str(now - 0.05),
            "processed_jobs": "12",
        },
        now,
    )

    assert worker["healthy"] is True
    assert worker["role"] == "BASE_NODE"
    assert worker["processed_jobs"] == 12
    assert 49 <= worker["heartbeat_age_ms"] <= 51


def test_worker_record_marks_stale_heartbeat_unhealthy():
    now = time.time()
    worker = server._normalise_worker_record(
        "worker:worker-3",
        {
            "worker_id": "worker-3",
            "status": "IDLE",
            "healthy": "true",
            "last_heartbeat": str(now - 4.0),
        },
        now,
    )

    assert worker["healthy"] is False
    assert worker["status"] == "STALE"
    assert worker["role"] == "ELASTIC_DYNAMIC"


def test_worker_record_rejects_phantom_hashes():
    assert server._normalise_worker_record("worker:", {"status": "DEAD"}) is None
    assert server._normalise_worker_record(
        "worker:worker-1", {"worker_id": "worker-1", "healthy": "false"}
    ) is None
