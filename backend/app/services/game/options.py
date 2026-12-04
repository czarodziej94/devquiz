"""Option shuffling. ``order[displayed_index] = canonical_index`` (a permutation of 0..3)."""

import random
from collections.abc import Sequence


def shuffled_order(rng: random.Random, size: int = 4) -> list[int]:
    order = list(range(size))
    rng.shuffle(order)
    return order


def arrange[T](items: Sequence[T], order: Sequence[int]) -> list[T]:
    """Canonical items in displayed order."""
    return [items[canonical] for canonical in order]


def to_canonical(order: Sequence[int], displayed_index: int) -> int:
    return order[displayed_index]


def to_displayed(order: Sequence[int], canonical_index: int) -> int:
    return list(order).index(canonical_index)
