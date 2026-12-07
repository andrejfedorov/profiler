import time

def slow_function():
    total = 0
    for i in range(1000000):
        total += i
    return total

def fast_function():
    return sum(range(1000))

def main():
    for _ in range(3):
        slow_function()
        fast_function()
        time.sleep(0.05)

if __name__ == "__main__":
    main()