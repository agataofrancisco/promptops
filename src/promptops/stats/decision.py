"""Poder estatistico e decisao: so declara vencedor com amostra suficiente e IC sem zero.

Nao ha "espreitar" para declarar vencedor: o minimo de amostra e calculado a priori para o
MDE configurado. Ver docs/learn/05-estatistica-ab-e-peeking.md.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from statistics import NormalDist

from promptops.stats.proportions import Interval, newcombe_difference


@dataclass(frozen=True)
class BinaryArm:
    successes: int
    n: int


@dataclass(frozen=True)
class Decision:
    winner: str | None  # "control" | "treatment" | None
    insufficient_sample_size: bool
    difference: Interval
    min_n_per_arm: int
    reasons: list[str] = field(default_factory=list)


def required_n_per_arm(
    baseline_rate: float, mde_abs: float, *, alpha: float = 0.05, power: float = 0.8
) -> int:
    """Tamanho por braco para detetar uma diferenca absoluta `mde_abs` (duas proporcoes)."""
    if not 0.0 < baseline_rate < 1.0:
        raise ValueError("baseline_rate tem de estar entre 0 e 1 (exclusivo)")
    if mde_abs <= 0.0:
        raise ValueError("mde_abs tem de ser positivo")
    p1 = baseline_rate
    p2 = min(0.999999, p1 + mde_abs)
    p_bar = (p1 + p2) / 2.0
    z_alpha = NormalDist().inv_cdf(1.0 - alpha / 2.0)
    z_beta = NormalDist().inv_cdf(power)
    numerator = z_alpha * math.sqrt(2.0 * p_bar * (1.0 - p_bar)) + z_beta * math.sqrt(
        p1 * (1.0 - p1) + p2 * (1.0 - p2)
    )
    return math.ceil((numerator / (p2 - p1)) ** 2)


def mde_for_n(
    baseline_rate: float, n_per_arm: int, *, alpha: float = 0.05, power: float = 0.8
) -> float:
    """Menor diferenca absoluta detetavel com `n_per_arm` (aproximacao normal)."""
    if n_per_arm <= 0:
        raise ValueError("n_per_arm tem de ser positivo")
    z_alpha = NormalDist().inv_cdf(1.0 - alpha / 2.0)
    z_beta = NormalDist().inv_cdf(power)
    variance = 2.0 * baseline_rate * (1.0 - baseline_rate) / n_per_arm
    return (z_alpha + z_beta) * math.sqrt(variance)


def decide(control: BinaryArm, treatment: BinaryArm, *, min_n_per_arm: int) -> Decision:
    """Declara vencedor apenas com amostra minima nos dois bracos e IC da diferenca sem zero."""
    difference = newcombe_difference(control.successes, control.n, treatment.successes, treatment.n)
    reasons: list[str] = []
    if control.n < min_n_per_arm:
        reasons.append(f"controlo com {control.n} < {min_n_per_arm} observacoes")
    if treatment.n < min_n_per_arm:
        reasons.append(f"tratamento com {treatment.n} < {min_n_per_arm} observacoes")
    if reasons:
        return Decision(None, True, difference, min_n_per_arm, reasons)
    if not difference.excludes_zero:
        reasons.append("o IC 95% da diferenca inclui zero")
        return Decision(None, False, difference, min_n_per_arm, reasons)
    winner = "treatment" if difference.estimate > 0 else "control"
    return Decision(winner, False, difference, min_n_per_arm, reasons)
