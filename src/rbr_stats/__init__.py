"""Frozen statistics libraries used for every number reported in the paper.

Two materially independent pure-stdlib implementations are shipped:

``statlib``
    The primary implementation used to produce the frozen results.
    Clopper-Pearson via the regularized incomplete beta function (Lentz
    continued fraction) with a bisection inverse; Fisher exact via log-space
    hypergeometric probabilities.

``statlib_independent``
    A second implementation written against the same definitions but using
    different numerical routes: Clopper-Pearson via direct binomial-tail
    inversion (no beta function) and Fisher exact via exact rational
    arithmetic (``fractions.Fraction``, no ``lgamma``).

``scripts/reproduce_all.py`` recomputes every reported statistic with the
primary library and ``tests/test_statlib_agreement.py`` cross-checks the two
implementations against each other, so a numerical error in one path cannot
pass silently.

Neither module uses a random number generator, a clock, or a network call.
Both are deterministic and depend only on the Python standard library.
"""

__all__ = ["statlib", "statlib_independent"]
