import threading
import sys
import time

class Sampler(threading.Thread):
    def __init__(self, callback, interval, tid):
        super().__init__(daemon=True)
        self.interval = interval
        self.callback = callback
        self.tid = tid
        self.stop_ivent = threading.Event()

    def run(self):
        next_tick = time.perf_counter()
        while not self.stop_ivent.is_set():
            frames = sys._current_frames()
            frame = frames.get(self.tid)
            if frame is not None:
                stack = []
                f = frame
                while f is not None:
                    code = f.f_code 
                    stack.append((code.co_filename, code.co_name, code.co_firstlineno))
                    f = f.f_back
                stack.reverse()
                self.callback(stack)
            next_tick += self.interval
            delay = next_tick - time.perf_counter()
            if delay < 0:
                delay = 0
                next_tick = time.perf_counter()
            self.stop_ivent.wait(delay)

    def stop(self):
        self.stop_ivent.set()

                



