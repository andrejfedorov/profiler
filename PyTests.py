import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

import pytest

from profiler.profiler import Profiler, run
from profiler.stats import FuncCard, AllFuncCard
from profiler.report import sort_rows, row_data, is_user_frame, sort_keys


# ---------- FuncCard ----------

def test_funccard_init():
    """FuncCard: конструктор сохраняет filename/name/line, счётчики = 0, calls_times пуст."""
    card = FuncCard("a.py", "foo", 10)
    assert card.filename == "a.py"
    assert card.name == "foo"
    assert card.line == 10
    assert card.calls == 0
    assert card.total_skreen == 0
    assert card.high_skreen == 0
    assert card.calls_times == []
    assert card.current_high == 0


def test_funccard_min_max_avg_empty():
    """FuncCard: min/max/avg = 0.0 при пустом calls_times."""
    card = FuncCard("a.py", "foo", 10)
    assert card.min_time() == 0.0
    assert card.max_time() == 0.0
    assert card.avg_time() == 0.0


def test_funccard_min_max_avg():
    """FuncCard: min/max/avg считаются по calls_times."""
    card = FuncCard("a.py", "foo", 10)
    card.calls_times = [0.1, 0.3, 0.2]
    assert card.min_time() == 0.1
    assert card.max_time() == 0.3
    assert abs(card.avg_time() - 0.2) < 1e-9


# ---------- AllFuncCard ----------

def test_all_funccard_init():
    """AllFuncCard: конструктор сохраняет interval/total_samples, functions пуст."""
    stats = AllFuncCard(0.001, 0)
    assert stats.interval == 0.001
    assert stats.total_samples == 0
    assert stats.functions == {}


def test_all_funccard_get_or_create_new():
    """AllFuncCard: get_or_create создаёт новую карточку."""
    stats = AllFuncCard(0.001, 0)
    card = stats.get_or_create(("a.py", "foo", 10))
    assert card.filename == "a.py"
    assert len(stats.functions) == 1


def test_all_funccard_get_or_create_existing():
    """AllFuncCard: повторный get_or_create возвращает ту же карточку."""
    stats = AllFuncCard(0.001, 0)
    card1 = stats.get_or_create(("a.py", "foo", 10))
    card2 = stats.get_or_create(("a.py", "foo", 10))
    assert card1 is card2
    assert len(stats.functions) == 1


def test_all_funccard_different_keys():
    """AllFuncCard: разные ключи → разные карточки."""
    stats = AllFuncCard(0.001, 0)
    stats.get_or_create(("a.py", "foo", 10))
    stats.get_or_create(("a.py", "foo", 20))
    stats.get_or_create(("b.py", "foo", 10))
    assert len(stats.functions) == 3


# ---------- Profiler: init/start/stop ----------

def test_profiler_init():
    """Profiler: конструктор сохраняет frequency, считает interval, поля по умолчанию."""
    prof = Profiler(frequency=1000)
    assert prof.frequency == 1000
    assert abs(prof.interval - 0.001) < 1e-9
    assert prof.stats is None
    assert prof.sampler is None
    assert prof.prev_stack == []
    assert prof.lock is not None


def test_profiler_interval():
    """Profiler: при frequency=2000 interval = 0.0005."""
    prof = Profiler(frequency=2000)
    assert abs(prof.interval - 0.0005) < 1e-9


def test_profiler_invalid_frequency_zero():
    """Profiler: frequency=0 → ValueError."""
    with pytest.raises(ValueError, match="frequency must be > 0"):
        Profiler(frequency=0)


def test_profiler_invalid_frequency_negative():
    """Profiler: отрицательная frequency → ValueError."""
    with pytest.raises(ValueError, match="frequency must be > 0"):
        Profiler(frequency=-5)


def test_profiler_start_stop():
    """Profiler: start() создаёт stats/sampler, stop() обнуляет sampler и считает время."""
    prof = Profiler(frequency=1000)
    prof.start()
    assert prof.stats is not None
    assert prof.sampler is not None
    time.sleep(0.05)
    prof.stop()
    assert prof.sampler is None
    assert prof.stats.total_samples > 0
    assert prof.wall_time > 0
    assert prof.cpu_time >= 0


def test_profiler_double_start_raises():
    """Profiler: повторный start() без stop() → RuntimeError."""
    prof = Profiler(frequency=1000)
    prof.start()
    try:
        with pytest.raises(RuntimeError):
            prof.start()
    finally:
        prof.stop()


# ---------- Profiler: sampler_func ----------

def _make_profiler_without_thread(frequency=1000):
    """Создаёт активный Profiler без фонового потока."""
    prof = Profiler(frequency=frequency)
    with patch("profiler.profiler.Sampler"):
        prof.start()
    return prof


def test_sampler_func_single_sample():
    """sampler_func: один сэмпл [main, foo] — total_skreen=1 у обоих, high_skreen=1 у foo."""
    prof = _make_profiler_without_thread()
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    assert prof.stats.total_samples == 1
    main = prof.stats.get_or_create(("a.py", "main", 1))
    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert main.total_skreen == 1
    assert foo.total_skreen == 1
    assert foo.high_skreen == 1
    assert main.high_skreen == 0
    prof.stop()


def test_sampler_func_two_samples_same_top():
    """sampler_func: два сэмпла с одной вершиной — high_skreen=2, current_high=2."""
    prof = _make_profiler_without_thread()
    stack = [("a.py", "main", 1), ("a.py", "foo", 5)]
    prof.sampler_func(stack)
    prof.sampler_func(stack)
    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert foo.total_skreen == 2
    assert foo.high_skreen == 2
    assert foo.current_high == 2
    prof.stop()


def test_sampler_func_recursion_not_double_counted():
    """sampler_func: рекурсия (foo трижды) не завышает total_skreen — +1 за сэмпл."""
    prof = _make_profiler_without_thread()
    prof.sampler_func([
        ("a.py", "main", 1),
        ("a.py", "foo", 5),
        ("a.py", "foo", 5),
        ("a.py", "foo", 5),
    ])
    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert foo.total_skreen == 1
    prof.stop()


def test_sampler_func_calls_counting():
    """sampler_func: calls считаются по появлению функции в стеке."""
    prof = _make_profiler_without_thread()
    prof.sampler_func([("a.py", "main", 1)])
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    main = prof.stats.get_or_create(("a.py", "main", 1))
    assert foo.calls == 1
    assert main.calls == 1
    prof.stop()


def test_sampler_func_closes_run_by_disappearance():
    """sampler_func: вызов закрывается, когда функция исчезает из стека (не по смене вершины)."""
    prof = _make_profiler_without_thread()
    # foo был вершиной 2 сэмпла, потом исчез (main остался) → вызов закрыт
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.sampler_func([("a.py", "main", 1)])
    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert len(foo.calls_times) == 1
    assert abs(foo.calls_times[0] - 2 * prof.interval) < 1e-9
    assert foo.current_high == 0
    prof.stop()


def test_sampler_func_main_not_split_by_callee():
    """sampler_func: main не дробится, когда вызывает foo (остаётся в стеке)."""
    prof = _make_profiler_without_thread()
    prof.sampler_func([("a.py", "main", 1)])
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.sampler_func([("a.py", "main", 1)])
    prof.sampler_func([("a.py", "main", 1)])
    prof.sampler_func([])  # main исчез → вызов закрыт
    main = prof.stats.get_or_create(("a.py", "main", 1))
    assert len(main.calls_times) == 1
    assert abs(main.calls_times[0] - 4 * prof.interval) < 1e-9
    prof.stop()


def test_sampler_func_empty_stack():
    """sampler_func: пустой стек не ломает, total_samples растёт."""
    prof = _make_profiler_without_thread()
    prof.sampler_func([])
    assert prof.stats.total_samples == 1
    prof.stop()


# ---------- Profiler: times_of/finalize_runs/get_stats ----------

def test_times_of():
    """times_of: cumulative = total_skreen*interval, self = high_skreen*interval, min/max/avg из calls_times."""
    prof = _make_profiler_without_thread()
    card = prof.stats.get_or_create(("a.py", "foo", 5))
    card.total_skreen = 10
    card.high_skreen = 4
    card.calls_times = [0.001, 0.002]
    t = prof.times_of(card)
    assert abs(t["cumulative"] - 10 * prof.interval) < 1e-9
    assert abs(t["self"] - 4 * prof.interval) < 1e-9
    assert t["min"] == 0.001
    assert t["max"] == 0.002
    assert abs(t["avg"] - 0.0015) < 1e-9
    prof.stop()


def test_finalize_runs_closes_open_call():
    """finalize_runs: закрывает незавершённый вызов (current_high > 0)."""
    prof = _make_profiler_without_thread()
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.finalize_runs()
    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert len(foo.calls_times) == 1
    assert foo.current_high == 0
    prof.stop()


def test_profiler_get_stats():
    """get_stats: возвращает тот же объект, что prof.stats."""
    prof = Profiler(frequency=1000)
    prof.start()
    time.sleep(0.02)
    prof.stop()
    assert prof.get_stats() is prof.stats


# ---------- Profiler: интеграция ----------

def test_profiler_real_work():
    """Интеграция: реальный цикл под профайлером → есть сэмплы и карточки."""
    prof = Profiler(frequency=2000)
    prof.start()
    total = 0
    for i in range(500_000):
        total += i
    prof.stop()
    assert prof.stats.total_samples > 0
    assert len(prof.stats.functions) > 0
    assert prof.wall_time > 0


def test_profiler_run_function(capsys):
    """run(): выполняет строку кода и печатает отчёт."""
    run("x = 1 + 2", frequency=1000)
    out = capsys.readouterr().out
    assert "Всего сэмплов" in out
    assert "ncalls" in out
    assert "CPU-время процесса" in out


def test_profiler_run_shows_functions(capsys):
    """run(): функции из переданного кода видны в отчёте (filename <profiler>)."""
    run("""
def slow():
    total = 0
    for i in range(2000000):
        total += i

slow()
""", frequency=1000)
    out = capsys.readouterr().out
    assert "<profiler>" in out
    assert "slow" in out


# ---------- report: sort_rows ----------

def test_sort_rows_name():
    """sort_rows: по name — по возрастанию."""
    rows = [{"name": "b", "self": 1}, {"name": "a", "self": 2}]
    result = sort_rows(rows, "name")
    assert result[0]["name"] == "a"


def test_sort_rows_self_desc():
    """sort_rows: по self — по убыванию."""
    rows = [{"name": "a", "self": 1}, {"name": "b", "self": 3}, {"name": "c", "self": 2}]
    result = sort_rows(rows, "self")
    assert [r["self"] for r in result] == [3, 2, 1]


def test_sort_rows_invalid_raises():
    """sort_rows: невалидный ключ → ValueError."""
    with pytest.raises(ValueError):
        sort_rows([], "nonsense")


def test_sort_keys_contains_all():
    """sort_keys: содержит все ожидаемые ключи."""
    for k in ("cumulative", "self", "calls", "avg", "min", "max", "name", "hits"):
        assert k in sort_keys


# ---------- report: row_data ----------

def test_row_data():
    """row_data: корректно собирает словарь строки отчёта."""
    prof = _make_profiler_without_thread()
    card = prof.stats.get_or_create(("a.py", "foo", 5))
    card.calls = 3
    card.total_skreen = 10
    card.high_skreen = 4
    card.calls_times = [0.001, 0.002, 0.003]
    prof.stats.total_samples = 100
    prof.cpu_time = 0.00001
    row = row_data(prof, card)
    assert row["name"] == "a.py:5(foo)"
    assert row["filename"] == "a.py"
    assert row["calls"] == 3
    assert row["hits"] == 4
    assert abs(row["cumulative"] - 10 * prof.interval) < 1e-9
    assert abs(row["self"] - 4 * prof.interval) < 1e-9
    assert row["min"] == 0.001
    assert row["max"] == 0.003
    assert row["pct"] == pytest.approx(4.0)
    prof.stop()


# ---------- report: is_user_frame ----------

def test_is_user_frame_stdlib():
    """is_user_frame: файл stdlib → служебный."""
    assert is_user_frame(os.__file__) is False


def test_is_user_frame_synthetic():
    """is_user_frame: <string>, пустая строка → служебные."""
    assert is_user_frame("<string>") is False
    assert is_user_frame("") is False


def test_is_user_frame_profiler_synthetic():
    """is_user_frame: <profiler> → пользовательский (код из run())."""
    assert is_user_frame("<profiler>") is True


def test_is_user_frame_user(tmp_path):
    """is_user_frame: обычный пользовательский файл → пользовательский."""
    f = tmp_path / "user_script.py"
    f.write_text("x = 1\n")
    assert is_user_frame(str(f)) is True


# ---------- report: print_stats ----------

def test_print_stats_output(capsys):
    """print_stats: печатает шапку и строку с именем функции."""
    prof = _make_profiler_without_thread()
    card = prof.stats.get_or_create((os.path.abspath(__file__), "test_print_stats_output", 1))
    card.calls = 1
    card.total_skreen = 5
    card.high_skreen = 5
    card.calls_times = [0.005]
    prof.stats.total_samples = 10
    prof.cpu_time = 0.01
    prof.wall_time = 0.02
    prof.print_stats(sort="self", limit=10)
    out = capsys.readouterr().out
    assert "Всего сэмплов" in out
    assert "ncalls" in out
    assert "CPU-время процесса" in out
    assert "test_print_stats_output" in out
    prof.stop()


# ---------- CLI ----------

def test_cli_help():
    """CLI: --help завершает через SystemExit."""
    from profiler.__main__ import main
    old_argv = sys.argv
    sys.argv = ["profiler", "--help"]
    try:
        with pytest.raises(SystemExit):
            main()
    finally:
        sys.argv = old_argv


def test_cli_runs_script(tmp_path, capsys):
    """CLI: полный запуск main() на временном скрипте — покрывает тело main()."""
    from profiler.__main__ import main

    script = tmp_path / "cli_target.py"
    script.write_text(
        "def work():\n"
        "    total = 0\n"
        "    for i in range(200000):\n"
        "        total += i\n"
        "    return total\n"
        "\n"
        "work()\n",
        encoding="utf-8",
    )

    old_argv = sys.argv
    sys.argv = ["profiler", "-f", "2000", str(script)]
    try:
        main()
    finally:
        sys.argv = old_argv

    out = capsys.readouterr().out
    assert "Всего сэмплов" in out
    assert "ncalls" in out
    assert "CPU-время процесса" in out


def test_cli_invalid_frequency_exits(tmp_path):
    """CLI: некорректная частота → SystemExit (parser.error), без traceback."""
    from profiler.__main__ import main

    script = tmp_path / "x.py"
    script.write_text("x = 1\n", encoding="utf-8")

    old_argv = sys.argv
    sys.argv = ["profiler", "-f", "0", str(script)]
    try:
        with pytest.raises(SystemExit):
            main()
    finally:
        sys.argv = old_argv


@pytest.mark.parametrize("frequency", [float("nan"), float("inf"), 1e-310, 1e-20])
def test_rejects_invalid_sampling_interval(frequency):
    with pytest.raises(ValueError, match="interval"):
        Profiler(frequency)


def test_stop_without_running_and_report_before_start():
    prof = Profiler()
    with pytest.raises(RuntimeError, match="not running"):
        prof.stop()
    with pytest.raises(RuntimeError, match="not been started"):
        prof.print_stats()


def test_restart_resets_stats_and_elapsed_time():
    prof = _make_profiler_without_thread()
    prof.sampler_func([("a.py", "work", 1)])
    sampler = prof.sampler
    prof.stop()
    sampler.stop.assert_called_once_with()
    sampler.join.assert_called_once_with()
    previous = prof.get_stats()
    with pytest.raises(RuntimeError, match="not running"):
        prof.stop()
    with patch("profiler.profiler.Sampler"):
        prof.start()
    try:
        assert prof.get_stats() is not previous
        assert prof.stats.total_samples == 0
        assert prof.stats.functions == {}
        assert prof.wall_time == prof.cpu_time == 0.0
    finally:
        prof.stop()


def test_report_keeps_files_in_sibling_directory():
    package = Path(sys.modules["profiler"].__file__).resolve().parent
    assert is_user_frame(str(package / "report.py")) is False
    assert is_user_frame(str(package.with_name("profiler_demo") / "main.py")) is True


def test_report_zero_limit(capsys):
    prof = _make_profiler_without_thread()
    prof.sampler_func([("a.py", "sampled_work", 1)])
    prof.stop()
    prof.print_stats(limit=0)
    out = capsys.readouterr().out
    assert "ncalls" in out
    assert "sampled_work" not in out


@pytest.mark.parametrize("options", [{"sort": "invalid"}, {"limit": -1}, {"limit": 1.5}])
def test_invalid_report_options_are_rejected_before_run(options):
    with pytest.raises(ValueError):
        run("raise AssertionError('must not execute')", **options)


def test_module_cli_forwards_flags_and_imports_sibling(tmp_path):
    (tmp_path / "local_helper.py").write_text("VALUE = 42\n", encoding="utf-8")
    script = tmp_path / "target script.py"
    script.write_text(
        "import sys\n"
        "from local_helper import VALUE\n"
        "print(VALUE, repr(sys.argv[1:]))\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, "-m", "profiler", "-s", "hits", str(script),
         "--limit", "-2", "--", "-n"],
        capture_output=True, text=True, timeout=10, check=True,
    )
    assert "42 ['--limit', '-2', '--', '-n']" in result.stdout
    assert "ncalls" in result.stdout


@pytest.mark.parametrize("options, error", [
    (["-n", "-1"], "limit must be a non-negative integer"),
    ([], "not a script file"),
])
def test_cli_reports_invalid_input(options, error, tmp_path, capsys):
    from profiler.__main__ import main

    with pytest.raises(SystemExit) as exc:
        main([*options, str(tmp_path / "missing.py")])
    assert exc.value.code == 2
    assert error in capsys.readouterr().err


def test_cli_restores_process_arguments_and_path_on_failure(tmp_path):
    from profiler.__main__ import main

    script = tmp_path / "exit_script.py"
    script.write_text("import sys\nsys.exit(7)\n", encoding="utf-8")
    saved_argv, saved_path = sys.argv, sys.path
    with pytest.raises(SystemExit) as exc:
        main([str(script), "--flag"])
    assert exc.value.code == 7
    assert sys.argv is saved_argv
    assert sys.path is saved_path
