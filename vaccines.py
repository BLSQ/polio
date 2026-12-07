from __future__ import annotations

from dataclasses import dataclass

from django.db import models
from django.utils.translation import gettext_lazy as _


DOSES_PER_VIAL_CONFIG_SLUG = "vaccine_doses_per_vial"

COMBINATION_SEPARATOR = "&"


def combine(*values):
    """Join individual values into one storable combination, e.g. "fIPV & nOPV2"."""
    return f" {COMBINATION_SEPARATOR} ".join(values)


# Viruses
PV1 = "PV1"
PV2 = "PV2"
PV3 = "PV3"
CVDPV1 = "cVDPV1"
CVDPV2 = "cVDPV2"
WPV1 = "WPV1"

PV1_CVDPV2 = combine(PV1, CVDPV2)
CVDPV1_CVDPV2 = combine(CVDPV1, CVDPV2)

VIRUSES = [
    (PV1, _("PV1")),
    (PV2, _("PV2")),
    (PV3, _("PV3")),
    (CVDPV2, _("cVDPV2")),
    (WPV1, _("WPV1")),
    (PV1_CVDPV2, _("PV1 & cVDPV2")),
    (CVDPV1_CVDPV2, _("cVDPV1 & cVDPV2")),
]


class Vaccine(models.TextChoices):
    """One individual vaccine: what a vial actually holds.

    A member is the string stored in the DB and sent to the API (`Vaccine.IPV == "IPV"`),
    and `Vaccine("IPV")` parses a stored string.
    """

    MOPV2 = "mOPV2", _("mOPV2")
    NOPV2 = "nOPV2", _("nOPV2")
    BOPV = "bOPV", _("bOPV")
    IPV = "IPV", _("IPV")
    FIPV = "fIPV", _("fIPV")

    @property
    def stock_vaccine(self) -> Vaccine:
        """The vaccine whose stock is used: fIPV is administered from IPV vials."""
        return Vaccine.IPV if self is Vaccine.FIPV else self

    @property
    def has_own_stock(self) -> bool:
        """Whether stocks and VRFs can hold this vaccine."""
        return self.stock_vaccine is self

    @classmethod
    def stock_vaccines(cls) -> list[Vaccine]:
        """The vaccines a stock or a VRF can hold: every vaccine except fIPV."""
        return [vaccine for vaccine in cls if vaccine.has_own_stock]

    @classmethod
    def stock_choices(cls) -> list[tuple[str, str]]:
        """Field choices for stocks and VRFs."""
        return [(vaccine.value, vaccine.label) for vaccine in cls.stock_vaccines()]


# Module-level aliases, kept until the rest of this module moves to the enums.
MOPV2 = Vaccine.MOPV2
NOPV2 = Vaccine.NOPV2
BOPV = Vaccine.BOPV
IPV = Vaccine.IPV
FIPV = Vaccine.FIPV

INDIVIDUAL = tuple(Vaccine)

VACCINE_BY_NAME: dict[str, Vaccine] = {vaccine.value: vaccine for vaccine in Vaccine}


# `Vaccine | str` below: a Vaccine, or the raw string of a legacy token that matches no
# Vaccine. The `str` side goes away once parsing is strict.
def as_vaccine(vaccine: Vaccine | str) -> Vaccine | str:
    """A Vaccine for a member or a known stored value.

    An unknown token is returned unchanged rather than raising, so legacy rows still
    parse. Strict parsing is a separate change.
    """
    return VACCINE_BY_NAME.get(vaccine, vaccine)


def _stock_vaccine_of(vaccine: Vaccine | str) -> Vaccine | str:
    """`vaccine.stock_vaccine`, or the token itself for an unknown legacy token."""
    return vaccine.stock_vaccine if isinstance(vaccine, Vaccine) else vaccine


def _value_of(vaccine: Vaccine | str) -> str:
    """The stored string of a Vaccine, or the token itself for an unknown legacy token."""
    return vaccine.value if isinstance(vaccine, Vaccine) else vaccine


@dataclass(frozen=True)
class ScopeVaccine:
    """A value a campaign, round or sub-activity scope can hold: one vaccine, or a combination."""

    vaccines: tuple[Vaccine, ...] = ()

    @property
    def value(self) -> str:
        """How this combination is stored in the DB and sent to the API."""
        return combine(*self.tokens)

    @property
    def tokens(self) -> tuple[str, ...]:
        return tuple(_value_of(vaccine) for vaccine in self.vaccines)

    @property
    def stock_vaccines(self) -> tuple[Vaccine, ...]:
        """The vaccines Supply Chain holds for this scope, deduplicated: fIPV counts as IPV."""
        return tuple(dict.fromkeys(_stock_vaccine_of(vaccine) for vaccine in self.vaccines))

    @property
    def supply_chain_vaccines(self) -> tuple[str, ...]:
        return tuple(_value_of(vaccine) for vaccine in self.stock_vaccines)

    def covers(self, vaccine) -> bool:
        """Whether Supply Chain reads this scope for `vaccine`."""
        return as_vaccine(vaccine) in self.stock_vaccines


def scope(*vaccines) -> ScopeVaccine:
    return ScopeVaccine(vaccines)


# Scope values
SCOPE_MOPV2 = scope(MOPV2)
SCOPE_NOPV2 = scope(NOPV2)
SCOPE_BOPV = scope(BOPV)
SCOPE_NOPV2_BOPV = scope(NOPV2, BOPV)
SCOPE_IPV = scope(IPV)
SCOPE_FIPV = scope(FIPV)
SCOPE_IPV_BOPV = scope(IPV, BOPV)
SCOPE_FIPV_BOPV = scope(FIPV, BOPV)
SCOPE_IPV_NOPV2 = scope(IPV, NOPV2)
SCOPE_FIPV_NOPV2 = scope(FIPV, NOPV2)
SCOPE_IPV_NOPV2_BOPV = scope(IPV, NOPV2, BOPV)
SCOPE_FIPV_NOPV2_BOPV = scope(FIPV, NOPV2, BOPV)

VACCINE_CHOICES = (
    (SCOPE_MOPV2, _("mOPV2")),
    (SCOPE_NOPV2, _("nOPV2")),
    (SCOPE_BOPV, _("bOPV")),
    (SCOPE_NOPV2_BOPV, _("nOPV2 & bOPV")),
    (SCOPE_IPV, _("IPV")),
    (SCOPE_FIPV, _("fIPV")),
    (SCOPE_IPV_BOPV, _("IPV & bOPV")),
    (SCOPE_FIPV_BOPV, _("fIPV & bOPV")),
    (SCOPE_IPV_NOPV2, _("IPV & nOPV2")),
    (SCOPE_FIPV_NOPV2, _("fIPV & nOPV2")),
    (SCOPE_IPV_NOPV2_BOPV, _("IPV & nOPV2 & bOPV")),
    (SCOPE_FIPV_NOPV2_BOPV, _("fIPV & nOPV2 & bOPV")),
)

BOPV_RESPONSE_SCOPES = (SCOPE_BOPV, SCOPE_IPV, SCOPE_FIPV, SCOPE_IPV_BOPV, SCOPE_FIPV_BOPV)

CVDPV2_RESPONSE_SCOPES = (SCOPE_NOPV2, SCOPE_IPV, SCOPE_FIPV, SCOPE_IPV_NOPV2, SCOPE_FIPV_NOPV2)

# Both two-virus combinations accept everything except mOPV2
MULTI_VIRUS_RESPONSE_SCOPES = (
    SCOPE_NOPV2,
    SCOPE_BOPV,
    SCOPE_NOPV2_BOPV,
    SCOPE_IPV,
    SCOPE_FIPV,
    SCOPE_IPV_NOPV2,
    SCOPE_IPV_BOPV,
    SCOPE_IPV_NOPV2_BOPV,
    SCOPE_FIPV_NOPV2,
    SCOPE_FIPV_BOPV,
    SCOPE_FIPV_NOPV2_BOPV,
)

RESPONSE_SCOPES_BY_VIRUS = {
    PV1: BOPV_RESPONSE_SCOPES,
    PV3: BOPV_RESPONSE_SCOPES,
    CVDPV2: CVDPV2_RESPONSE_SCOPES,
    WPV1: BOPV_RESPONSE_SCOPES,
    PV1_CVDPV2: MULTI_VIRUS_RESPONSE_SCOPES,
    CVDPV1_CVDPV2: MULTI_VIRUS_RESPONSE_SCOPES,
}


VACCINES = [(scope_vaccine.value, label) for scope_vaccine, label in VACCINE_CHOICES]

INDIVIDUAL_VACCINES = Vaccine.stock_choices()

VACCINES_BY_VIRUS = {
    virus: [scope_vaccine.value for scope_vaccine in scope_vaccines]
    for virus, scope_vaccines in RESPONSE_SCOPES_BY_VIRUS.items()
}

SUPPLY_CHAIN_VACCINE_ALIASES = {
    vaccine.value: vaccine.stock_vaccine.value for vaccine in Vaccine if not vaccine.has_own_stock
}

SCOPE_VACCINES = {scope_vaccine.value: scope_vaccine for scope_vaccine, _label in VACCINE_CHOICES}


def parse_scope_vaccine(value):
    """Build a ScopeVaccine from any string, including values outside VACCINES."""
    tokens = [token.strip() for token in (value or "").split(COMBINATION_SEPARATOR)]
    return ScopeVaccine(tuple(as_vaccine(token) for token in tokens if token))


def get_scope_vaccine(value):
    """Registry lookup that still answers for legacy or free-form values."""
    known = SCOPE_VACCINES.get(value)
    return known if known is not None else parse_scope_vaccine(value)


def invalid_vaccines_for_virus(virus, vaccines):
    allowed_vaccines = VACCINES_BY_VIRUS.get(virus)
    if not virus or allowed_vaccines is None:
        return []
    return sorted(vaccine for vaccine in vaccines if vaccine not in allowed_vaccines)


def normalize_vaccine_for_supply_chain(vaccine):
    return _value_of(_stock_vaccine_of(as_vaccine(vaccine)))


def scope_vaccines_for_individual_vaccine(vaccine):
    """Every VACCINES value whose vaccines include `vaccine`, once fIPV is read as IPV."""
    return [value for value, scope_vaccine in SCOPE_VACCINES.items() if scope_vaccine.covers(vaccine)]


def supply_chain_vaccines_for_scope_vaccine(scope_vaccine):
    if not scope_vaccine:
        return []
    return sorted(get_scope_vaccine(scope_vaccine).supply_chain_vaccines)
