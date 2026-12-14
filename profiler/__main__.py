import argparse
from pathlib import Path
import runpy
import sys

from .profiler import Profiler
from .report import sort_keys, validate_report_options


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sample the main thread of a Python script.")
    parser.add_argument("-f", "--frequency", type=int, default=1000,
                        help="sampling frequency in Hz (default: %(default)s)")
    parser.add_argument("-s", "--sort", default="cumulative",
                        choices=sort_keys, help="report sort key (default: %(default)s)")
    parser.add_argument("-n", "--limit", type=int, default=20,
                        help="maximum report rows (default: %(default)s)")
    parser.add_argument("script")
    parser.add_argument("script_args", nargs=argparse.REMAINDER,
                        help="arguments forwarded to the script")
    ns = parser.parse_args(argv)

    try:
        prof = Profiler(frequency=ns.frequency)
        validate_report_options(ns.sort, ns.limit)
    except ValueError as exc:
        parser.error(str(exc))
    script = Path(ns.script)
    if not script.is_file():
        parser.error(f"not a script file: {ns.script}")

    script_dir = str(script.resolve().parent)
    saved_argv, saved_path = sys.argv, sys.path
    sys.argv = [ns.script, *ns.script_args]
    sys.path = [script_dir, *saved_path]
    try:
        prof.start()
        try:
            runpy.run_path(ns.script, run_name="__main__")
        finally:
            prof.stop()
    finally:
        sys.argv, sys.path = saved_argv, saved_path

    prof.print_stats(sort=ns.sort, limit=ns.limit)


if __name__ == "__main__":
    main()
