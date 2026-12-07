from profiler import Profiler
import myscript

prof = Profiler(frequency=1000)
prof.start()
try:
    myscript.main()
finally:
    prof.stop()

prof.print_stats(sort="cumulative", limit=20)