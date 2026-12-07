class FuncCard():
    def __init__(self, filename, name, line):
        self.filename = filename
        self.name = name
        self.line = line
        self.calls = 0
        self.total_skreen = 0
        self.high_skreen = 0
        self.calls_times = []
        self.current_high = 0

    def min_time(self):
        if not self.calls_times:
            return 0.0
        return min(self.calls_times)

    def max_time(self):
        if not self.calls_times:
            return 0.0
        return max(self.calls_times)

    def avg_time(self):
        if not self.calls_times:
            return 0.0
        return sum(self.calls_times) / len(self.calls_times)



class AllFuncCard:
    def __init__(self, interval, total_samples):
        self.interval = interval
        self.total_samples = total_samples
        self.functions = {}

    def get_or_create(self, func_info):

        filename, name, line = func_info
        key = filename + ":" + name + ":" + str(line)
        if key not in self.functions:
            self.functions[key] = FuncCard(filename, name, line)
        return self.functions[key]
             
        