import os
import sys
import time

import pytest

from profiler.profiler import Profiler, run
from profiler.stats import FuncCard, AllFuncCard
from profiler.report import sort_rows, row_data, is_user_frame


# Проверяем, что конструктор FuncCard сохраняет filename/name/line
# и инициализирует счётчики нулями, а calls_times пустым списком.
def test_funccard_init():
    card = FuncCard("a.py", "foo", 10)
    assert card.filename == "a.py"
    assert card.name == "foo"
    assert card.line == 10
    assert card.calls == 0
    assert card.total_skreen == 0
    assert card.high_skreen == 0
    assert card.calls_times == []
    assert card.current_high == 0


# Проверяем, что min/max/avg возвращают 0.0, если вызовов ещё не было (пустой calls_times).
def test_funccard_min_max_avg_empty():
    card = FuncCard("a.py", "foo", 10)
    assert card.min_time() == 0.0
    assert card.max_time() == 0.0
    assert card.avg_time() == 0.0


# Проверяем, что min/max/avg правильно считаются по списку длительностей вызовов.
def test_funccard_min_max_avg():
    card = FuncCard("a.py", "foo", 10)
    card.calls_times = [0.1, 0.3, 0.2]
    assert card.min_time() == 0.1
    assert card.max_time() == 0.3
    assert abs(card.avg_time() - 0.2) < 1e-9


# Проверяем, что конструктор AllFuncCard сохраняет interval и total_samples,
# а словарь functions создаётся пустым.
def test_all_funccard_init():
    stats = AllFuncCard(0.001, 0)
    assert stats.interval == 0.001
    assert stats.total_samples == 0
    assert stats.functions == {}


# Проверяем, что get_or_create создаёт новую карточку, если функции ещё нет,
# и кладёт её в словарь под правильным ключом.
def test_all_funccard_get_or_create_new():
    stats = AllFuncCard(0.001, 0)
    card = stats.get_or_create(("a.py", "foo", 10))
    assert card.filename == "a.py"
    assert card.name == "foo"
    assert card.line == 10
    assert len(stats.functions) == 1


# Проверяем, что повторный get_or_create с тем же ключом возвращает ту же карточку,
# а не создаёт новую (id совпадает, размер словаря не растёт).
def test_all_funccard_get_or_create_existing():
    stats = AllFuncCard(0.001, 0)
    card1 = stats.get_or_create(("a.py", "foo", 10))
    card2 = stats.get_or_create(("a.py", "foo", 10))
    assert card1 is card2
    assert len(stats.functions) == 1


# Проверяем, что разные ключи (разный файл, разная строка) создают разные карточки.
def test_all_funccard_different_keys():
    stats = AllFuncCard(0.001, 0)
    stats.get_or_create(("a.py", "foo", 10))
    stats.get_or_create(("a.py", "foo", 20))
    stats.get_or_create(("b.py", "foo", 10))
    assert len(stats.functions) == 3


# Проверяем, что конструктор Profiler сохраняет frequency и считает interval,
# а stats/sampler/prev_stack/prev_high инициализируются значениями по умолчанию.
def test_profiler_init():
    prof = Profiler(frequency=1000)
    assert prof.frequency == 1000
    assert abs(prof.interval - 0.001) < 1e-9
    assert prof.stats is None
    assert prof.sampler is None
    assert prof.prev_stack == []
    assert prof.prev_high is None


# Проверяем, что при frequency=2000 interval = 0.0005 (1/2000).
def test_profiler_interval():
    prof = Profiler(frequency=2000)
    assert abs(prof.interval - 0.0005) < 1e-9


# Проверяем, что start() создаёт stats и sampler, а stop() обнуляет sampler
# и что за время работы успевает собраться хотя бы один сэмпл.
def test_profiler_start_stop():
    prof = Profiler(frequency=1000)
    prof.start()
    assert prof.stats is not None
    assert prof.sampler is not None
    time.sleep(0.05)
    prof.stop()
    assert prof.sampler is None
    assert prof.stats.total_samples > 0

# Проверяем, что при двух сэмплах с одной и той же вершиной foo
# total_skreen и high_skreen у foo равны 2 (вершина не менялась, вызов не закрывался).
def test_sampler_func_two_samples_same_top():
    prof = Profiler(frequency=1000)
    prof.start()
    prof.sampler.stop()
    prof.sampler.join(timeout=1.0)

    stack = [("a.py", "main", 1), ("a.py", "foo", 5)]
    prof.sampler_func(stack)
    prof.sampler_func(stack)

    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert foo.total_skreen == 2
    assert foo.high_skreen == 2
    prof.stop()


# Проверяем, что рекурсия (foo трижды в стеке) не завышает total_skreen:
# за один сэмпл foo должна получить +1, а не +3.
def test_sampler_func_recursion_not_double_counted():
    prof = Profiler(frequency=1000)
    prof.start()
    prof.sampler.stop()
    prof.sampler.join(timeout=1.0)

    stack = [
        ("a.py", "main", 1),
        ("a.py", "foo", 5),
        ("a.py", "foo", 5),
        ("a.py", "foo", 5),
    ]
    prof.sampler_func(stack)
    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert foo.total_skreen == 1
    prof.stop()


# Проверяем, что calls считается по появлению функции в стеке:
# foo появился на втором сэмпле — calls(foo) = 1, main был с первого — calls(main) = 1.
def test_sampler_func_calls_counting():
    prof = Profiler(frequency=1000)
    prof.start()
    prof.sampler.stop()
    prof.sampler.join(timeout=1.0)

    prof.sampler_func([("a.py", "main", 1)])
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])

    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    main = prof.stats.get_or_create(("a.py", "main", 1))
    assert foo.calls == 1
    assert main.calls == 1
    prof.stop()


# Проверяем, что при смене вершины предыдущий вызов закрывается:
# foo была вершиной 2 сэмпла, потом вершина стала main — в calls_times(foo)
# появляется запись 2 * interval, а current_high обнуляется.
def test_sampler_func_closes_previous_run():
    prof = Profiler(frequency=1000)
    prof.start()
    prof.sampler.stop()
    prof.sampler.join(timeout=1.0)

    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.sampler_func([("a.py", "main", 1)])

    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert len(foo.calls_times) == 1
    assert abs(foo.calls_times[0] - 2 * prof.interval) < 1e-9
    assert foo.current_high == 0
    prof.stop()


# Проверяем, что times_of правильно переводит счётчики в время:
# cumulative = total_skreen * interval, self = high_skreen * interval,
# min/max/avg берутся из calls_times.
def test_times_of():
    prof = Profiler(frequency=1000)
    prof.start()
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


# Проверяем, что finalize_runs закрывает незавершённый вызов:
# после одного сэмпла с вершиной foo (current_high = 1) вызов finalize_runs
# добавляет в calls_times запись 1 * interval и обнуляет current_high.
def test_finalize_runs_closes_open_call():
    prof = Profiler(frequency=1000)
    prof.start()
    prof.sampler.stop()
    prof.sampler.join(timeout=1.0)

    prof.sampler_func([("a.py", "main", 1), ("a.py", "foo", 5)])
    prof.finalize_runs()

    foo = prof.stats.get_or_create(("a.py", "foo", 5))
    assert len(foo.calls_times) == 1
    assert foo.current_high == 0
    prof.stop()



# Проверяем, что при реальной работе под профайлером (цикл на 500k итераций)
# собирается больше нуля сэмплов и появляется хотя бы одна карточка функции.
def test_profiler_real_work():
    prof = Profiler(frequency=2000)
    prof.start()
    total = 0
    for i in range(500_000):
        total += i
    prof.stop()

    assert prof.stats.total_samples > 0
    assert len(prof.stats.functions) > 0


# Проверяем, что get_stats() возвращает тот же объект, что лежит в prof.stats
# (а не копию и не None).
def test_profiler_get_stats():
    prof = Profiler(frequency=1000)
    prof.start()
    time.sleep(0.02)
    prof.stop()
    assert prof.get_stats() is prof.stats



# Проверяем, что run("x = 1 + 2") выполняет код и печатает отчёт:
# в выводе есть строка «Всего сэмплов» и заголовок «ncalls».
def test_run_function(capsys):
    run("x = 1 + 2", frequency=1000)
    out = capsys.readouterr().out
    assert "Всего сэмплов" in out
    assert "ncalls" in out



# Проверяем, что sort_rows с ключом "name" сортирует по имени по возрастанию.
def test_sort_rows_name():
    rows = [
        {"name": "b", "self": 1},
        {"name": "a", "self": 2},
    ]
    result = sort_rows(rows, "name")
    assert result[0]["name"] == "a"
    assert result[1]["name"] == "b"


# Проверяем, что sort_rows с ключом "self" сортирует по убыванию значения self.
def test_sort_rows_self_desc():
    rows = [
        {"name": "a", "self": 1},
        {"name": "b", "self": 3},
        {"name": "c", "self": 2},
    ]
    result = sort_rows(rows, "self")
    assert [r["self"] for r in result] == [3, 2, 1]


# Проверяем, что row_data правильно собирает словарь строки отчёта:
# name в формате filename:line(name), calls/hits/self/cumulative/min/max/pct
# соответствуют данным карточки и times_of.
def test_row_data():
    prof = Profiler(frequency=1000)
    prof.start()
    card = prof.stats.get_or_create(("a.py", "foo", 5))
    card.calls = 3
    card.total_skreen = 10
    card.high_skreen = 4
    card.calls_times = [0.001, 0.002, 0.003]
    prof.stats.total_samples = 100

    row = row_data(prof, card)
    assert row["name"] == "a.py:5(foo)"
    assert row["filename"] == "a.py"
    assert row["calls"] == 3
    assert row["hits"] == 4
    assert abs(row["cumulative"] - 10 * prof.interval) < 1e-9
    assert abs(row["self"] - 4 * prof.interval) < 1e-9
    assert row["min"] == 0.001
    assert row["max"] == 0.003
    assert row["pct"] >= 0.0
    prof.stop()



# Проверяем, что файл стандартной библиотеки (os.__file__) считается служебным.
def test_is_user_frame_stdlib():
    assert is_user_frame(os.__file__) is False


# Проверяем, что синтетические имена (<profiler>, пустая строка) считаются служебными.
def test_is_user_frame_synthetic():
    assert is_user_frame("<profiler>") is False
    assert is_user_frame("") is False


# Проверяем, что обычный пользовательский файл (созданный во временной папке) считается пользовательским.
def test_is_user_frame_user(tmp_path):
    f = tmp_path / "user_script.py"
    f.write_text("x = 1\n")
    assert is_user_frame(str(f)) is True


# Проверяем, что print_stats печатает шапку («Всего сэмплов», «ncalls»)
# и строку с именем функции, которая была в профиле.
def test_print_stats_output(capsys):
    prof = Profiler(frequency=1000)
    prof.start()
    card = prof.stats.get_or_create((os.path.abspath(__file__), "test_print_stats_output", 1))
    card.calls = 1
    card.total_skreen = 5
    card.high_skreen = 5
    card.calls_times = [0.005]
    prof.stats.total_samples = 10
    prof.sampler.stop()
    prof.sampler.join(timeout=1.0)

    prof.print_stats(sort="self", limit=10)
    out = capsys.readouterr().out
    assert "Всего сэмплов" in out
    assert "ncalls" in out
    assert "test_print_stats_output" in out
    prof.stop()
