from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Vaccine:
    """One vaccine value: a single vaccine, or a combination given in one round.

    A Vaccine is not a string. `value` is what the DB stores and the API sends, and
    `get_vaccine()` turns a stored string back into its Vaccine: convert at those boundaries.
    Two Vaccines are equal when their values are equal.

    Two kinds of values:
    - scope vaccines: every value, what scopes and country plans hold (`VACCINES`);
    - stock vaccines: the single vaccines with their own stock, what stocks and VRFs hold
      (`INDIVIDUAL_VACCINES`). Combinations and fIPV are never stocked.
    """

    value: str
    label: str = field(compare=False, repr=False)
    # The single vaccines of a combination, in the order of `value`. Empty for a single vaccine.
    components: tuple[Vaccine, ...] = field(default=(), compare=False, repr=False)
    # The single vaccine whose stock this one is administered from (fIPV -> IPV).
    # None when the vaccine has its own stock, and always None for a combination.
    stocked_as: Vaccine | None = field(default=None, compare=False, repr=False)

    def __post_init__(self):
        if self.components:
            if len(self.components) < 2:
                raise ValueError(f"{self.value}: a combination needs at least two vaccines")
            if any(component.is_combination for component in self.components):
                raise ValueError(f"{self.value}: a combination is made of single vaccines")
            expected_value = " & ".join(component.value for component in self.components)
            if self.value != expected_value:
                raise ValueError(f"{self.value}: the value of this combination must be {expected_value!r}")
            if self.stocked_as is not None:
                raise ValueError(f"{self.value}: a combination is not stocked, its components are")
        if self.stocked_as is not None and not self.stocked_as.has_own_stock:
            raise ValueError(f"{self.value}: {self.stocked_as.value} has no stock of its own")

    @property
    def is_combination(self) -> bool:
        return bool(self.components)

    @property
    def singles(self) -> tuple[Vaccine, ...]:
        """The single vaccines given: the components of a combination, or (self,)."""
        return self.components or (self,)

    @property
    def stock_vaccines(self) -> tuple[Vaccine, ...]:
        """The stock vaccines this value is administered from, without duplicates:
        fIPV -> (IPV,), fIPV & nOPV2 -> (IPV, nOPV2). Never a combination, never fIPV."""
        return tuple(dict.fromkeys(single.stocked_as or single for single in self.singles))

    @property
    def has_own_stock(self) -> bool:
        """Whether stocks and VRFs can hold this value."""
        return not self.is_combination and self.stocked_as is None


# Single vaccines
MOPV2 = Vaccine(value="mOPV2", label=_("mOPV2"))
NOPV2 = Vaccine(value="nOPV2", label=_("nOPV2"))
BOPV = Vaccine(value="bOPV", label=_("bOPV"))
IPV = Vaccine(value="IPV", label=_("IPV"))
FIPV = Vaccine(value="fIPV", label=_("fIPV"), stocked_as=IPV)

# Combinations
NOPV2_BOPV = Vaccine(value="nOPV2 & bOPV", label=_("nOPV2 & bOPV"), components=(NOPV2, BOPV))
IPV_BOPV = Vaccine(value="IPV & bOPV", label=_("IPV & bOPV"), components=(IPV, BOPV))
FIPV_BOPV = Vaccine(value="fIPV & bOPV", label=_("fIPV & bOPV"), components=(FIPV, BOPV))
IPV_NOPV2 = Vaccine(value="IPV & nOPV2", label=_("IPV & nOPV2"), components=(IPV, NOPV2))
FIPV_NOPV2 = Vaccine(value="fIPV & nOPV2", label=_("fIPV & nOPV2"), components=(FIPV, NOPV2))
IPV_NOPV2_BOPV = Vaccine(value="IPV & nOPV2 & bOPV", label=_("IPV & nOPV2 & bOPV"), components=(IPV, NOPV2, BOPV))
FIPV_NOPV2_BOPV = Vaccine(value="fIPV & nOPV2 & bOPV", label=_("fIPV & nOPV2 & bOPV"), components=(FIPV, NOPV2, BOPV))

# The order of the choices in the migrations: don't reorder.
ALL_VACCINES: tuple[Vaccine, ...] = (
    MOPV2,
    NOPV2,
    BOPV,
    NOPV2_BOPV,
    IPV,
    FIPV,
    IPV_BOPV,
    FIPV_BOPV,
    IPV_NOPV2,
    FIPV_NOPV2,
    IPV_NOPV2_BOPV,
    FIPV_NOPV2_BOPV,
)

_VACCINE_BY_VALUE: dict[str, Vaccine] = {vaccine.value: vaccine for vaccine in ALL_VACCINES}


def get_vaccine(value: str) -> Vaccine:
    """The Vaccine stored as `value`. Raises ValueError for any other string: no case folding,
    no reordering of a combination."""
    try:
        return _VACCINE_BY_VALUE[value]
    except KeyError:
        raise ValueError(f"Unknown vaccine: {value!r}") from None


def find_vaccine(value: str | None) -> Vaccine | None:
    """`get_vaccine` for inputs that may be unknown, like API parameters: None instead of raising."""
    return _VACCINE_BY_VALUE.get(value or "")


def single_vaccines() -> list[Vaccine]:
    """The values that aren't combinations, fIPV included."""
    return [vaccine for vaccine in ALL_VACCINES if not vaccine.is_combination]


def all_stock_vaccines() -> list[Vaccine]:
    """The values a stock or a VRF can hold: every single vaccine except fIPV."""
    return [vaccine for vaccine in ALL_VACCINES if vaccine.has_own_stock]


def scope_vaccines_for(stock_vaccine: Vaccine) -> list[Vaccine]:
    """Every scope vaccine administered from `stock_vaccine`: IPV -> IPV, fIPV, IPV & bOPV, …
    Empty for fIPV and for a combination, which aren't stock vaccines."""
    return [value for value in ALL_VACCINES if stock_vaccine in value.stock_vaccines]


def scope_vaccines_for_all(stock_vaccines: Iterable[Vaccine]) -> list[Vaccine]:
    """Every scope vaccine administered from each of `stock_vaccines`:
    (IPV, nOPV2) -> IPV & nOPV2, fIPV & nOPV2, … Empty when none is given, or when one of them
    isn't a stock vaccine (fIPV, a combination)."""
    stock_vaccines = set(stock_vaccines)
    if not stock_vaccines:
        return []
    return [value for value in ALL_VACCINES if stock_vaccines <= set(value.stock_vaccines)]


# Field choices: scopes and country plans
VACCINES = [(vaccine.value, vaccine.label) for vaccine in ALL_VACCINES]

# Field choices: stocks and VRFs
INDIVIDUAL_VACCINES = [(vaccine.value, vaccine.label) for vaccine in all_stock_vaccines()]

SUPPLY_CHAIN_VACCINE_ALIASES = {
    vaccine.value: vaccine.stocked_as.value for vaccine in ALL_VACCINES if vaccine.stocked_as is not None
}
