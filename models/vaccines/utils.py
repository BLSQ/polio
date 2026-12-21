from __future__ import annotations

from collections.abc import Iterable

from plugins.polio.models.vaccines.vaccines import get_vaccine


DOSES_PER_VIAL_CONFIG_SLUG = "vaccine_doses_per_vial"


def single_vaccine_values(values: Iterable[str | None]) -> list[str]:
    """The single vaccines given by stored scope values, as sorted strings for the model properties
    that feed serializers, exports and `", ".join(...)`:
    ["nOPV2 & bOPV", "mOPV2", ""] -> ["bOPV", "mOPV2", "nOPV2"]. No duplicates. Blank values are
    skipped; an unknown value raises ValueError."""
    parsed = [get_vaccine(value) for value in values if value]
    found = {single for vaccine in parsed for single in vaccine.singles}
    return sorted(vaccine.value for vaccine in found)
