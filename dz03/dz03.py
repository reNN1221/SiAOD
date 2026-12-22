#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ДЗ 3. Обнаружение аномалий в журналах событий ОС (кейс ГК «Астра») — стартовая заготовка.

Заготовка — это каркас, а не решение: заполните все TODO самостоятельно
в соответствии с КИМ-03 и правилами использования генеративного ИИ
(docs/ai-verification.md).

Журнал — CSV со строками «timestamp;process;event_type;details», где
timestamp — время события в секундах от начала журнала (число с плавающей
точкой), строки упорядочены по времени. Журнал и файл-ответ своего варианта:
    python ../scripts/generate_data.py --variant N --only logs

Запуск: python dz03-log-anomalies-starter.py --variant N --log <журнал.csv> --answers <ответ.csv>
"""
from __future__ import annotations

import argparse
import random
import statistics
import time
from collections import Counter
import json
from datetime import datetime
from pathlib import Path
import matplotlib.pyplot as plt



# Запись журнала: (timestamp, process, event_type, details)
Record = tuple[float, str, str, str]

WINDOW = 10.0  # ширина скользящего окна, секунд (фиксирована КИМ-03)

BURST_TYPES = ("login", "net_conn", "exec")
THRESHOLD = 10

SIGNATURES = [
    "payload.bin",
    "cmd=chmod +x",
    "cmd=/tmp/.cache.bin",
    "path=/etc/shadow",
    "method=sudo-misconfig",
    "path=/etc/cron.d/backdoor",
]


# ---------------------------------------------------------------------------
# 1. Хеш-таблица с цепочечным хешированием (переносится из ЛР 8)
# ---------------------------------------------------------------------------


class HashTable:
    """Хеш-таблица «ключ → значение» с цепочками (собственная, из ЛР 8).

    Инварианты (проверяются в self_check): каждый ключ лежит в цепочке
    своего бакета; число элементов равно сумме длин цепочек.
    """

    def __init__(self, capacity: int = 8) -> None:
        self.capacity = capacity
        self.size = 0
        self.buckets: list[list[tuple[object, object]]] = [[] for _ in range(capacity)]

    def _index(self, key: object) -> int:
        """Вычисление индекса бакета. O(k)."""
        h = 0
        for char in str(key):
            h = (h * 31 + ord(char)) % self.capacity
        return h

    def put(self, key: object, value: object) -> None:
        """Вставка или обновление. Амортизированная O(1)."""
        index = self._index(key)
        bucket = self.buckets[index]

        for i, (k, v) in enumerate(bucket):
            if k == key:
                bucket[i] = (key, value)
                return

        bucket.append((key, value))
        self.size += 1

        if self.size / self.capacity > 0.75:
            self._rehash()

    def get(self, key: object, default: object = None) -> object:
        """Получение значения. В среднем O(1)."""
        index = self._index(key)

        for k, v in self.buckets[index]:
            if k == key:
                return v

        return default

    def items(self) -> list[tuple[object, object]]:
        """Возвращает все пары ключ-значение."""
        result = []

        for bucket in self.buckets:
            result.extend(bucket)

        return result

    def _rehash(self) -> None:
        """Увеличение ёмкости и перераспределение элементов."""
        old_buckets = self.buckets

        self.capacity *= 2
        self.buckets = [[] for _ in range(self.capacity)]

        for bucket in old_buckets:
            for key, value in bucket:
                index = self._index(key)
                self.buckets[index].append((key, value))


# ---------------------------------------------------------------------------
# 2. Этапы детектора аномалий
# ---------------------------------------------------------------------------


def parse_log(path: str) -> list[Record]:
    """Чтение журнала CSV. Сложность O(n)."""
    records = []
    start_time = None

    with open(path, "r", encoding="utf-8") as file:
        for line in file:
            line = line.rstrip("\r\n")

            if not line or line.startswith("timestamp;"):
                continue

            timestamp, process, event_type, details = line.split(";", 3)

            current_time = datetime.fromisoformat(timestamp)

            if start_time is None:
                start_time = current_time

            seconds = (current_time - start_time).total_seconds()

            records.append(
                (seconds, process, event_type, details)
            )

    return records


def event_frequencies(records: list[Record]) -> HashTable:
    """Подсчёт частот событий. Ожидаемая сложность O(n)."""
    table = HashTable()

    for timestamp, process, event_type, details in records:
        key = (process, event_type)
        count = table.get(key, 0)
        table.put(key, count + 1)

    return table


def burst_windows(records: list[Record], event_type: str,
                  window: float, threshold: int) -> list[tuple[float, float, int]]:
    """Поиск всплесковых аномалий. Сложность O(n)."""
    times = [
        t for t, p, e, d in records
        if e == event_type
    ]

    result = []
    left = 0
    right = 0

    for start in times:
        end = start + window

        while left < len(times) and times[left] < start:
            left += 1

        while right < len(times) and times[right] < end:
            right += 1

        count = right - left

        if count > threshold:
            result.append((start, end, count))

    return result


def prefix_function(pattern: str) -> list[int]:
    """Построение префикс-функции. O(m)."""
    pi = [0] * len(pattern)
    k = 0

    for i in range(1, len(pattern)):
        while k > 0 and pattern[i] != pattern[k]:
            k = pi[k - 1]

        if pattern[i] == pattern[k]:
            k += 1

        pi[i] = k

    return pi

def find_all(text: str, pattern: str) -> list[int]:
    """Поиск всех вхождений КМП. O(n + m)."""
    if not pattern:
        return list(range(len(text) + 1))

    pi = prefix_function(pattern)
    positions = []
    k = 0

    for i in range(len(text)):
        while k > 0 and text[i] != pattern[k]:
            k = pi[k - 1]

        if text[i] == pattern[k]:
            k += 1

        if k == len(pattern):
            positions.append(i - len(pattern) + 1)
            k = pi[k - 1]

    return positions


def find_signatures(records: list[Record],
                    signatures: list[str]) -> list[tuple[int, str, int]]:
    """Поиск сигнатур в поле details."""
    result = []

    for i, (timestamp, process, event_type, details) in enumerate(records):
        for signature in signatures:
            for position in find_all(details, signature):
                result.append((i, signature, position))

    return result


def load_answer_positions(path: str) -> set[int]:
    """Чтение эталонных позиций аномалий."""
    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)

    positions = set()

    for burst in data["bursts"]:
        positions.update(
            range(burst["start_index"], burst["end_index"] + 1)
        )

    for signature in data["signatures"]:
        positions.update(signature["indices"])

    return positions


def detector_metrics(found_lines: set[int],
                     answer_lines: set[int]) -> tuple[float, float]:
    """Вычисление точности и полноты детектора."""
    tp = len(found_lines & answer_lines)

    precision = tp / len(found_lines) if found_lines else 0.0
    recall = tp / len(answer_lines) if answer_lines else 0.0

    return precision, recall


# ---------------------------------------------------------------------------
# 3. Наивные эталоны для сверки (шаг 3 методики верификации)
# ---------------------------------------------------------------------------


def _naive_substring_positions(text: str, pattern: str) -> list[int]:
    """Эталон для поиска сигнатур: все вхождения через str.find (с перекрытиями)."""
    positions: list[int] = []
    start = 0
    while True:
        i = text.find(pattern, start)
        if i == -1:
            return positions
        positions.append(i)
        start = i + 1


def _naive_burst_windows(records: list[Record], event_type: str,
                         window: float, threshold: int) -> list[tuple[float, float, int]]:
    """Наивный эталон окон: двойной цикл O(k²) — только для сверки на малых данных."""
    times = [t for (t, _p, e, _d) in records if e == event_type]
    result: list[tuple[float, float, int]] = []
    for t0 in times:
        cnt = sum(1 for t in times if t0 <= t < t0 + window)
        if cnt > threshold:
            result.append((t0, t0 + window, cnt))
    return result


# ---------------------------------------------------------------------------
# 4. Репрезентативные тесты и инварианты (шаги 1–3 методики верификации)
# ---------------------------------------------------------------------------


def self_check() -> None:
    """Граничные и типовые случаи + сверка с эталонами из стандартной библиотеки."""
    # --- хеш-таблица: граничные случаи и сверка с dict ---
    ht = HashTable()
    assert ht.get(("sshd", "AUTH_FAIL")) is None      # отсутствующий ключ
    ht.put(("sshd", "AUTH_FAIL"), 1)
    ht.put(("sshd", "AUTH_FAIL"), 2)                  # обновление, а не дубль
    assert ht.get(("sshd", "AUTH_FAIL")) == 2
    assert len(ht.items()) == 1
    rng = random.Random(0)
    reference: dict = {}
    ht2 = HashTable()
    for _ in range(500):                              # сверка с эталоном dict
        key = (f"proc{rng.randint(0, 9)}", f"ev{rng.randint(0, 4)}")
        value = rng.randint(0, 100)
        reference[key] = value
        ht2.put(key, value)
    assert sorted(ht2.items()) == sorted(reference.items())

    # --- частоты: пустой журнал и сверка с collections.Counter ---
    assert event_frequencies([]).items() == []
    demo: list[Record] = [
        (0.0, "init", "START", "boot sequence"),
        (1.5, "sshd", "AUTH_FAIL", "invalid password for root"),
        (2.0, "sshd", "AUTH_FAIL", "invalid password for admin"),
        (3.2, "cron", "EXEC", "job=backup"),
    ]
    ref = Counter((p, e) for (_t, p, e, _d) in demo)
    assert sorted(event_frequencies(demo).items()) == sorted(ref.items())

    # --- скользящее окно: граничные случаи и сверка с наивным эталоном ---
    assert burst_windows([], "AUTH_FAIL", WINDOW, 3) == []
    burst = [(float(i), "sshd", "AUTH_FAIL", "x") for i in range(6)]      # всплеск
    quiet = [(100.0 + 20.0 * i, "sshd", "AUTH_FAIL", "x") for i in range(4)]  # редкие
    events = burst + quiet
    assert burst_windows(events, "AUTH_FAIL", WINDOW, 4) == \
        _naive_burst_windows(events, "AUTH_FAIL", WINDOW, 4)
    assert burst_windows(quiet, "AUTH_FAIL", WINDOW, 1) == []             # не всплеск

    # --- поиск сигнатур: перекрытия, отсутствие вхождений, сверка с str.find ---
    text = "abababa segfault at 0xdead segfault"
    for pattern in ("aba", "segfault", "нет такой строки", "a"):
        assert find_all(text, pattern) == _naive_substring_positions(text, pattern)
    rec: list[Record] = [(0.0, "kernel", "MSG", text)]
    assert [(0, "segfault", 8), (0, "segfault", 27)] == find_signatures(rec, ["segfault"])

    # --- метрики детектора: типовой случай и пустые множества ---
    precision, recall = detector_metrics({1, 2, 3}, {2, 3, 4})
    assert abs(precision - 2 / 3) < 1e-9 and abs(recall - 2 / 3) < 1e-9
    assert detector_metrics(set(), {1}) == (0.0, 0.0)  # детектор ничего не нашёл
    print("self_check: OK")


# ---------------------------------------------------------------------------
# 5. Бенчмарк этапов детектора (методика — docs/reproducibility.md)
# ---------------------------------------------------------------------------

REPEATS = 5


def bench(fn, *args) -> float:
    """Медиана времени выполнения fn(*args) по REPEATS запускам, с прогревом."""
    fn(*args)  # прогрев — не учитывается
    times = []
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        fn(*args)
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def all_burst_windows(records):
    return [
        burst_windows(records, event_type, WINDOW, THRESHOLD)
        for event_type in BURST_TYPES
    ]

def run_benchmarks(records: list[Record]) -> None:
    sizes = [
        n for n in (1000, 3000, 10000, 30000, 100000)
        if n <= len(records)
    ]

    freq_times = []
    window_times = []
    signature_times = []

    for n in sizes:
        prefix = records[:n]

        t_freq = bench(event_frequencies, prefix)
        t_window = bench(all_burst_windows, prefix)
        t_sig = bench(find_signatures, prefix, SIGNATURES)

        freq_times.append(t_freq)
        window_times.append(t_window)
        signature_times.append(t_sig)

        print(f"\nn={n}:")
        print(f"  Частоты: {t_freq:.6f} с")
        print(f"  Окна: {t_window:.6f} с")
        print(f"  Сигнатуры: {t_sig:.6f} с")

    plt.figure(figsize=(10, 6))

    plt.plot(sizes, freq_times, "o-", label="Хеш-таблица")
    plt.plot(sizes, window_times, "s-", label="Скользящее окно")
    plt.plot(sizes, signature_times, "^-", label="КМП")

    plt.xscale("log")
    plt.yscale("log")

    plt.xlabel("Количество записей")
    plt.ylabel("Время, с")
    plt.title("Производительность этапов детектора")

    plt.grid(True, which="both", alpha=0.3)
    plt.legend()
    plt.tight_layout()

    output = Path(__file__).resolve().parent / "dz03_benchmark.png"

    plt.savefig(output, dpi=150)
    plt.close()

    print(f"\nГрафик сохранён: {output}")


# ---------------------------------------------------------------------------
# 6. Точка входа
# ---------------------------------------------------------------------------

def detect_anomalies(records: list[Record]) -> set[int]:
    """Обнаружение всплесковых и сигнатурных аномалий."""
    found_lines = set()

    for event_type in BURST_TYPES:
        windows = burst_windows(
            records, event_type, WINDOW, THRESHOLD
        )

        print(f"{event_type}: {len(windows)} аномальных окон")
        for start, end, count in windows:
            print(f"  [{start:.1f}; {end:.1f}): {count} событий")

        j = 0

        for i, (t, p, e, d) in enumerate(records):
            if e != event_type:
                continue

            while j < len(windows) and windows[j][1] <= t:
                j += 1

            if j < len(windows):
                start, end, count = windows[j]

                if start <= t < end:
                    found_lines.add(i)

    matches = find_signatures(records, SIGNATURES)
    for i, signature, position in matches:
        print(f"Строка {i}: {signature}, позиция {position}")

    for i, signature, position in matches:
        found_lines.add(i)

    print(f"Вхождений сигнатур: {len(matches)}")
    print(f"Аномальных строк: {len(found_lines)}")

    return found_lines



def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", type=int, required=True)
    ap.add_argument("--log")
    ap.add_argument("--answers")
    args = ap.parse_args()

    seed = 30 + args.variant
    random.seed(seed)

    self_check()

    if args.log:
        records = parse_log(args.log)
        print(f"\nВсего записей: {len(records)}")

        # Частотный анализ
        frequencies = event_frequencies(records)

        reference = Counter(
            (p, e) for t, p, e, d in records
        )

        assert dict(frequencies.items()) == reference
        print("Проверка частот: OK")

        print("\nТоп-10 пар по частоте:")
        for key, count in sorted(
            frequencies.items(),
            key=lambda item: item[1],
            reverse=True
        )[:10]:
            print(f"{key}: {count}")

        # Обнаружение аномалий
        print("\nОбнаружение аномалий:")
        found_lines = detect_anomalies(records)

        # Итоговая верификация
        if args.answers:
            answer_lines = load_answer_positions(args.answers)

            precision, recall = detector_metrics(
                found_lines, answer_lines
            )

            print(f"\nPrecision: {precision:.4f}")
            print(f"Recall: {recall:.4f}")

            print(f"TP: {len(found_lines & answer_lines)}")
            print(f"FP: {len(found_lines - answer_lines)}")
            print(f"FN: {len(answer_lines - found_lines)}")
            print("\nЛожные срабатывания:")

            for i in sorted(found_lines - answer_lines):
                print(i, records[i])

        # Бенчмарк
        run_benchmarks(records)


if __name__ == "__main__":
    main()
