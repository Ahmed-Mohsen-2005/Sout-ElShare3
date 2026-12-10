"""Seeded random streams (blueprint 10.3, rule 5: every random process is seeded and reproducible).

`stream(seed, "utility", "A-001")` always returns the same generator for the same keys, on any machine
(string seeds are hashed with SHA-512 by `random.Random`, not with Python's salted `hash`).

Common random numbers: a stream key never contains the scenario, so the same agent draws the same
behavioural noise in every scenario of a run. Differences between scenarios then come from the changed
variables, not from sampling noise.
"""
import random


def stream(seed, *keys) -> random.Random:
    return random.Random("|".join(str(k) for k in (seed, *keys)))
