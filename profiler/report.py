import os
from typing import List


sort_keys = ("cumulative", "self", "calls", "avg", "min", "max", "name", "hits")

dir = os.path.dirname(os.path.abspath(__file__))


def is_user_frame(filename):
    if not filename or filename.startswith("<"):
        return False
    if os.path.abspath(filename).startswith(dir):
        return False
    stdlib_dirs = {os.path.dirname(os.__file__)}
    try:
        import sysconfig
        stdlib_dirs.add(sysconfig.get_paths()["stdlib"])
    except Exception:
        pass
    fname = os.path.abspath(filename)
    for d in stdlib_dirs:
        if d and fname.startswith(d):
            return False
    return True

def row_data(profiler, func):
    t = profiler.times_of(func)
    total_time = profiler.get_stats().total_samples * profiler.get_stats().interval
    pct = (t["self"] / total_time * 100.0) if total_time > 0 else 0.0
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
    if sort == "name":
        return sorted(rows, key=lambda r: r["name"])
    return sorted(rows, key=lambda r: r[sort], reverse=True)


def print_stats(profiler, sort="cumulative", limit=20):
    stats = profiler.get_stats()
    rows = [row_data(profiler, fs) for fs in stats.functions.values()]

    rows = [r for r in rows if is_user_frame(r["filename"])]
    rows = sort_rows(rows, sort)
    total_time = stats.total_samples * stats.interval

    print()
    print(f"Всего сэмплов: {stats.total_samples}")
    print(f"Интервал сэмплирования: {stats.interval*1000:.3f} ms")
    print(f"Оценочное общее время: {total_time:.3f} s")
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