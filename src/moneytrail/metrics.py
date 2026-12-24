"""How the project measures results: F1 on the laundering class, with honest uncertainty."""

import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve


def best_threshold(is_laundering: np.ndarray, scores: np.ndarray) -> float:
    """The score cut-off with the highest F1. Only ever choose this on validation data."""
    precision, recall, thresholds = precision_recall_curve(is_laundering, scores)
    f1 = 2 * precision * recall / np.maximum(precision + recall, 1e-12)
    return float(thresholds[f1[:-1].argmax()])


def f1_from_counts(correct, flagged, laundering):
    """F1 in percent. `correct` is how many of the flagged transactions are laundering."""
    return 100 * 2 * correct / np.maximum(flagged + laundering, 1)


def summarise(is_laundering: np.ndarray, flagged: np.ndarray) -> dict[str, float]:
    correct = int((flagged & is_laundering).sum())
    return {
        "precision": 100 * correct / max(int(flagged.sum()), 1),
        "recall": 100 * correct / max(int(is_laundering.sum()), 1),
        "f1": float(f1_from_counts(correct, flagged.sum(), is_laundering.sum())),
    }


def bootstrap_f1(
    is_laundering: np.ndarray,
    flagged: np.ndarray,
    groups: np.ndarray,
    repeats: int = 1000,
    seed: int = 0,
) -> np.ndarray:
    """Resample the test period many times, to see how much F1 depends on which cases are in it.

    Transactions of one scheme are found or missed together, so whole groups are resampled, not
    single transactions. Otherwise the result would look more certain than it is.

    `flagged` has one column per model. Returns one row per repeat and one column per model. All
    models share the same resamples, so their columns can be subtracted from each other.
    """
    # Groups without laundering and without alerts do not change F1, so they are left out.
    matters = is_laundering | flagged.any(axis=1)
    codes, names = pd.factorize(groups[matters])
    laundering, flagged = is_laundering[matters], flagged[matters]

    def per_group(values):
        return np.bincount(codes, weights=values, minlength=len(names))

    laundering_counts = per_group(laundering)
    flagged_counts = np.column_stack([per_group(column) for column in flagged.T])
    correct_counts = np.column_stack([per_group(column & laundering) for column in flagged.T])

    rng = np.random.default_rng(seed)
    results = np.empty((repeats, flagged.shape[1]))
    for i in range(repeats):
        # How often each group is drawn (the Poisson version of drawing with replacement).
        weights = rng.poisson(1, len(names))
        results[i] = f1_from_counts(
            weights @ correct_counts, weights @ flagged_counts, weights @ laundering_counts
        )
    return results


def interval(values: np.ndarray) -> list[float]:
    """The 95% interval."""
    return [float(value) for value in np.percentile(values, [2.5, 97.5])]
