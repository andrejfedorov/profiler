import sys
import threading
import time


def _get_stack(tid):
    frame = sys._current_frames().get(tid)
    if frame is None:
        return None
    stack = []
    while frame is not None:
        code = frame.f_code
        stack.append((code.co_filename, code.co_name, code.co_firstlineno))
        frame = frame.f_back
    stack.reverse()
    return stack


class Sampler(threading.Thread):
    def __init__(self, callback, interval, tid):
        super().__init__(daemon=True)
        self.interval = interval
        self.callback = callback
        self.tid = tid
        self.stop_event = threading.Event()

    def run(self):
        next_tick = time.perf_counter()
        while not self.stop_event.is_set():
            stack = _get_stack(self.tid)
            if stack is not None:
                self.callback(stack)
            next_tick += self.interval
            delay = next_tick - time.perf_counter()
            if delay < 0:
                delay = 0
                next_tick = time.perf_counter()
            self.stop_event.wait(delay)

    def stop(self):
        self.stop_event.set()
