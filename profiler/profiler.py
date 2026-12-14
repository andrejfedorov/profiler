import math
import threading
import time

from .report import print_stats, validate_report_options
from .sampler import Sampler
from .stats import AllFuncCard


class Profiler:
    def __init__(self, frequency=1000):
        try:
            interval = 1 / frequency
        except (TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
            raise ValueError("frequency must be > 0 with a finite, positive interval") from exc
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("frequency must be > 0 with a finite, positive interval")
        if interval > threading.TIMEOUT_MAX:
            raise ValueError("sampling interval exceeds the maximum thread wait time")
        self.frequency = frequency
        self.interval = interval
        self.stats = None
        self.sampler = None
        self.prev_stack = []
        self.lock = threading.Lock()
        self.wall_start = None
        self.wall_time = 0.0
        self.cpu_start = None
        self.cpu_time = 0.0

    def start(self):
        if self.sampler is not None:
            raise RuntimeError("profiler already started")
        tid = threading.main_thread().ident
        sampler = Sampler(self.sampler_func, self.interval, tid)
        self.stats = AllFuncCard(self.interval, 0)
        self.prev_stack = []
        self.wall_time = self.cpu_time = 0.0
        self.wall_start = time.perf_counter()
        self.cpu_start = time.process_time()
        sampler.start()
        self.sampler = sampler

    def sampler_func(self, stack):
        with self.lock:
            self.stats.total_samples += 1

            prev_set = set(self.prev_stack)
            current = dict.fromkeys(stack)
            for func in current:
                card = self.stats.get_or_create(func)
                card.total_skreen += 1
                card.current_high += 1
                if func not in prev_set:
                    card.calls += 1

            if stack:
                self.stats.get_or_create(stack[-1]).high_skreen += 1

            for func in prev_set.difference(current):
                card = self.stats.get_or_create(func)
                if card.current_high > 0:
                    card.calls_times.append(card.current_high * self.interval)
                    card.current_high = 0

            self.prev_stack = list(current)

    def stop(self):
        if self.sampler is None:
            raise RuntimeError("profiler is not running")
        self.sampler.stop()
        self.wall_time = time.perf_counter() - self.wall_start
        self.cpu_time = time.process_time() - self.cpu_start
        self.sampler.join()
        self.finalize_runs()
        self.sampler = None

    def finalize_runs(self):
        with self.lock:
            for func in self.stats.functions.values():
                if func.current_high > 0:
                    func.calls_times.append(func.current_high * self.interval)
                    func.current_high = 0

    def times_of(self, func):
        cumulative = func.total_skreen * self.interval
        self_time = func.high_skreen * self.interval
        return {
            "cumulative": cumulative,
            "self": self_time,
            "min": func.min_time(),
            "max": func.max_time(),
            "avg": func.avg_time(),
        }

    def get_stats(self):
        return self.stats

    def print_stats(self, sort="cumulative", limit=20):
        print_stats(self, sort, limit)


def run(statement, frequency=1000, sort="cumulative", limit=20):
    validate_report_options(sort, limit)
    prof = Profiler(frequency)
    code = compile(statement, "<profiler>", "exec")
    prof.start()
    try:
        exec(code, {"__name__": "__main__"})
    finally:
        prof.stop()
    prof.print_stats(sort, limit)
