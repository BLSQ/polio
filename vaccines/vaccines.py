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

    Where a value can be used:
    - scopes and country plans: every value (`VACCINES`);
    - stocks and VRFs: only the single vaccines with their own stock (`INDIVIDUAL_VACCINES`).
      Combinations are never stocked.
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
    def supplied_by(self) -> tuple[Vaccine, ...]:
        """The single vaccines whose stocks this value draws on, without duplicates:
        fIPV -> (IPV,), fIPV & nOPV2 -> (IPV, nOPV2). Never a combination, never fIPV."""
        return tuple(dict.fromkeys(single.stocked_as or single for single in self.singles))

    @property
    def has_own_stock(self) -> bool:
        """Whether stocks and VRFs can hold this value."""
        return not self.is_combination and self.stocked_as is None

    def uses_stock_of(self, vaccine: Vaccine) -> bool:
        """Whether this value draws on `vaccine`'s stock."""
        return vaccine in self.supplied_by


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


def with_own_stock() -> list[Vaccine]:
    """The values a stock or a VRF can hold: every single vaccine except fIPV."""
    return [vaccine for vaccine in ALL_VACCINES if vaccine.has_own_stock]


def using_stock_of(vaccine: Vaccine) -> list[Vaccine]:
    """Every value that draws on `vaccine`'s stock. Empty for fIPV and for a combination,
    which have no stock."""
    return [value for value in ALL_VACCINES if value.uses_stock_of(vaccine)]


def using_all_stocks_of(stocks: Iterable[Vaccine]) -> list[Vaccine]:
    """Every value that draws on each of `stocks`: (IPV, nOPV2) -> IPV & nOPV2, fIPV & nOPV2, …
    Empty when no stock is given, or when one of them has no stock (fIPV, a combination)."""
    stocks = set(stocks)
    if not stocks:
        return []
    return [value for value in ALL_VACCINES if stocks <= set(value.supplied_by)]


# Field choices: scopes and country plans
VACCINES = [(vaccine.value, vaccine.label) for vaccine in ALL_VACCINES]

# Field choices: stocks and VRFs
INDIVIDUAL_VACCINES = [(vaccine.value, vaccine.label) for vaccine in with_own_stock()]

SUPPLY_CHAIN_VACCINE_ALIASES = {
    vaccine.value: vaccine.stocked_as.value for vaccine in ALL_VACCINES if vaccine.stocked_as is not None
}
