from .sampler import Sampler
from .stats import AllFuncCard
import threading
from .report import print_stats

class Profiler:
    def __init__(self, frequency=1000):
        self.frequency = frequency
        self.interval = 1 / frequency
        self.stats = None
        self.sampler = None
        self.prev_stack = []
        self.prev_high = None
        self.lock = threading.Lock()

    def start(self):
        self.stats = AllFuncCard(self.interval, 0)
        tid = threading.main_thread().ident
        self.sampler = Sampler(self.sampler_func, self.interval, tid)
        self.prev_stack = []
        self.prev_high = None
        self.sampler.start()

    def sampler_func(self, stack):
        with self.lock:
            self.stats.total_samples += 1

            seen_func = set()
            for func in stack:
                if func in seen_func:
                    continue
                seen_func.add(func)
                self.stats.get_or_create(func).total_skreen += 1

            if stack:
                top = stack[-1]
            else:
                top = None
            if top is not None:
                self.stats.get_or_create(top).high_skreen += 1

            if self.prev_high is not None and self.prev_high != top:
                high_func_now = self.stats.get_or_create(self.prev_high)
                if high_func_now.current_high > 0:
                    high_func_now.calls_times.append(high_func_now.current_high * self.interval)
                    high_func_now.current_high = 0

            if top is not None:
                self.stats.get_or_create(top).current_high += 1

            prev_set = set(self.prev_stack)
            for func in stack:
                if func not in prev_set:
                    self.stats.get_or_create(func).calls += 1   

            self.prev_stack = stack
            self.prev_high = top

    def stop(self):
        self.sampler.stop()
        self.sampler.join(timeout=1.0)
        self.sampler = None
        self.finalize_runs()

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
    prof = Profiler(frequency)
    prof.start()
    try:
        exec(compile(statement, "<profiler>", "exec"), {"__name__": "__main__"})
    finally:
        prof.stop()
    prof.print_stats(sort, limit)

            

        

