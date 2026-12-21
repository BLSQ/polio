from __future__ import annotations

from dataclasses import dataclass, field
from typing import overload

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Vaccine:
    """One vaccine value: a single vaccine, or a combination given in one round.

    A Vaccine is not a string. `value` is what the DB stores and the API sends, and
    `get_vaccine()` turns a stored string back into its Vaccine: convert at those boundaries.
    Two Vaccines are equal when their values are equal.

    Two kinds of values, one per field that holds a vaccine:
    - scope vaccines: what scopes, stocks and country plans hold (`VACCINES`);
    - single vaccines: the values that aren't combinations, what a VRF holds
      (`INDIVIDUAL_VACCINES`).
    """

    value: str
    label: str = field(compare=False, repr=False)
    # The single vaccines of a combination, in the order of `value`. Empty for a single vaccine.
    components: tuple[Vaccine, ...] = field(default=(), compare=False, repr=False)
    # Whether a scope, a stock or a country plan can hold this value. False for IPV, which is
    # only a VRF vaccine type today; POLIO-2239 makes it a scope vaccine as well.
    in_scopes: bool = field(default=True, compare=False, repr=False)

    def __post_init__(self):
        if self.components:
            if len(self.components) < 2:
                raise ValueError(f"{self.value}: a combination needs at least two vaccines")
            if any(component.is_combination for component in self.components):
                raise ValueError(f"{self.value}: a combination is made of single vaccines")
            expected_value = " & ".join(component.value for component in self.components)
            if self.value != expected_value:
                raise ValueError(f"{self.value}: the value of this combination must be {expected_value!r}")

    @property
    def is_combination(self) -> bool:
        return bool(self.components)

    @property
    def singles(self) -> tuple[Vaccine, ...]:
        """The single vaccines given: the components of a combination, or (self,)."""
        return self.components or (self,)


# Single vaccines
MOPV2 = Vaccine(value="mOPV2", label=_("mOPV2"))
NOPV2 = Vaccine(value="nOPV2", label=_("nOPV2"))
BOPV = Vaccine(value="bOPV", label=_("bOPV"))
IPV = Vaccine(value="IPV", label=_("IPV"), in_scopes=False)

# Combinations
NOPV2_BOPV = Vaccine(value="nOPV2 & bOPV", label=_("nOPV2 & bOPV"), components=(NOPV2, BOPV))

# The order of the choices in the migrations: don't reorder.
ALL_VACCINES: tuple[Vaccine, ...] = (
    MOPV2,
    NOPV2,
    BOPV,
    NOPV2_BOPV,
    IPV,
)

_VACCINE_BY_VALUE: dict[str, Vaccine] = {vaccine.value: vaccine for vaccine in ALL_VACCINES}


_RAISE = object()


@overload
def get_vaccine(value: str) -> Vaccine: ...


@overload
def get_vaccine(value: str | None, default: Vaccine | None) -> Vaccine | None: ...


def get_vaccine(value, default=_RAISE):
    """The Vaccine stored as `value`. Raises ValueError for an unknown or blank value,
    unless a `default` is given, which is then returned instead."""
    vaccine = _VACCINE_BY_VALUE.get(value or "")
    if vaccine is None:
        if default is _RAISE:
            raise ValueError(f"Unknown vaccine: {value!r}")
        return default
    return vaccine


def scope_vaccines() -> list[Vaccine]:
    """The values a scope, a stock or a country plan can hold."""
    return [vaccine for vaccine in ALL_VACCINES if vaccine.in_scopes]


def single_vaccines() -> list[Vaccine]:
    """The values that aren't combinations: what a VRF vaccine type can hold."""
    return [vaccine for vaccine in ALL_VACCINES if not vaccine.is_combination]


# Field choices: scopes, stocks and country plans
VACCINES = [(vaccine.value, vaccine.label) for vaccine in scope_vaccines()]

# Field choices: VRF vaccine types
INDIVIDUAL_VACCINES = [(vaccine.value, vaccine.label) for vaccine in single_vaccines()]
