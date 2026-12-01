from __future__ import annotations

import psutil

from agent.models import MemoryReport


def collect_memory() -> MemoryReport:
    memory = psutil.virtual_memory()
    total = int(memory.total)
    available = int(memory.available)
    # Linux's legacy psutil used value can count reclaimable kernel allocations.
    used = total - available
    return {
        "total_bytes": total,
        "used_bytes": used,
        "available_bytes": available,
        "utilization_percent": round(100 * used / total, 1) if total else 0.0,
    }
