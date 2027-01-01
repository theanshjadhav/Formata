"""Profile deterministic work on a 20-column CSV at each supported size."""

import resource
from time import perf_counter

from app.workspace.engine import encode, execute, parse, profile
from app.workspace.planner import rules


def measure(size):
    names = ["customer_id", "city", "signup_date"] + [f"value_{j}" for j in range(17)]
    raw = encode(
        names,
        (
            [f"{i:07}", " Delhi ", "2025/02/14"] + [str(i % 101)] * 17
            for i in range(size)
        ),
    )
    start = perf_counter()
    headers, rows = parse(raw)
    info = profile(headers, rows)
    analyzed = perf_counter()
    _, _, report = execute(headers, rows, info, rules(info))
    end = perf_counter()
    assert report["rows"] == size and report["changes"] == 2 * size
    print(
        size,
        round(analyzed - start, 3),
        round(end - analyzed, 3),
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        flush=True,
    )


if __name__ == "__main__":
    print("rows analysis_s preview_s process_peak_kib_linux")
    for count in [1000, 10000, 50000, 100000]:
        measure(count)
