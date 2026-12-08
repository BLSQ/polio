from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from django.utils.translation import gettext_lazy as _

from plugins.polio.vaccines.vaccines import (
    BOPV,
    FIPV,
    FIPV_BOPV,
    FIPV_NOPV2,
    FIPV_NOPV2_BOPV,
    IPV,
    IPV_BOPV,
    IPV_NOPV2,
    IPV_NOPV2_BOPV,
    NOPV2,
    NOPV2_BOPV,
    Vaccine,
)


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


def find_virus(value: str | None) -> Virus | None:
    """`get_virus` for inputs that may be unknown, like legacy rows: None instead of raising."""
    return _VIRUS_BY_VALUE.get(value or "")


# Field choices: Campaign.virus
VIRUSES = [(virus.value, virus.label) for virus in ALL_VIRUSES]

# Restricted viruses only: legacy viruses have no entry.
VACCINES_BY_VIRUS = {
    virus.value: [vaccine.value for vaccine in virus.allowed_vaccines] for virus in ALL_VIRUSES if virus.is_restricted
}
