from dataclasses import FrozenInstanceError

from django.test import SimpleTestCase

from plugins.polio.vaccines.vaccines import ALL_VACCINES, BOPV, FIPV_NOPV2, IPV, IPV_BOPV, MOPV2, NOPV2
from plugins.polio.vaccines.viruses import (
    ALL_VIRUSES,
    CVDPV2,
    PV1,
    PV2,
    VACCINES_BY_VIRUS,
    VIRUSES,
    Virus,
    get_virus,
)


# The spec matrix of POLIO-2239, written out as stored strings on purpose: it must not be derived
# from the module it checks.
BOPV_RESPONSE = ["bOPV", "IPV", "fIPV", "IPV & bOPV", "fIPV & bOPV"]
EVERYTHING_BUT_MOPV2 = [
    "nOPV2",
    "bOPV",
    "nOPV2 & bOPV",
    "IPV",
    "fIPV",
    "IPV & nOPV2",
    "IPV & bOPV",
    "IPV & nOPV2 & bOPV",
    "fIPV & nOPV2",
    "fIPV & bOPV",
    "fIPV & nOPV2 & bOPV",
]
SPEC_ALLOWED_VACCINES = {
    "PV1": BOPV_RESPONSE,
    "PV3": BOPV_RESPONSE,
    "WPV1": BOPV_RESPONSE,
    "cVDPV2": ["nOPV2", "IPV", "fIPV", "IPV & nOPV2", "fIPV & nOPV2"],
    "PV1 & cVDPV2": EVERYTHING_BUT_MOPV2,
    "cVDPV1 & cVDPV2": EVERYTHING_BUT_MOPV2,
    "PV2": None,  # legacy: no restriction
}


class VirusValuesTestCase(SimpleTestCase):
    """A Virus holds its stored string in `value`, and `get_virus()` parses a stored string back."""

    def test_the_stored_values_and_their_order_are_unchanged(self):
        """Migrations embed these literals in this order, and existing campaigns hold them."""
        expected_values = ["PV1", "PV2", "PV3", "cVDPV2", "WPV1", "PV1 & cVDPV2", "cVDPV1 & cVDPV2"]
        self.assertEqual(expected_values, [virus.value for virus in ALL_VIRUSES])

    def test_the_choices(self):
        """Unchanged from develop: each label is its value. Aligning them with the frontend
        (PV1 -> cVDPV1, PV3 -> cVDPV3) is BL-22, not done yet."""
        expected_choices = [
            ("PV1", "PV1"),
            ("PV2", "PV2"),
            ("PV3", "PV3"),
            ("cVDPV2", "cVDPV2"),
            ("WPV1", "WPV1"),
            ("PV1 & cVDPV2", "PV1 & cVDPV2"),
            ("cVDPV1 & cVDPV2", "cVDPV1 & cVDPV2"),
        ]
        self.assertEqual(expected_choices, [(value, str(label)) for value, label in VIRUSES])
        for value, _label in VIRUSES:
            with self.subTest(value=value):
                self.assertIs(str, type(value))

    def test_a_virus_is_not_its_stored_string(self):
        self.assertNotIsInstance(PV1, str)
        self.assertNotEqual("PV1", PV1)

    def test_a_stored_string_parses_to_its_virus(self):
        for virus in ALL_VIRUSES:
            with self.subTest(virus=virus.value):
                self.assertIs(virus, get_virus(virus.value))

    def test_parsing_an_unknown_string_raises(self):
        for value in ["XYZ", "", "pv1", "cVDPV1", "cVDPV2 & PV1"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                get_virus(value)

    def test_viruses_are_equal_by_value(self):
        self.assertEqual(PV1, Virus(value="PV1", label="another label"))
        self.assertEqual(len(ALL_VIRUSES), len(set(ALL_VIRUSES)))

    def test_a_virus_is_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            PV1.value = "PV3"


class VirusDeclarationTestCase(SimpleTestCase):
    def test_no_restriction_is_none_not_an_empty_tuple(self):
        with self.assertRaises(ValueError):
            Virus(value="XYZ", label="XYZ", allowed_vaccines=())

    def test_an_allowed_vaccine_is_listed_once(self):
        with self.assertRaises(ValueError):
            Virus(value="XYZ", label="XYZ", allowed_vaccines=(BOPV, IPV, BOPV))


class VirusAllowedVaccinesTestCase(SimpleTestCase):
    """Which vaccines a campaign can use in its scopes, per virus (POLIO-2239 spec matrix)."""

    def test_allowed_vaccines_match_the_spec(self):
        self.assertEqual(set(SPEC_ALLOWED_VACCINES), {virus.value for virus in ALL_VIRUSES})
        for virus in ALL_VIRUSES:
            with self.subTest(virus=virus.value):
                expected = SPEC_ALLOWED_VACCINES[virus.value]
                received = None if virus.allowed_vaccines is None else [vac.value for vac in virus.allowed_vaccines]
                self.assertEqual(expected, received)

    def test_mopv2_is_never_allowed_by_a_restricted_virus(self):
        for virus in ALL_VIRUSES:
            if virus.is_restricted:
                with self.subTest(virus=virus.value):
                    self.assertFalse(virus.allows(MOPV2))

    def test_an_unrestricted_virus_allows_everything(self):
        self.assertFalse(PV2.is_restricted)
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertTrue(PV2.allows(vaccine))
        self.assertEqual([], PV2.invalid_vaccines(ALL_VACCINES))

    def test_invalid_vaccines(self):
        received = CVDPV2.invalid_vaccines([MOPV2, NOPV2, BOPV, IPV_BOPV, MOPV2])
        self.assertEqual([MOPV2, BOPV, IPV_BOPV], received)
        self.assertEqual([], CVDPV2.invalid_vaccines([NOPV2, FIPV_NOPV2]))
        self.assertEqual([], CVDPV2.invalid_vaccines([]))

    def test_vaccines_by_virus_is_derived_from_the_viruses(self):
        """The string view used by the current callers: restricted viruses only."""
        expected = {virus: vaccines for virus, vaccines in SPEC_ALLOWED_VACCINES.items() if vaccines is not None}
        self.assertEqual(expected, VACCINES_BY_VIRUS)
