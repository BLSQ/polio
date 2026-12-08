from __future__ import annotations

from collections.abc import Iterable

from django.core.exceptions import ValidationError

from plugins.polio.vaccines.vaccines import ALL_VACCINES, Vaccine, find_vaccine, get_vaccine, scope_vaccines_for
from plugins.polio.vaccines.viruses import VACCINES_BY_VIRUS, Virus, find_virus


DOSES_PER_VIAL_CONFIG_SLUG = "vaccine_doses_per_vial"


def individual_vaccines(values: Iterable[str | None]) -> list[Vaccine]:
    """The single vaccines given by stored scope values, fIPV kept as fIPV:
    ["fIPV & nOPV2", "nOPV2"] -> [nOPV2, fIPV]. No duplicates, in ALL_VACCINES order.
    Blank values are skipped; an unknown value raises ValueError."""
    return _in_all_vaccines_order(single for vaccine in _parse(values) for single in vaccine.singles)


def stock_vaccines_of(values: Iterable[str | None]) -> list[Vaccine]:
    """The stock vaccines of stored scope values, fIPV counted as IPV: ["fIPV & nOPV2"] -> [nOPV2, IPV].
    Never a combination or fIPV. No duplicates, in ALL_VACCINES order.
    Blank values are skipped; an unknown value raises ValueError."""
    return _in_all_vaccines_order(stock for vaccine in _parse(values) for stock in vaccine.stock_vaccines)


def _parse(values: Iterable[str | None]) -> list[Vaccine]:
    return [get_vaccine(value) for value in values if value]


def _in_all_vaccines_order(vaccines: Iterable[Vaccine]) -> list[Vaccine]:
    found = set(vaccines)
    return [vaccine for vaccine in ALL_VACCINES if vaccine in found]


def validate_scope_vaccines(virus: str | None, new_values: Iterable[str]) -> None:
    """Raise a ValidationError if the campaign's virus doesn't allow one of the new scope vaccines.

    No restriction when the virus is blank, unrestricted (PV2) or unknown (legacy rows).
    Blank values are skipped; a value that isn't a known vaccine is reported as invalid.
    """
    known_virus = find_virus(virus)
    if known_virus is None or not known_virus.is_restricted:
        return
    invalid_values = sorted(
        value for value in set(new_values) if value and not _is_allowed(known_virus, find_vaccine(value))
    )
    if invalid_values:
        allowed_values = ", ".join(vaccine.value for vaccine in known_virus.allowed_vaccines)
        raise ValidationError(
            f"Vaccine(s) {', '.join(invalid_values)} cannot be used for virus {known_virus.value}. "
            f"Allowed: {allowed_values}"
        )


def _is_allowed(virus: Virus, vaccine: Vaccine | None) -> bool:
    return vaccine is not None and virus.allows(vaccine)


def invalid_vaccines_for_virus(virus, vaccines):
    allowed_vaccines = VACCINES_BY_VIRUS.get(virus)
    if not virus or allowed_vaccines is None:
        return []
    return sorted(vaccine for vaccine in vaccines if vaccine not in allowed_vaccines)


# Lenient parsing of stored strings. Rows can hold values outside ALL_VACCINES (legacy or
# free-form data), so the helpers below never raise: a token that matches no Vaccine is kept
# as a raw string (hence `Vaccine | str`). That side goes away once parsing is strict.


def as_vaccine(vaccine: Vaccine | str) -> Vaccine | str:
    """The Vaccine for a Vaccine or a stored value, or the value unchanged if it matches none."""
    if isinstance(vaccine, Vaccine):
        return vaccine
    return find_vaccine(vaccine) or vaccine


def _singles_of(value: str | None) -> tuple[Vaccine | str, ...]:
    """The single vaccines of a stored value. An unknown value is split on the separator."""
    known = as_vaccine(value or "")
    if isinstance(known, Vaccine):
        return known.singles
    tokens = (token.strip() for token in (value or "").split("&"))
    return tuple(as_vaccine(token) for token in tokens if token)


def _stock_vaccines(single: Vaccine | str) -> tuple[Vaccine | str, ...]:
    return single.stock_vaccines if isinstance(single, Vaccine) else (single,)


def _value_of(vaccine: Vaccine | str) -> str:
    return vaccine.value if isinstance(vaccine, Vaccine) else vaccine


def component_values(value: str | None) -> tuple[str, ...]:
    """The single vaccines of a stored value, as strings: "fIPV & nOPV2" -> ("fIPV", "nOPV2")."""
    return tuple(_value_of(single) for single in _singles_of(value))


def normalize_vaccine_for_supply_chain(vaccine: Vaccine | str) -> str:
    """The stock a single vaccine draws on (fIPV -> IPV). Combinations and unknown values are
    returned unchanged."""
    known = as_vaccine(vaccine)
    if isinstance(known, Vaccine) and not known.is_combination:
        return known.stock_vaccines[0].value
    return _value_of(vaccine)


def scope_vaccines_for_individual_vaccine(vaccine: Vaccine | str) -> list[str]:
    """Every stored value that draws on `vaccine`'s stock. Empty for fIPV, for a combination and
    for an unknown value."""
    known = as_vaccine(vaccine)
    if not isinstance(known, Vaccine):
        return []
    return [value.value for value in scope_vaccines_for(known)]


def supply_chain_vaccines_for_scope_vaccine(scope_vaccine: str | None) -> list[str]:
    """The stocks a stored value draws on, sorted: "fIPV & nOPV2" -> ["IPV", "nOPV2"]."""
    stock_vaccines = {
        _value_of(stock_vaccine) for single in _singles_of(scope_vaccine) for stock_vaccine in _stock_vaccines(single)
    }
    return sorted(stock_vaccines)
