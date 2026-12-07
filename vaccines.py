from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


DOSES_PER_VIAL_CONFIG_SLUG = "vaccine_doses_per_vial"

COMBINATION_SEPARATOR = "&"


def combine(*values):
    """Join individual values into one storable combination, e.g. "fIPV & nOPV2"."""
    return f" {COMBINATION_SEPARATOR} ".join(values)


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
            expected_value = combine(*(component.value for component in self.components))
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


_BOPV_RESPONSE = (BOPV, IPV, FIPV, IPV_BOPV, FIPV_BOPV)

_CVDPV2_RESPONSE = (NOPV2, IPV, FIPV, IPV_NOPV2, FIPV_NOPV2)

# Both two-virus combinations accept everything except mOPV2
_MULTI_VIRUS_RESPONSE = (
    NOPV2,
    BOPV,
    NOPV2_BOPV,
    IPV,
    FIPV,
    IPV_NOPV2,
    IPV_BOPV,
    IPV_NOPV2_BOPV,
    FIPV_NOPV2,
    FIPV_BOPV,
    FIPV_NOPV2_BOPV,
)

@dataclass(frozen=True)
class Virus:
    """A campaign virus. Like Vaccine, it is not a string: `value` is what `Campaign.virus` stores,
    and `get_virus()` turns a stored string back into its Virus. Two Viruses are equal when their
    values are equal."""

    value: str
    label: str = field(compare=False, repr=False)
    # The vaccines a campaign against this virus can use in its scopes.
    # None means no restriction (legacy viruses).
    allowed_vaccines: tuple[Vaccine, ...] | None = field(default=None, compare=False, repr=False)

    def __post_init__(self):
        if self.allowed_vaccines is None:
            return
        if not self.allowed_vaccines:
            raise ValueError(f"{self.value}: use None, not an empty tuple, for no restriction")
        if len(set(self.allowed_vaccines)) != len(self.allowed_vaccines):
            raise ValueError(f"{self.value}: allowed vaccines are listed twice")

    @property
    def is_restricted(self) -> bool:
        return self.allowed_vaccines is not None

    def allows(self, vaccine: Vaccine) -> bool:
        return not self.is_restricted or vaccine in self.allowed_vaccines

    def invalid_vaccines(self, vaccines: Iterable[Vaccine]) -> list[Vaccine]:
        """The vaccines this virus doesn't allow, without duplicates, in the given order."""
        return [vaccine for vaccine in dict.fromkeys(vaccines) if not self.allows(vaccine)]


PV1 = Virus(value="PV1", label=_("PV1"), allowed_vaccines=_BOPV_RESPONSE)
PV2 = Virus(value="PV2", label=_("PV2"))  # legacy: no restriction
PV3 = Virus(value="PV3", label=_("PV3"), allowed_vaccines=_BOPV_RESPONSE)
CVDPV2 = Virus(value="cVDPV2", label=_("cVDPV2"), allowed_vaccines=_CVDPV2_RESPONSE)
WPV1 = Virus(value="WPV1", label=_("WPV1"), allowed_vaccines=_BOPV_RESPONSE)
PV1_CVDPV2 = Virus(value="PV1 & cVDPV2", label=_("PV1 & cVDPV2"), allowed_vaccines=_MULTI_VIRUS_RESPONSE)
CVDPV1_CVDPV2 = Virus(value="cVDPV1 & cVDPV2", label=_("cVDPV1 & cVDPV2"), allowed_vaccines=_MULTI_VIRUS_RESPONSE)

# The order of the choices in the migrations: don't reorder.
ALL_VIRUSES: tuple[Virus, ...] = (PV1, PV2, PV3, CVDPV2, WPV1, PV1_CVDPV2, CVDPV1_CVDPV2)

_VIRUS_BY_VALUE: dict[str, Virus] = {virus.value: virus for virus in ALL_VIRUSES}


def get_virus(value: str) -> Virus:
    """The Virus stored as `value`. Raises ValueError for any other string."""
    try:
        return _VIRUS_BY_VALUE[value]
    except KeyError:
        raise ValueError(f"Unknown virus: {value!r}") from None


def validate_scope_vaccines(virus: str | None, new_values: Iterable[str]) -> None:
    """Raise a ValidationError if the campaign's virus doesn't allow one of the new scope vaccines.

    No restriction when the virus is blank, unrestricted (PV2) or unknown (legacy rows).
    Blank values are skipped; a value that isn't a known vaccine is reported as invalid.
    """
    known_virus = _VIRUS_BY_VALUE.get(virus or "")
    if known_virus is None or not known_virus.is_restricted:
        return
    invalid_values = sorted(
        value for value in set(new_values) if value and not _is_allowed(known_virus, _VACCINE_BY_VALUE.get(value))
    )
    if invalid_values:
        allowed_values = ", ".join(vaccine.value for vaccine in known_virus.allowed_vaccines)
        raise ValidationError(
            f"Vaccine(s) {', '.join(invalid_values)} cannot be used for virus {known_virus.value}. "
            f"Allowed: {allowed_values}"
        )


def _is_allowed(virus: Virus, vaccine: Vaccine | None) -> bool:
    return vaccine is not None and virus.allows(vaccine)


# Field choices: scopes and country plans
VACCINES = [(vaccine.value, vaccine.label) for vaccine in ALL_VACCINES]

# Field choices: stocks and VRFs
INDIVIDUAL_VACCINES = [(vaccine.value, vaccine.label) for vaccine in with_own_stock()]

# Field choices: Campaign.virus
VIRUSES = [(virus.value, virus.label) for virus in ALL_VIRUSES]

# Restricted viruses only: legacy viruses have no entry.
VACCINES_BY_VIRUS = {
    virus.value: [vaccine.value for vaccine in virus.allowed_vaccines] for virus in ALL_VIRUSES if virus.is_restricted
}

SUPPLY_CHAIN_VACCINE_ALIASES = {
    vaccine.value: vaccine.stocked_as.value for vaccine in ALL_VACCINES if vaccine.stocked_as is not None
}


# Lenient parsing of stored strings. Rows can hold values outside ALL_VACCINES (legacy or
# free-form data), so the helpers below never raise: a token that matches no Vaccine is kept
# as a raw string (hence `Vaccine | str`). That side goes away once parsing is strict.


def as_vaccine(vaccine: Vaccine | str) -> Vaccine | str:
    """The Vaccine for a Vaccine or a stored value, or the value unchanged if it matches none."""
    if isinstance(vaccine, Vaccine):
        return vaccine
    return _VACCINE_BY_VALUE.get(vaccine, vaccine)


def _singles_of(value: str | None) -> tuple[Vaccine | str, ...]:
    """The single vaccines of a stored value. An unknown value is split on the separator."""
    known = as_vaccine(value or "")
    if isinstance(known, Vaccine):
        return known.singles
    tokens = (token.strip() for token in (value or "").split(COMBINATION_SEPARATOR))
    return tuple(as_vaccine(token) for token in tokens if token)


def _supplied_by(single: Vaccine | str) -> tuple[Vaccine | str, ...]:
    return single.supplied_by if isinstance(single, Vaccine) else (single,)


def _value_of(vaccine: Vaccine | str) -> str:
    return vaccine.value if isinstance(vaccine, Vaccine) else vaccine


def component_values(value: str | None) -> tuple[str, ...]:
    """The single vaccines of a stored value, as strings: "fIPV & nOPV2" -> ("fIPV", "nOPV2")."""
    return tuple(_value_of(single) for single in _singles_of(value))


def invalid_vaccines_for_virus(virus, vaccines):
    allowed_vaccines = VACCINES_BY_VIRUS.get(virus)
    if not virus or allowed_vaccines is None:
        return []
    return sorted(vaccine for vaccine in vaccines if vaccine not in allowed_vaccines)


def normalize_vaccine_for_supply_chain(vaccine: Vaccine | str) -> str:
    """The stock a single vaccine draws on (fIPV -> IPV). Combinations and unknown values are
    returned unchanged."""
    known = as_vaccine(vaccine)
    if isinstance(known, Vaccine) and not known.is_combination:
        return known.supplied_by[0].value
    return _value_of(vaccine)


def scope_vaccines_for_individual_vaccine(vaccine: Vaccine | str) -> list[str]:
    """Every stored value that draws on `vaccine`'s stock. Empty for fIPV, for a combination and
    for an unknown value."""
    known = as_vaccine(vaccine)
    if not isinstance(known, Vaccine):
        return []
    return [value.value for value in using_stock_of(known)]


def supply_chain_vaccines_for_scope_vaccine(scope_vaccine: str | None) -> list[str]:
    """The stocks a stored value draws on, sorted: "fIPV & nOPV2" -> ["IPV", "nOPV2"]."""
    stock_vaccines = {
        _value_of(stock_vaccine) for single in _singles_of(scope_vaccine) for stock_vaccine in _supplied_by(single)
    }
    return sorted(stock_vaccines)
