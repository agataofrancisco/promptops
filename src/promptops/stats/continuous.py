"""Metricas continuas (latencia, custo): bootstrap percentilico da diferenca de medias.

Reamostra as observacoes de cada braco com reposicao. Seed fixa para ser reprodutivel.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from promptops.stats.proportions import Interval

DEFAULT_RESAMPLES = 2000
DEFAULT_SEED = 1234


def bootstrap_mean_difference(
    control: Sequence[float],
    treatment: Sequence[float],
    *,
    confidence: float = 0.95,
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> Interval:
    """Intervalo percentilico de mean(treatment) - mean(control)."""
    if len(control) == 0 or len(treatment) == 0:
        raise ValueError("cada braco precisa de pelo menos uma observacao")
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence tem de estar entre 0 e 1")
    c = np.asarray(control, dtype=float)
    t = np.asarray(treatment, dtype=float)
    rng = np.random.default_rng(seed)
    c_means = c[rng.integers(0, c.size, size=(resamples, c.size))].mean(axis=1)
    t_means = t[rng.integers(0, t.size, size=(resamples, t.size))].mean(axis=1)
    diffs = t_means - c_means
    alpha = (1.0 - confidence) / 2.0
    low, high = np.quantile(diffs, [alpha, 1.0 - alpha])
    estimate = float(t.mean() - c.mean())
    return Interval(
        estimate=round(estimate, 6), low=round(float(low), 6), high=round(float(high), 6)
    )
