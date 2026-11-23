"""Taxas binarias: intervalo de Wilson e diferenca de proporcoes com intervalo de Newcombe.

Wilson (score) nao depende da aproximacao normal de Wald, que falha com n pequeno ou p perto
de 0 ou 1. Newcombe (metodo 10 de Newcombe, 1998) combina os dois intervalos de Wilson para
a diferenca p2 - p1 sem assumir normalidade.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist


@dataclass(frozen=True)
class Interval:
    estimate: float
    low: float
    high: float

    @property
    def excludes_zero(self) -> bool:
        return self.low > 0.0 or self.high < 0.0


def z_for(confidence: float) -> float:
    """Valor critico bilateral, p.ex. 1.959964 para 95%."""
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence tem de estar entre 0 e 1")
    return NormalDist().inv_cdf(1.0 - (1.0 - confidence) / 2.0)


def wilson(successes: int, n: int, confidence: float = 0.95) -> Interval:
    """Intervalo de Wilson para uma proporcao. Com n=0 devolve intervalo total [0, 1]."""
    if n < 0 or successes < 0 or successes > n:
        raise ValueError("contagens invalidas")
    if n == 0:
        return Interval(estimate=0.0, low=0.0, high=1.0)
    z = z_for(confidence)
    p = successes / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    # Nos extremos o intervalo fica exatamente em 0 ou 1 (sem erro de virgula flutuante).
    low = 0.0 if successes == 0 else max(0.0, centre - half)
    high = 1.0 if successes == n else min(1.0, centre + half)
    return Interval(estimate=p, low=low, high=high)


def newcombe_difference(
    successes_a: int, n_a: int, successes_b: int, n_b: int, confidence: float = 0.95
) -> Interval:
    """Diferenca p_b - p_a com intervalo de Newcombe (Wilson em cada braco)."""
    a = wilson(successes_a, n_a, confidence)
    b = wilson(successes_b, n_b, confidence)
    diff = b.estimate - a.estimate
    low = diff - math.sqrt((b.estimate - b.low) ** 2 + (a.high - a.estimate) ** 2)
    high = diff + math.sqrt((b.high - b.estimate) ** 2 + (a.estimate - a.low) ** 2)
    return Interval(estimate=diff, low=max(-1.0, low), high=min(1.0, high))
