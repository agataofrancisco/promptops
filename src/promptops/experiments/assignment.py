"""Atribuicao estavel por hash: bucket = sha256(experiment_id:user_id) mod 10000.

O hash decide apenas utilizadores novos; a primeira atribuicao e persistida e reutilizada,
para que alterar as percentagens nao mude a variante de quem ja foi exposto.
Ver docs/learn/04-atribuicao-ab-por-hash.md.
"""

from __future__ import annotations

import hashlib

BUCKETS = 10_000


def bucket_for(experiment_id: int, user_id: str) -> int:
    """Bucket estavel em [0, 9999] para o par (experiencia, utilizador)."""
    if not isinstance(user_id, str) or not user_id:
        raise ValueError("user_id tem de ser texto nao vazio")
    digest = hashlib.sha256(f"{experiment_id}:{user_id}".encode()).hexdigest()
    return int(digest[:8], 16) % BUCKETS


def variant_index(bucket: int, basis_points: list[int]) -> int:
    """Escolhe a variante pelos limites cumulativos (basis_points somam 10000)."""
    if sum(basis_points) != BUCKETS:
        raise ValueError("as percentagens tem de somar 10000 pontos base")
    cumulative = 0
    for index, share in enumerate(basis_points):
        cumulative += share
        if bucket < cumulative:
            return index
    return len(basis_points) - 1  # inalcancavel com soma 10000; defensivo
