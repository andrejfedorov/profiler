from profiler import run

if __name__ == "__main__":
    run("""
import time

def slow():
    total = 0
    for i in range(2_000_000):
        total += i
    time.sleep(0.07)

slow()
""", frequency=1000)
