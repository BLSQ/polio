from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import overload

from django.utils.translation import gettext_lazy as _

from plugins.polio.vaccines.vaccines import BOPV, NOPV2, NOPV2_BOPV, Vaccine


@dataclass(frozen=True)
class Virus:
    """A campaign virus. Like Vaccine, it is not a string: `value` is what `Campaign.virus` stores,
    and `get_virus()` turns a stored string back into its Virus. Two Viruses are equal when their
    values are equal.

    `PV1` and `PV3` are the stored values of cVDPV1 and cVDPV3; the frontend renames them for
    display (`js/src/constants/virus.ts`), the database never holds `cVDPV1` or `cVDPV3` alone.
    """

    value: str
    label: str = field(compare=False, repr=False)
    # `None` means no restriction, which is the legacy `PV2` case
    # and also what an unknown or absent virus falls back to.
    allowed_vaccines: tuple[Vaccine, ...] | None = field(default=None, compare=False, repr=False)

    def __post_init__(self):
        if self.allowed_vaccines is not None:
            if not self.allowed_vaccines:
                raise ValueError(f"{self.value}: use None for no restriction, not an empty tuple")
            not_in_scopes = [vaccine.value for vaccine in self.allowed_vaccines if not vaccine.in_scopes]
            if not_in_scopes:
                raise ValueError(f"{self.value}: not scope vaccines: {not_in_scopes}")

    def allows(self, vaccine: Vaccine) -> bool:
        """Whether a scope of a campaign with this virus may hold `vaccine`."""
        return self.allowed_vaccines is None or vaccine in self.allowed_vaccines


PV1 = Virus(value="PV1", label=_("PV1"), allowed_vaccines=(BOPV,))
# PV2 has no row in the matrix: it constrains nothing, and the frontend doesn't offer it.
PV2 = Virus(value="PV2", label=_("PV2"))
PV3 = Virus(value="PV3", label=_("PV3"), allowed_vaccines=(BOPV,))
CVDPV2 = Virus(value="cVDPV2", label=_("cVDPV2"), allowed_vaccines=(NOPV2,))
WPV1 = Virus(value="WPV1", label=_("WPV1"), allowed_vaccines=(BOPV,))
PV1_CVDPV2 = Virus(value="PV1 & cVDPV2", label=_("PV1 & cVDPV2"), allowed_vaccines=(NOPV2, BOPV, NOPV2_BOPV))
CVDPV1_CVDPV2 = Virus(value="cVDPV1 & cVDPV2", label=_("cVDPV1 & cVDPV2"), allowed_vaccines=(NOPV2, BOPV, NOPV2_BOPV))

# The order of the choices in the migrations: don't reorder.
ALL_VIRUSES: tuple[Virus, ...] = (PV1, PV2, PV3, CVDPV2, WPV1, PV1_CVDPV2, CVDPV1_CVDPV2)

_VIRUS_BY_VALUE: dict[str, Virus] = {virus.value: virus for virus in ALL_VIRUSES}


_RAISE = object()


@overload
def get_virus(value: str) -> Virus: ...


@overload
def get_virus(value: str | None, default: Virus | None) -> Virus | None: ...


def get_virus(value, default=_RAISE):
    """The Virus stored as `value`. Raises ValueError for an unknown or blank value, unless a
    `default` is given, which is then returned instead."""
    virus = _VIRUS_BY_VALUE.get(value or "")
    if virus is None:
        if default is _RAISE:
            raise ValueError(f"Unknown virus: {value!r}")
        return default
    return virus


# Field choices: Campaign.virus
VIRUSES = [(virus.value, virus.label) for virus in ALL_VIRUSES]

VACCINES_BY_VIRUS: dict[str, list[str]] = {
    virus.value: [vaccine.value for vaccine in virus.allowed_vaccines]
    for virus in ALL_VIRUSES
    if virus.allowed_vaccines is not None
}


def allowed_vaccine_values(value: str | None) -> list[str] | None:
    virus = get_virus(value, None)
    if virus is None or virus.allowed_vaccines is None:
        return None
    return [vaccine.value for vaccine in virus.allowed_vaccines]


def invalid_vaccines_for_virus(value: str | None, vaccine_values: Iterable[str | None]) -> list[str]:
    allowed = allowed_vaccine_values(value)
    if allowed is None:
        return []
    invalid = []
    for vaccine_value in vaccine_values:
        if vaccine_value and vaccine_value not in allowed and vaccine_value not in invalid:
            invalid.append(vaccine_value)
    return invalid
