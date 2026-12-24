import numpy as np
import pytest

from moneytrail.metrics import best_threshold, bootstrap_f1, summarise


def test_summarise_counts_correctly():
    actual = np.array([True, True, True, False, False])
    flagged = np.array([True, False, False, True, False])
    result = summarise(actual, flagged)
    assert result["precision"] == pytest.approx(50)
    assert result["recall"] == pytest.approx(100 / 3)
    assert result["f1"] == pytest.approx(40)


def test_best_threshold_separates_the_classes():
    actual = np.array([False, False, True, True])
    scores = np.array([0.1, 0.4, 0.6, 0.9])
    assert (scores >= best_threshold(actual, scores)).tolist() == actual.tolist()


def test_bootstrap_is_centred_on_the_real_f1():
    rng = np.random.default_rng(0)
    actual = rng.random(20_000) < 0.05
    flagged = (actual & (rng.random(20_000) < 0.6)) | (rng.random(20_000) < 0.01)
    repeats = bootstrap_f1(actual, flagged[:, None], np.arange(20_000))
    assert repeats.mean() == pytest.approx(summarise(actual, flagged)["f1"], abs=1)


def test_keeping_schemes_together_gives_a_wider_interval():
    # 50 schemes of 20 transactions, each found or missed as a whole.
    actual = np.ones(1000, dtype=bool)
    flagged = np.repeat(np.arange(50) % 2 == 0, 20)[:, None]
    together = bootstrap_f1(actual, flagged, np.repeat(np.arange(50), 20))
    separate = bootstrap_f1(actual, flagged, np.arange(1000))
    assert together.std() > 3 * separate.std()
