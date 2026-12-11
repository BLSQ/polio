from __future__ import annotations

from collections.abc import Iterable

from plugins.polio.vaccines.vaccines import ALL_VACCINES, Vaccine, get_vaccine


DOSES_PER_VIAL_CONFIG_SLUG = "vaccine_doses_per_vial"


def individual_vaccines(values: Iterable[str | None]) -> list[Vaccine]:
    """The single vaccines given by stored scope values:
    ["nOPV2 & bOPV", "mOPV2"] -> [mOPV2, nOPV2, bOPV]. No duplicates, in ALL_VACCINES order.
    Blank values are skipped; an unknown value raises ValueError."""
    parsed = [get_vaccine(value) for value in values if value]
    found = {single for vaccine in parsed for single in vaccine.singles}
    return [vaccine for vaccine in ALL_VACCINES if vaccine in found]


def single_vaccine_values(values: Iterable[str | None]) -> list[str]:
    """`individual_vaccines` as sorted strings, for the model properties that feed serializers,
    exports and `", ".join(...)`: ["nOPV2 & bOPV", ""] -> ["bOPV", "nOPV2"]."""
    return sorted(vaccine.value for vaccine in individual_vaccines(values))
