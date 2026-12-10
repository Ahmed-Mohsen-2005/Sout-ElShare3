"""Declarative dataset specs: what a raw microdata file must contain and how it is cleaned.

One spec per registered restricted source. The spec is the contract; `pipeline.py` is generic,
so adding a new survey means adding a spec, not writing code (CLAUDE.md data rule).

Every derived variable carries its formula in text so the Trust Center can show it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Literal

Kind = Literal["int", "float", "str", "bool"]


@dataclass(frozen=True)
class Column:
    """One raw column. `missing_codes` are survey non-response codes mapped to None."""
    name: str
    kind: Kind
    label: str
    required: bool = True
    missing_codes: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    categories: tuple = ()
    source_variable: str = ""      # the name in the publisher's codebook

    def parse(self, raw: str):
        s = (raw or "").strip()
        if s == "" or s in {str(c) for c in self.missing_codes}:
            return None
        if self.kind == "int":
            return int(float(s))
        if self.kind == "float":
            return float(s)
        if self.kind == "bool":
            return s.lower() in ("1", "true", "yes", "y")
        return s

    def check(self, value) -> str | None:
        """Return a reason string when the value is out of contract, else None."""
        if value is None:
            return None
        if self.kind in ("int", "float"):
            if self.minimum is not None and value < self.minimum:
                return f"{self.name}={value} below minimum {self.minimum}"
            if self.maximum is not None and value > self.maximum:
                return f"{self.name}={value} above maximum {self.maximum}"
        if self.categories and value not in self.categories:
            return f"{self.name}={value!r} not in {self.categories}"
        return None


@dataclass(frozen=True)
class Derived:
    """A derived variable, with the formula written out for the methodology docs."""
    name: str
    label: str
    formula: str
    fn: Callable[[dict], object]


@dataclass(frozen=True)
class PublishedCheck:
    """Stage 9: compare a weighted statistic of the processed file with a published figure."""
    name: str
    statistic: Callable[[list, Callable[[dict], float]], float]
    published: float
    published_source: str
    tolerance: float


@dataclass(frozen=True)
class DatasetSpec:
    id: str                       # must match a source id in data/registry.yaml
    registry_id: str
    version: str                  # processing version; bump when the spec changes
    unit: str                     # "household" or "respondent"
    weight_column: str
    columns: tuple
    derived: tuple = ()
    checks: tuple = ()
    delimiter: str = ","
    id_column: str = ""           # dropped and replaced by a synthetic id (blueprint 11.3)
    notes: tuple = ()

    @property
    def column_map(self) -> dict:
        return {c.name: c for c in self.columns}


# --------------------------------------------------------------------------- weighted statistics
def weighted_mean(rows, value) -> float:
    num = den = 0.0
    for r in rows:
        v, w = value(r), r["_weight"]
        if v is not None:
            num += w * v
            den += w
    return num / den if den else float("nan")


def weighted_share(rows, predicate) -> float:
    return weighted_mean(rows, lambda r: 1.0 if predicate(r) else 0.0)


# --------------------------------------------------------------------------- specs
HIECS_2021_22 = DatasetSpec(
    id="hiecs_2021_22",
    registry_id="hiecs_2021_22_microdata",
    version="1",
    unit="household",
    weight_column="hhweight",
    id_column="hhid",
    delimiter=",",
    columns=(
        Column("hhid", "str", "Source household identifier", source_variable="hhid"),
        Column("hhweight", "float", "Household survey weight", minimum=0, source_variable="hhweight"),
        Column("governorate", "str", "Governorate code", source_variable="gov"),
        Column("urban", "int", "Urban (1) or rural (0)", categories=(0, 1), source_variable="urbrur"),
        Column("hh_size", "int", "Household members", minimum=1, maximum=30, source_variable="hhsize"),
        Column("total_exp_month", "float", "Total monthly household expenditure, EGP", minimum=0, source_variable="exp_tot"),
        Column("food_exp_month", "float", "Monthly food expenditure, EGP", minimum=0, source_variable="exp_food"),
        Column("head_age", "int", "Age of household head", minimum=15, maximum=110, missing_codes=(99, 999), source_variable="hh_age"),
        Column("head_female", "int", "Household head is a woman", categories=(0, 1), source_variable="hh_sex"),
        Column("head_education", "str", "Education of head", required=False,
               categories=("none", "basic", "secondary", "tertiary"), source_variable="hh_educ"),
        Column("head_employment", "str", "Employment status of head", required=False, source_variable="hh_empst"),
    ),
    derived=(
        Derived("pc_exp_month", "Per-capita monthly expenditure, EGP",
                "total_exp_month / hh_size",
                lambda r: None if not r["hh_size"] or r["total_exp_month"] is None else r["total_exp_month"] / r["hh_size"]),
        Derived("food_share", "Food share of household expenditure",
                "food_exp_month / total_exp_month",
                lambda r: None if not r["total_exp_month"] else r["food_exp_month"] / r["total_exp_month"]),
        Derived("stratum", "HIECS analysis stratum",
                "metropolitan|frontier by governorate, else {region}_{urban|rural}",
                lambda r: r["governorate"] if r["governorate"] in ("metropolitan", "frontier") else None),
    ),
    checks=(
        PublishedCheck("mean_hh_size", lambda rows, _: weighted_mean(rows, lambda r: r["hh_size"]),
                       4.02, "HIECS 2021/22 published mean household size", 0.15),
        PublishedCheck("mean_monthly_hh_exp", lambda rows, _: weighted_mean(rows, lambda r: r["total_exp_month"]),
                       6517.0, "HIECS 2021/22 published mean monthly household expenditure", 400.0),
        PublishedCheck("food_share_national", lambda rows, _: weighted_mean(rows, lambda r: r["food_share"]),
                       0.393, "HIECS 2021/22 published national food share", 0.03),
    ),
    notes=(
        "Source household identifiers are dropped at stage 7; personas carry synthetic ids only.",
        "Monetary fields are 2021/22 prices; CPI adjustment happens at persona build time, never here.",
    ),
)

ARAB_BAROMETER = DatasetSpec(
    id="arab_barometer_egypt",
    registry_id="arab_barometer_microdata",
    version="1",
    unit="respondent",
    weight_column="wt",
    id_column="respid",
    columns=(
        Column("respid", "str", "Source respondent identifier", source_variable="respid"),
        Column("wt", "float", "Post-stratification weight", minimum=0, source_variable="wt"),
        Column("governorate", "str", "Governorate", source_variable="q1"),
        Column("urban", "int", "Urban (1) or rural (0)", categories=(0, 1), source_variable="urbrur"),
        Column("age", "int", "Age", minimum=18, maximum=110, missing_codes=(98, 99), source_variable="q1001"),
        Column("female", "int", "Respondent is a woman", categories=(0, 1), source_variable="q1002"),
        Column("education", "str", "Education level", required=False,
               categories=("none", "basic", "secondary", "tertiary"), source_variable="q1003"),
        Column("employment", "str", "Employment status", required=False, source_variable="q1005"),
        Column("ran_out_of_food", "int", "Ran out of food before having money for more",
               categories=(0, 1), missing_codes=(98, 99), source_variable="q106"),
        Column("internet_use", "int", "Uses the internet", categories=(0, 1), missing_codes=(98, 99), source_variable="q409"),
    ),
    derived=(
        Derived("age_band", "Age band used by the audience filters",
                "20-29 / 30-44 / 45-59 / 60+",
                lambda r: None if r["age"] is None else ("20-29" if r["age"] < 30 else "30-44" if r["age"] < 45 else "45-59" if r["age"] < 60 else "60+")),
    ),
    checks=(
        PublishedCheck("ran_out_of_food_2022", lambda rows, _: weighted_share(rows, lambda r: r["ran_out_of_food"] == 1),
                       0.68, "Arab Barometer Wave VII Egypt food insecurity report", 0.04),
    ),
    notes=(
        "Benchmark hold-out items (M2-09) must be excluded from any file used for persona construction.",
    ),
)

SPECS = {s.id: s for s in (HIECS_2021_22, ARAB_BAROMETER)}
