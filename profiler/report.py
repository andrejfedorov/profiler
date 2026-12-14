import os
from pathlib import Path
import sysconfig


sort_keys = ("cumulative", "self", "calls", "avg", "min", "max", "name", "hits")

_PROFILER_DIR = Path(__file__).resolve().parent
_STDLIB_DIRS = {Path(sysconfig.get_path(key)).resolve() for key in ("stdlib", "platstdlib")}
_STDLIB_DIRS.add(Path(os.__file__).resolve().parent)


def is_user_frame(filename):
    if filename == "<profiler>":
        return True
    if not filename or filename.startswith("<"):
        return False
    parents = Path(filename).resolve().parents
    return _PROFILER_DIR not in parents and not any(d in parents for d in _STDLIB_DIRS)


def row_data(profiler, func):
    t = profiler.times_of(func)
    total_samples = profiler.get_stats().total_samples
    pct = func.high_skreen / total_samples * 100.0 if total_samples else 0.0
    return {
        "name": f"{func.filename}:{func.line}({func.name})",
        "filename": func.filename,
        "calls": func.calls,
        "self": t["self"],
        "cumulative": t["cumulative"],
        "avg": t["avg"],
        "min": t["min"],
        "max": t["max"],
        "hits": func.high_skreen,
        "total_hits": func.total_skreen,
        "pct": pct,
    }


def sort_rows(rows, sort):
    if sort not in sort_keys:
        raise ValueError(f"sort must be one of {sort_keys}")
    if sort == "name":
        return sorted(rows, key=lambda r: r["name"])
    return sorted(rows, key=lambda r: r[sort], reverse=True)


def validate_report_options(sort, limit):
    if sort not in sort_keys:
        raise ValueError(f"sort must be one of {sort_keys}")
    if not isinstance(limit, int) or limit < 0:
        raise ValueError("limit must be a non-negative integer")


def print_stats(profiler, sort="cumulative", limit=20):
    validate_report_options(sort, limit)
    with profiler.lock:
        stats = profiler.get_stats()
        if stats is None:
            raise RuntimeError("profiler has not been started")
        total_samples = stats.total_samples
        rows = [row_data(profiler, fs) for fs in stats.functions.values()]

    rows = [r for r in rows if is_user_frame(r["filename"])]
    rows = sort_rows(rows, sort)

    print()
    print(f"Всего сэмплов: {total_samples}")
    print(f"Интервал сэмплирования: {stats.interval * 1000:.3f} ms")
    print(f"Прошедшее время: {profiler.wall_time:.3f} s")
    print(f"CPU-время процесса: {profiler.cpu_time:.3f} s")
    print()
    header = (
        f"{'ncalls':>8}  {'tottime':>10}  {'cumtime':>10}  "
        f"{'avg':>10}  {'min':>10}  {'max':>10}  {'sam':>6}  {'%':>6}  name"
    )
    print(header)
    for r in rows[:limit]:
        print(
            f"{r['calls']:>8}  {r['self']:>10.6f}  {r['cumulative']:>10.6f}  "
            f"{r['avg']:>10.6f}  {r['min']:>10.6f}  {r['max']:>10.6f}  "
            f"{r['hits']:>6}  {r['pct']:>5.1f}%  {r['name']}"
        )
