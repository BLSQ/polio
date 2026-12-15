from __future__ import annotations

from dataclasses import dataclass, field
from typing import overload

from django.utils.translation import gettext_lazy as _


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


PV1 = Virus(value="PV1", label=_("PV1"))
PV2 = Virus(value="PV2", label=_("PV2"))
PV3 = Virus(value="PV3", label=_("PV3"))
CVDPV2 = Virus(value="cVDPV2", label=_("cVDPV2"))
WPV1 = Virus(value="WPV1", label=_("WPV1"))
PV1_CVDPV2 = Virus(value="PV1 & cVDPV2", label=_("PV1 & cVDPV2"))
CVDPV1_CVDPV2 = Virus(value="cVDPV1 & cVDPV2", label=_("cVDPV1 & cVDPV2"))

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
