#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ДЗ 2. Эксперимент: высота BST и деградация операций — стартовая заготовка.

Заготовка — это каркас, а не решение: заполните все TODO самостоятельно
в соответствии с КИМ-02 (Cases) и правилами использования генеративного ИИ
(docs/ai-verification.md). Класс BST из ЛР 5 рекомендуется подключить как
модуль; ниже дан минимальный узел и сигнатуры на случай автономного запуска.

Запуск: python dz02-bst-height-starter.py --variant N
"""
from __future__ import annotations

import argparse
import random
import statistics
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. Узел и итеративная вставка
#    Внимание: на упорядоченном потоке дерево вырождается в список глубиной
#    до 10^4, поэтому вставка и обходы должны быть итеративными —
#    рекурсивные варианты вызовут RecursionError.
# ---------------------------------------------------------------------------


class Node:
    """Узел BST: ключ и ссылки на левое и правое поддеревья."""

    __slots__ = ("key", "left", "right")

    def __init__(self, key: int) -> None:
        self.key = key
        self.left: Node | None = None
        self.right: Node | None = None


def insert_iter(root: Node | None, key: int) -> Node:
    """Итеративная вставка ключа в BST; возвращает корень дерева.

    Дубликаты игнорируются (ключи в эксперименте уникальны).
    """
    if root is None:
        return Node(key)  # пустое дерево: новый узел — корень
    cur = root
    while True:
        if key < cur.key:
            if cur.left is None:
                cur.left = Node(key)
                return root
            cur = cur.left
        elif key > cur.key:
            if cur.right is None:
                cur.right = Node(key)
                return root
            cur = cur.right
        else:
            return root  # дубликат


def build_bst(keys: list[int]) -> Node | None:
    """Строит BST последовательной итеративной вставкой ключей."""
    root: Node | None = None
    for key in keys:
        root = insert_iter(root, key)
    return root


# ---------------------------------------------------------------------------
# 2. Измеряемые величины: высота и средняя глубина узла
# ---------------------------------------------------------------------------


def tree_height(root: Node | None) -> int:
    """Высота дерева: число рёбер на самом длинном пути от корня до листа.

    Пустое дерево: -1; один узел: 0. Реализовать итеративно
    (обход в ширину или в глубину с явным стеком/очередью).
    """
    if root is None:
        return -1
    best = 0
    stack = [(root, 0)]
    while stack:
        node, depth = stack.pop()
        best = max(best, depth)  # самая большая глубина = высота
        if node.left is not None:
            stack.append((node.left, depth + 1))
        if node.right is not None:
            stack.append((node.right, depth + 1))
    return best


def sum_depths(root: Node | None) -> int:
    """Сумма глубин всех узлов (глубина корня — 0). Итеративно."""
    total = 0
    stack = [(root, 0)] if root is not None else []
    while stack:
        node, depth = stack.pop()
        total += depth
        if node.left is not None:
            stack.append((node.left, depth + 1))
        if node.right is not None:
            stack.append((node.right, depth + 1))
    return total


def count_nodes(root: Node | None) -> int:
    """Число узлов дерева. Итеративно."""
    count = 0
    stack = [root] if root is not None else []
    while stack:
        node = stack.pop()
        count += 1
        if node.left is not None:
            stack.append(node.left)
        if node.right is not None:
            stack.append(node.right)
    return count


def avg_depth(root: Node | None) -> float:
    """Средняя глубина узла: sum_depths / count_nodes (0.0 для пустого)."""
    n = count_nodes(root)
    return sum_depths(root) / n if n else 0.0


def inorder_keys(root: Node | None) -> list[int]:
    """Ключи in-order-обхода (итеративно, с явным стеком) — для верификации."""
    result = []
    stack = []
    node = root
    while stack or node is not None:
        while node is not None:  # 1. влево до упора
            stack.append(node)
            node = node.left
        node = stack.pop()  # 2. самый левый из ждущих
        result.append(node.key)
        node = node.right  # 3. теперь его правое поддерево
    return result

# ---------------------------------------------------------------------------
# 3. Верификация (шаги 1–3 методики docs/ai-verification.md)
# ---------------------------------------------------------------------------


def self_check() -> None:
    """Граничные деревья, аналитические значения, сверка с эталоном sorted()."""
    # Граничные случаи: пустое дерево и один узел
    assert tree_height(None) == -1
    assert avg_depth(None) == 0.0
    single = build_bst([42])
    assert tree_height(single) == 0
    assert count_nodes(single) == 1

    # Типовой случай: [2, 1, 3] — идеально сбалансированное дерево из 3 узлов
    small = build_bst([2, 1, 3])
    assert tree_height(small) == 1
    assert sum_depths(small) == 2  # 0 (корень) + 1 + 1

    # Вырожденный случай: упорядоченные ключи 1..n дают "список"
    n = 100
    degenerate = build_bst(list(range(1, n + 1)))
    assert tree_height(degenerate) == n - 1
    assert avg_depth(degenerate) == (n - 1) / 2  # (0+1+...+(n-1)) / n

    # Сверка с эталоном стандартной библиотеки: инвариант BST —
    # in-order-обход совпадает с sorted() на случайных наборах ключей
    rng = random.Random(0)
    for _ in range(200):
        keys = rng.sample(range(-1000, 1000), rng.randint(1, 60))
        root = build_bst(keys)
        assert inorder_keys(root) == sorted(keys)
        assert count_nodes(root) == len(keys)
    print("self_check: OK")


# ---------------------------------------------------------------------------
# 4. Эксперимент и каркас замеров (методика — docs/reproducibility.md)
# ---------------------------------------------------------------------------

SIZES = [100, 300, 1_000, 3_000, 10_000]  # геометрический шаг, n до 10^4
REPEATS = 5
QUERIES = 1_000  # число поисков в замере

def random_keys(n: int, rng: random.Random) -> list[int]:
    """n уникальных случайных ключей (детерминированно по seed варианта)."""
    return rng.sample(range(10 * n), n)


def ordered_keys(n: int) -> list[int]:
    """n упорядоченных ключей 1..n — худший поток вставок для BST."""
    return list(range(1, n + 1))


def bench_search(root: Node | None, queries: list[int]) -> float:
    """Медиана времени поиска всех ключей queries по REPEATS запускам."""

    def run() -> None:
        for q in queries:
            node = root
            while node is not None and node.key != q:
                node = node.left if q < node.key else node.right

    run()  # прогрев — не учитывается
    times = []
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        run()
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def run_experiment(seed: int, out_dir: Path) -> None:
    """Таблица высот и глубин, замер поиска, графики h(n) и средней глубины."""
    import math
    import matplotlib.pyplot as plt

    rng = random.Random(seed)            # ключи деревьев
    qrng = random.Random(seed + 1)       # запросы поиска (отдельный генератор)
    rows = []
    print(f"{'n':>7} {'h_случ':>8} {'d_случ':>8} {'h_упор':>8} {'d_упор':>8} "
          f"{'log2(n)':>8} {'t_случ, мс':>11} {'t_упор, мс':>11}")
    for n in SIZES:
        keys_rand = random_keys(n, rng)
        root_rand = build_bst(keys_rand)
        root_ord = build_bst(ordered_keys(n))
        # одинаковые запросы: в обоих деревьях ищем ключи с одинаковыми позициями
        positions = [qrng.randrange(n) for _ in range(QUERIES)]
        sorted_rand = sorted(keys_rand)
        q_rand = [sorted_rand[p] for p in positions]
        q_ord = [p + 1 for p in positions]
        t_rand = bench_search(root_rand, q_rand)
        t_ord = bench_search(root_ord, q_ord)
        row = (n, tree_height(root_rand), avg_depth(root_rand),
               tree_height(root_ord), avg_depth(root_ord), t_rand, t_ord)
        rows.append(row)
        print(f"{n:>7} {row[1]:>8} {row[2]:>8.1f} {row[3]:>8} {row[4]:>8.1f} "
              f"{math.log2(n):>8.1f} {t_rand * 1e3:>11.3f} {t_ord * 1e3:>11.3f}")

    ns = [r[0] for r in rows]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for ax, col_r, col_o, title in ((ax1, 1, 3, "Высота дерева h(n)"),
                                    (ax2, 2, 4, "Средняя глубина узла")):
        ax.plot(ns, [r[col_r] for r in rows], "o-", label="случайные ключи")
        ax.plot(ns, [r[col_o] for r in rows], "s-", label="упорядоченные ключи")
        ax.plot(ns, [math.log2(n) for n in ns], "--", color="gray", label="log₂(n)")
        ax.plot(ns, ns, ":", color="black", label="n")
        ax.set(xscale="log", yscale="log", xlabel="n", ylabel="узлов на пути",
               title=title)
        ax.grid(True, which="both", alpha=0.3)
        ax.legend()
    fig.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "dz02_height.png"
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
    run_experiment(seed, args.out)


if __name__ == "__main__":
    main()
