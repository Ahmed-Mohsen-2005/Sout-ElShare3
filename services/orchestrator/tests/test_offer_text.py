"""Issue #83 (F03, F18): the rules reading of a brief keeps the stated order, finds the current price, tells prices
from discounts, durations, counts and years, and returns a short product name (flagged when it had to guess)."""
import pytest

from services.orchestrator.offer_text import extract

DEMO = ("Grocery delivery app in Mansoura. Our delivery fee today is 10 EGP per order; should we cut it to 5 EGP, "
        "or keep 10 EGP with a 30% off first-order promo, or add phone ordering?")


@pytest.mark.parametrize("text,prices,baseline,reason", [
    (DEMO, [10, 5], 10, "marked as current"),
    ("Grocery delivery app in Mansoura, fee 10 EGP today, compare 5 EGP", [10, 5], 10, "marked as current"),
    ("fee 10 EGP, compare with 5", [10, 5], 10, "first mentioned"),
    ("Sell at 5 EGP instead of 10 EGP", [5, 10], 10, "marked as current"),  # "X instead of Y": Y is current
    ("تطبيق لتوصيل الأدوية في أسيوط بسعر 20 جنيه للطلب أو 10 جنيه", [20, 10], 20, "first mentioned"),
    ("عايزين نبيع ب ٥ جنيه بدل ١٠ جنيه", [5, 10], 10, "marked as current"),  # Arabic-Indic digits, بدل
    ("السعر الحالي 50 جنيه وعايزين نجرب 40 جنيه", [50, 40], 50, "marked as current"),
    ("el fee 10 geneh delwa2ty, 3ayzeen ngarab 5", [10, 5], 10, "marked as current"),  # Franco: 2/3 are letters
    ("charge 10 or 15 for my thing, 15 is the current one", [10, 15], 15, "marked as current"),
    ("Gym membership 1,500 EGP per month", [1500], 1500, "first mentioned"),  # thousands separator
    ("Delivery 10 EGP, still 10 EGP after the change", [10], 10, "first mentioned"),  # same price twice
    ("Today we charge 12 EGP; currently thinking of 9 EGP", [12, 9], 12, "marked as current"),  # first marker wins
    ("فكرة مشروع جديد", [], None, "none"),
])
def test_prices_and_baseline(text, prices, baseline, reason):
    m = extract(text, cat_words={})
    assert m.prices == prices and m.baseline_price == baseline and m.baseline_reason == reason


@pytest.mark.parametrize("text,non_prices", [
    ("Course 300 EGP, 2 hours a day, 100 customers since 2023", {2, 100, 2023}),
    ("خصم 30% على أول طلب والسعر الحالي 50 جنيه", {30}),
    ("Keep 20 EGP with 15 percent off", {15}),
    ("وجبة ب 80 جنيه وخصم 25 في المية", {25}),
])
def test_numbers_that_are_not_prices(text, non_prices):
    m = extract(text, cat_words={})
    assert m.non_prices == non_prices and not (set(m.prices) & non_prices)


def test_discounts_and_channels_are_their_own_alternatives():
    m = extract(DEMO, cat_words={})
    assert m.discounts_pct == [30] and m.discount_messages == ["keep 10 EGP with a 30% off first-order promo"]
    assert m.base_channel == "online" and m.channels == ["delivery"] and m.channel_labels == ["phone ordering"]
    store = extract("Pharmacy in Assiut: sell in the branch or add WhatsApp ordering at 20 EGP", cat_words={})
    assert store.base_channel == "store" and store.channel_labels == ["WhatsApp ordering"]
    assert extract("Delivery app, 10 EGP", cat_words={}).channels == []  # same as the base channel


@pytest.mark.parametrize("text,product", [
    ("Grocery delivery app in Mansoura, fee 10 EGP today, compare 5 EGP", "Grocery delivery app"),
    ('We sell "Fresh Box" weekly at 200 EGP', "Fresh Box"),
    ("تطبيق لتوصيل الأدوية في أسيوط بسعر 20 جنيه", "تطبيق لتوصيل الأدوية"),
    ("3ayez a3mel app tawseel fel Mansoura", "app tawseel"),
    ("We want to launch a pharmacy delivery service in Tanta", "pharmacy delivery service"),
])
def test_short_product_name(text, product):
    m = extract(text, cat_words={})
    assert m.product == product and not m.product_needs_review


def test_product_from_category_words_and_unsure_label():
    from services.api.app.main import CAT_WORDS
    assert extract("Gym membership 1,500 EGP per month", cat_words=CAT_WORDS).product == "Gym membership"
    m = extract("I am thinking about whether people would pay more for the thing we make at home", cat_words=CAT_WORDS)
    assert m.product_needs_review and m.product.endswith("...") and len(m.product) <= 51
