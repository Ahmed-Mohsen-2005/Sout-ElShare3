import asyncio

import pytest

from services.population.personas import build_population
from services.simulation.simulate import run_variant
from services.simulation.tests.conftest import make_brief


@pytest.fixture(scope="session")
def people():
    return build_population(n=120, governorate="egypt", category="food", seed=3)


@pytest.fixture(scope="session")
def run(people):
    """One rules run with a reference price, so brand preference is defined."""
    brief = make_brief(reference_price=9)
    return brief, asyncio.run(run_variant(people, brief, 2, "rules", 7))
