#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ЛР 7. Сравнительный анализ КМП, Рабина–Карпа и Бойера–Мура — стартовая заготовка.

Заготовка — это каркас, а не решение: заполните все TODO самостоятельно
в соответствии с КИМ-07 и правилами использования генеративного ИИ
(docs/ai-verification.md).

Соглашения:
- каждая функция поиска возвращает пару (occurrences, comparisons):
  список ВСЕХ индексов вхождений шаблона (включая перекрывающиеся,
  по возрастанию) и число выполненных сравнений символов;
- пустой шаблон считаем не встречающимся: возвращаем ([], 0);
- таблицу плохого символа стройте словарём {символ: индекс}, а не списком
  на 256 позиций — тексты могут содержать произвольные символы Юникода.

Запуск: python lab07-substring-search-starter.py --variant N
"""
from __future__ import annotations

import argparse
import random
import statistics
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. Алгоритмы поиска подстрок (реализуются вручную, без re и str.find
#    в основной части; str.find используется только в эталоне для сверки)
# ---------------------------------------------------------------------------


def naive_search(text: str, pattern: str) -> tuple[list[int], int]:
    """Наивный поиск со сдвигом на одну позицию. Ожидаемая сложность: O(n) в лучшем и среднием случае
    O(n·m) в худшем случае.

    Эталон для сверки остальных алгоритмов: прост настолько, что в его
    корректности легко убедиться. Считайте каждое сравнение символов.
    """
    n, m = len(text), len(pattern)
    result, comparisons = [], 0
    if m == 0:
        return result, comparisons  # пустой шаблон: вхождений нет
    for i in range(n - m + 1):  # каждое начало, где шаблон помещается
        j = 0
        while j < m:
            comparisons += 1
            if text[i + j] != pattern[j]:
                break  # не совпало — дальше не проверяем
            j += 1
        if j == m:  # дошли до конца шаблона — нашли
            result.append(i)
    return result, comparisons


def prefix_function(pattern: str) -> list[int]:
    """Префикс-функция шаблона: pi[i] — длина наибольшего собственного
    префикса подстроки pattern[:i+1], совпадающего с её суффиксом.

    Ожидаемая сложность построения: O(m)
    """
    pi = [0] * len(pattern)
    k = 0  # длина текущего совпавшего начала
    for i in range(1, len(pattern)):
        while k > 0 and pattern[i] != pattern[k]:
            k = pi[k - 1]  # откат к более короткому началу
        if pattern[i] == pattern[k]:
            k += 1  # начало стало на 1 длиннее
        pi[i] = k
    return pi


def kmp_search(text: str, pattern: str) -> tuple[list[int], int]:
    """Поиск Кнута–Морриса–Пратта. Ожидаемая сложность: O(n + m): O(m) на префикс-функцию и O(n) на проход по тексту.

    После найденного вхождения продолжайте по префикс-функции —
    перекрывающиеся вхождения не должны теряться.
    """
    n, m = len(text), len(pattern)
    result, comparisons = [], 0
    if m == 0 or m > n:
        return result, comparisons
    pi = prefix_function(pattern)
    k = 0  # сколько символов шаблона совпало
    for i, ch in enumerate(text):
        while True:
            comparisons += 1
            if ch == pattern[k]:
                k += 1  # совпало - шаблон продвинулся
                break
            if k == 0:
                break  # откатываться некуда, идём дальше по тексту
            k = pi[k - 1]  # откат по префикс-функции
        if k == m:  # весь шаблон совпал
            result.append(i - m + 1)
            k = pi[k - 1]  # продолжаем: ищем перекрывающиеся вхождения
    return result, comparisons


def rabin_karp_search(text: str, pattern: str,
                      base: int = 256, mod: int = 1_000_000_007) -> tuple[list[int], int]:
    """Поиск Рабина–Карпа с полиномиальным хешем по модулю mod.

    Хеш окна пересчитывается за O(1) при сдвиге на один символ.
    При совпадении хешей ОБЯЗАТЕЛЬНА посимвольная проверка окна:
    равенство хешей не гарантирует равенства строк (коллизии).
    Ожидаемая сложность: O(n + m) в среднем; O(n·m) в худшем (много совпадений хешей)
    """
    n, m = len(text), len(pattern)
    result, comparisons = [], 0
    if m == 0 or m > n:
        return result, comparisons
    high = pow(base, m - 1, mod)  # вес старшего символа окна
    hp = hw = 0
    for i in range(m):  # хеш шаблона и первого окна
        hp = (hp * base + ord(pattern[i])) % mod
        hw = (hw * base + ord(text[i])) % mod
    for i in range(n - m + 1):
        if hw == hp:  # хеши равны — проверяем по буквам
            j = 0
            while j < m:
                comparisons += 1
                if text[i + j] != pattern[j]:
                    break
                j += 1
            if j == m:
                result.append(i)
        if i < n - m:  # скользящий пересчёт хеша
            hw = ((hw - ord(text[i]) * high) * base + ord(text[i + m])) % mod
    return result, comparisons


def bad_char_table(pattern: str) -> dict[str, int]:
    """Таблица плохого символа: для каждого символа шаблона — индекс его
    последнего вхождения в pattern. Используется Бойером–Муром для сдвига.
    """
    table = {}
    for i, ch in enumerate(pattern):
        table[ch] = i  # перезаписываем: останется последнее вхождение
    return table


def good_suffix_table(pattern: str) -> list[int]:
    """Таблица хорошего суффикса: good[k] — безопасный сдвиг шаблона,
    если совпали последние k символов (k = 0..m).

    Для каждого k перебираем сдвиги d = 1, 2, ... и берём первый, при котором
    совпавший суффикс не противоречит шаблону, сдвинутому на d.
    Построение O(m³), при m ≤ 64 это доли миллисекунды.
    """
    m = len(pattern)
    shift = [m] * (m + 1)
    for k in range(m + 1):
        for d in range(1, m + 1):
            ok = True
            for t in range(m - k, m):            # позиции совпавшего суффикса
                if t - d >= 0 and pattern[t - d] != pattern[t]:
                    ok = False
                    break
            if ok:
                shift[k] = d
                break
    return shift


def boyer_moore_search(text: str, pattern: str) -> tuple[list[int], int]:
    """Поиск Бойера–Мура: сравнение с конца шаблона, сдвиг по эвристикам
    плохого символа и хорошего суффикса (берётся больший сдвиг, не меньше 1).

    Сложность: в среднем примерно n/m сравнений на обычном тексте,
    O(n·m) в худшем случае.
    """
    n, m = len(text), len(pattern)
    result, comparisons = [], 0
    if m == 0 or m > n:
        return result, comparisons
    last = bad_char_table(pattern)
    good = good_suffix_table(pattern)
    s = 0                                    # где сейчас стоит начало шаблона
    while s <= n - m:
        j = m - 1
        while j >= 0:                        # сравниваем справа налево
            comparisons += 1
            if pattern[j] != text[s + j]:
                break
            j -= 1
        if j < 0:                            # совпал весь шаблон
            result.append(s)
            s += good[m]
        else:                                # несовпадение на позиции j
            bad_shift = j - last.get(text[s + j], -1)
            s += max(1, bad_shift, good[m - 1 - j])   # больший из двух сдвигов
    return result, comparisons


# ---------------------------------------------------------------------------
# 2. Репрезентативные тесты и инварианты (шаги 1–3 методики верификации)
# ---------------------------------------------------------------------------


def reference_occurrences(text: str, pattern: str) -> list[int]:
    """Эталон из стандартной библиотеки: все вхождения через str.find
    с шагом 1 (перекрывающиеся вхождения учитываются)."""
    if not pattern:
        return []
    result = []
    pos = text.find(pattern)
    while pos != -1:
        result.append(pos)
        pos = text.find(pattern, pos + 1)
    return result


def self_check() -> None:
    """Граничные и типовые случаи + сверка всех алгоритмов с эталоном."""
    # эталон сам по себе должен вести себя ожидаемо
    assert reference_occurrences("aaaa", "aa") == [0, 1, 2]
    assert reference_occurrences("abc", "abcd") == []

    # префикс-функция: классические примеры (проверьте вручную на бумаге)
    assert prefix_function("abcabcd") == [0, 0, 0, 1, 2, 3, 0]
    assert prefix_function("aabaaab") == [0, 1, 0, 1, 2, 2, 3]

    algorithms = [naive_search, kmp_search, rabin_karp_search, boyer_moore_search]
    for search in algorithms:
        name = search.__name__
        occ, _ = search("aaaa", "aa")
        assert occ == [0, 1, 2], f"{name}: перекрывающиеся вхождения теряются"
        occ, _ = search("abc", "abc")
        assert occ == [0], f"{name}: шаблон, равный тексту"
        occ, _ = search("abc", "abcd")
        assert occ == [], f"{name}: шаблон длиннее текста"
        occ, _ = search("", "a")
        assert occ == [], f"{name}: пустой текст"
        occ, _ = search("abc", "")
        assert occ == [], f"{name}: пустой шаблон (инвариант заготовки)"

    # сверка с эталоном на случайных строках над малым алфавитом:
    # короткий алфавит провоцирует и перекрытия, и коллизии хешей
    rng = random.Random(0)
    for _ in range(300):
        text = "".join(rng.choice("ab") for _ in range(rng.randint(1, 60)))
        pattern = "".join(rng.choice("ab") for _ in range(rng.randint(1, 5)))
        expected = reference_occurrences(text, pattern)
        for search in algorithms:
            occ, comparisons = search(text, pattern)
            assert occ == expected, (
                f"{search.__name__}: text={text!r}, pattern={pattern!r}, "
                f"получено {occ}, ожидалось {expected}"
            )
            assert comparisons >= 0
    print("self_check: OK")


# ---------------------------------------------------------------------------
# 3. Данные по варианту и бенчмарк (методика — docs/reproducibility.md;
#    полные наборы по варианту генерирует scripts/generate_data.py)
# ---------------------------------------------------------------------------

TEXT_SIZE = 100_000
PATTERN_LENGTHS = [4, 16, 64]
REPEATS = 5

# небольшой лексикон для естественно-подобного текста (частоты символов
# и длины слов ближе к обычному тексту, чем равномерный случайный шум)
LEXICON = [
    "data", "search", "pattern", "index", "hash", "log", "event", "system",
    "error", "server", "signal", "buffer", "stream", "packet", "record",
]


def make_small_alphabet_text(rng: random.Random, length: int) -> str:
    """Текст над малым алфавитом {a, b} — худший режим для наивного поиска."""
    return "".join(rng.choice("ab") for _ in range(length))


def make_natural_text(rng: random.Random, length: int) -> str:
    """Естественно-подобный текст: случайные слова лексикона через пробел."""
    words = []
    total = 0
    while total < length:
        word = rng.choice(LEXICON)
        words.append(word)
        total += len(word) + 1
    return " ".join(words)[:length]


def plant_pattern(rng: random.Random, text: str, pattern: str, count: int) -> str:
    """Вставить count гарантированных вхождений шаблона в копию текста."""
    chars = list(text)
    for _ in range(count):
        pos = rng.randrange(0, len(chars) - len(pattern) + 1)
        chars[pos:pos + len(pattern)] = pattern
    return "".join(chars)


def bench(search, text: str, pattern: str) -> float:
    """Медиана времени выполнения search(text, pattern) по REPEATS запускам."""
    search(text, pattern)  # прогрев — не учитывается
    times = []
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        search(text, pattern)
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def run_benchmarks(seed: int, out_dir: Path) -> None:
    rng = random.Random(seed)
    res = {}  # (текст, алгоритм) -> [(|P|, сравнения, время)]
    texts = {
        "малый алфавит (ab)": make_small_alphabet_text(rng, TEXT_SIZE),
        "естественно-подобный": make_natural_text(rng, TEXT_SIZE),
    }
    algorithms = [
        ("наивный", naive_search),
        ("КМП", kmp_search),
        ("Рабин–Карп", rabin_karp_search),
        ("Бойер–Мур", boyer_moore_search),
    ]
    for text_name, text in texts.items():
        for m in PATTERN_LENGTHS:
            # шаблон берём из самого текста (вхождение гарантировано)
            # и дополнительно вставляем ещё несколько копий
            start = rng.randrange(0, len(text) - m + 1)
            pattern = text[start:start + m]
            sample = plant_pattern(rng, text, pattern, 5)
            print(f"\nТекст: {text_name}, |T| = {len(sample)}, |P| = {m}")
            for name, search in algorithms:
                occurrences, comparisons = search(sample, pattern)
                t = bench(search, sample, pattern)
                print(f"  {name:<12} вхождений = {len(occurrences):>5}  "
                      f"сравнений = {comparisons:>10}  t = {t:.6f} c")
                res.setdefault((text_name, name), []).append((m, comparisons, t))

    import matplotlib.pyplot as plt
    from matplotlib.ticker import NullLocator
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    for row, text_name in enumerate(texts):
        ax_c, ax_t = axes[row]
        for name, _ in algorithms:
            rows = res[(text_name, name)]
            ms = [r[0] for r in rows]
            ax_c.plot(ms, [r[1] for r in rows], "o-", label=name)
            ax_t.plot(ms, [r[2] * 1e3 for r in rows], "o-", label=name)
        ax_c.axhline(TEXT_SIZE, color="gray", linestyle="--", label="n = длина текста")
        ax_c.set(xscale="log", yscale="log", xlabel="длина шаблона |P|",
                 ylabel="сравнений символов", title=f"Сравнения: {text_name}")
        ax_t.set(xscale="log", xlabel="длина шаблона |P|", ylabel="время, мс",
                 title=f"Время: {text_name}")
        for ax in (ax_c, ax_t):
            ax.set_xticks(PATTERN_LENGTHS, [str(m) for m in PATTERN_LENGTHS])
            ax.xaxis.set_minor_locator(NullLocator())  # без лишних подписей на оси
            ax.grid(True, which="both", alpha=0.3)
            ax.legend(fontsize=8)
    fig.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "lab07_compare.png"
    fig.savefig(path, dpi=120)
    print(f"\nграфик: {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", type=int, required=True, help="номер варианта")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent,
                    help="папка для графика")
    args = ap.parse_args()
    seed = 30 + args.variant
    random.seed(seed)
    self_check()
    run_benchmarks(seed, args.out)


if __name__ == "__main__":
    main()
