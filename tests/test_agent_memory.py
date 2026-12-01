from types import SimpleNamespace

from agent.collectors import memory


def test_memory_usage_excludes_reclaimable_kernel_allocations(monkeypatch):
    snapshot = SimpleNamespace(
        total=131_920_637_952,
        available=128_040_599_552,
        used=96_945_881_088,
        percent=2.9,
    )
    monkeypatch.setattr(memory.psutil, "virtual_memory", lambda: snapshot)

    report = memory.collect_memory()

    assert report == {
        "total_bytes": 131_920_637_952,
        "used_bytes": 3_880_038_400,
        "available_bytes": 128_040_599_552,
        "utilization_percent": 2.9,
    }
    assert report["used_bytes"] + report["available_bytes"] == report["total_bytes"]
