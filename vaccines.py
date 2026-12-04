from dataclasses import dataclass

from django.utils.translation import gettext as _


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

# Individual vaccines
MOPV2 = "mOPV2"
NOPV2 = "nOPV2"
BOPV = "bOPV"
IPV = "IPV"
FIPV = "fIPV"

# Combinations
NOPV2_BOPV = combine(NOPV2, BOPV)
IPV_BOPV = combine(IPV, BOPV)
FIPV_BOPV = combine(FIPV, BOPV)
IPV_NOPV2 = combine(IPV, NOPV2)
FIPV_NOPV2 = combine(FIPV, NOPV2)
IPV_NOPV2_BOPV = combine(IPV, NOPV2, BOPV)
FIPV_NOPV2_BOPV = combine(FIPV, NOPV2, BOPV)

VACCINES = [
    (MOPV2, _("mOPV2")),
    (NOPV2, _("nOPV2")),
    (BOPV, _("bOPV")),
    (NOPV2_BOPV, _("nOPV2 & bOPV")),
    (IPV, _("IPV")),
    (FIPV, _("fIPV")),
    (IPV_BOPV, _("IPV & bOPV")),
    (FIPV_BOPV, _("fIPV & bOPV")),
    (IPV_NOPV2, _("IPV & nOPV2")),
    (FIPV_NOPV2, _("fIPV & nOPV2")),
    (IPV_NOPV2_BOPV, _("IPV & nOPV2 & bOPV")),
    (FIPV_NOPV2_BOPV, _("fIPV & nOPV2 & bOPV")),
]

INDIVIDUAL_VACCINES = [
    (MOPV2, _("mOPV2")),
    (NOPV2, _("nOPV2")),
    (BOPV, _("bOPV")),
    (IPV, _("IPV")),
]

BOPV_RESPONSE_VACCINES = [BOPV, IPV, FIPV, IPV_BOPV, FIPV_BOPV]

# Both two-virus combinations accept everything except mOPV2, which is only ever used alone.
MULTI_VIRUS_RESPONSE_VACCINES = [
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
]

VACCINES_BY_VIRUS = {
    PV1: BOPV_RESPONSE_VACCINES,
    PV3: BOPV_RESPONSE_VACCINES,
    CVDPV2: [NOPV2, IPV, FIPV, IPV_NOPV2, FIPV_NOPV2],
    WPV1: BOPV_RESPONSE_VACCINES,
    PV1_CVDPV2: MULTI_VIRUS_RESPONSE_VACCINES,
    CVDPV1_CVDPV2: MULTI_VIRUS_RESPONSE_VACCINES,
}

SUPPLY_CHAIN_VACCINE_ALIASES = {FIPV: IPV}


@dataclass(frozen=True)
class ScopeVaccine:
    value: str
    tokens: tuple = ()

    @property
    def supply_chain_vaccines(self) -> tuple:
        """The tokens as Supply Chain sees them: fIPV is requested and stocked as IPV."""
        deduplicated = {}
        for token in self.tokens:
            deduplicated[SUPPLY_CHAIN_VACCINE_ALIASES.get(token, token)] = None
        return tuple(deduplicated)

    def covers(self, individual_vaccine):
        return individual_vaccine in self.supply_chain_vaccines


def parse_scope_vaccine(value):
    """Build a ScopeVaccine from any string, including values outside VACCINES."""
    return ScopeVaccine(
        value=value,
        tokens=tuple(token.strip() for token in (value or "").split(COMBINATION_SEPARATOR) if token.strip()),
    )


SCOPE_VACCINES = {value: parse_scope_vaccine(value) for value, _label in VACCINES}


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
    return SUPPLY_CHAIN_VACCINE_ALIASES.get(vaccine, vaccine)


def scope_vaccines_for_individual_vaccine(vaccine):
    """Every VACCINES value whose vaccines include `vaccine`, once fIPV is read as IPV."""
    return [value for value, scope in SCOPE_VACCINES.items() if scope.covers(vaccine)]


def supply_chain_vaccines_for_scope_vaccine(scope_vaccine):
    if not scope_vaccine:
        return []
    return sorted(set(get_scope_vaccine(scope_vaccine).supply_chain_vaccines))


DOSES_PER_VIAL = {
    MOPV2: 20,
    NOPV2: 50,
    BOPV: 20,
}
