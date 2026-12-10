import pytest

from services.population.personas import build_population


def make_brief(**kw):
    b = {"product": "تطبيق توصيل بقالة", "category": "food", "category_label": "Food & groceries", "city": "المنصورة",
         "unit": "per_purchase", "purchases_per_month": 4, "channel": "online", "reference_price": None, "notes": "",
         "price_scale": 10, "price": 10, "list_price": 10, "discount_pct": 0, "message": "", "conversion_rate": 0.3,
         "seed": 7, "scenario_id": "S0", "scenario_name": "Baseline", "is_baseline": True}
    b.update(kw)
    return b


@pytest.fixture(scope="session")
def people():
    return build_population(n=80, governorate="dakahlia", category="food", seed=7)


@pytest.fixture(scope="session")
def national():
    return build_population(n=120, governorate="egypt", category="food", seed=3)
