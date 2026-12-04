import random

import pytest

from app.services.game import options as opts


@pytest.mark.parametrize("seed", range(20))
def test_shuffled_order_is_a_permutation(seed: int) -> None:
    order = opts.shuffled_order(random.Random(seed))
    assert sorted(order) == [0, 1, 2, 3]


def test_displayed_and_canonical_indexes_round_trip() -> None:
    order = [2, 0, 3, 1]
    for canonical in range(4):
        assert opts.to_canonical(order, opts.to_displayed(order, canonical)) == canonical


def test_arrange_puts_canonical_items_in_displayed_order() -> None:
    assert opts.arrange(["a", "b", "c", "d"], [2, 0, 3, 1]) == ["c", "a", "d", "b"]
