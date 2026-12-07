import argparse
import runpy
import sys

from .profiler import Profiler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-f", "--frequency", type=int, default=1000)
    parser.add_argument("-s", "--sort", default="cumulative",
                        choices=("cumulative", "self", "calls", "avg", "min", "max", "name", "sam"))
    parser.add_argument("-n", "--limit", type=int, default=20)
    parser.add_argument("script")
    parser.add_argument("script_args", nargs="*")
    ns = parser.parse_args()

    sys.argv = [ns.script] + ns.script_args

    prof = Profiler(frequency=ns.frequency)
    prof.start()
    try:
        runpy.run_path(ns.script, run_name="__main__")
    finally:
        prof.stop()

    prof.print_stats(sort=ns.sort, limit=ns.limit)

if __name__ == "__main__":
    main()