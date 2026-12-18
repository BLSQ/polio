from dataclasses import FrozenInstanceError

from django.test import SimpleTestCase

from plugins.polio.vaccines import vaccines as vac
from plugins.polio.vaccines.viruses import (
    ALL_VIRUSES,
    CVDPV1_CVDPV2,
    CVDPV2,
    PV1,
    PV1_CVDPV2,
    PV2,
    PV3,
    VACCINES_BY_VIRUS,
    VIRUSES,
    WPV1,
    Virus,
    allowed_vaccine_values,
    get_virus,
    invalid_vaccines_for_virus,
)


class VirusValuesTestCase(SimpleTestCase):
    """A Virus holds its stored string in `value`, and `get_virus()` parses a stored string back."""

    def test_the_choices_are_unchanged(self):
        """`Campaign.virus` uses these choices, and the migrations embed them: a change in this
        test is a migration."""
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

    def test_a_virus_is_not_its_stored_string(self):
        self.assertNotIsInstance(PV1, str)
        self.assertNotEqual("PV1", PV1)
        self.assertNotIn("PV1", ALL_VIRUSES)

    def test_a_stored_string_parses_to_its_virus(self):
        for virus in ALL_VIRUSES:
            with self.subTest(virus=virus.value):
                self.assertIs(virus, get_virus(virus.value))

    def test_parsing_an_unknown_string_raises(self):
        """Without a default, a blank value is a data error too. cVDPV1 and cVDPV3 are display
        names of PV1 and PV3: they are never stored."""
        for value in ["XYZ", "", None, "pv1", "cVDPV1", "cVDPV3", "cVDPV2 & PV1"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                get_virus(value)

    def test_the_labels_are_the_stored_values(self):
        for virus in ALL_VIRUSES:
            with self.subTest(virus=virus.value):
                self.assertEqual(virus.value, str(virus.label))

    def test_viruses_are_equal_by_value(self):
        self.assertEqual(PV1, Virus(value="PV1", label="another label"))

    def test_a_virus_is_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            PV1.value = "PV3"


class GetVirusDefaultTestCase(SimpleTestCase):
    """A `default` makes `get_virus` lenient, for values that may be unknown or blank:
    `Campaign.virus` is nullable, and 75 production campaigns have no virus."""

    def test_a_stored_string_ignores_the_default(self):
        for virus in ALL_VIRUSES:
            with self.subTest(virus=virus.value):
                self.assertIs(virus, get_virus(virus.value, None))

    def test_an_unknown_or_blank_string_returns_the_default(self):
        for value in ["XYZ", "", None, "pv1", "cVDPV1"]:
            with self.subTest(value=value):
                self.assertIsNone(get_virus(value, None))
                self.assertIs(PV1, get_virus(value, PV1))


class VirusAllowedVaccinesTestCase(SimpleTestCase):
    def test_the_matrix(self):
        expected = {
            PV1: [vac.BOPV],
            PV3: [vac.BOPV],
            WPV1: [vac.BOPV],
            CVDPV2: [vac.NOPV2],
            PV1_CVDPV2: [vac.NOPV2, vac.BOPV, vac.NOPV2_BOPV],
            CVDPV1_CVDPV2: [vac.NOPV2, vac.BOPV, vac.NOPV2_BOPV],
        }
        for virus, allowed in expected.items():
            with self.subTest(virus=virus.value):
                self.assertEqual(tuple(allowed), virus.allowed_vaccines)

    def test_pv2_restricts_nothing(self):
        self.assertIsNone(PV2.allowed_vaccines)
        for vaccine in vac.ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertTrue(PV2.allows(vaccine))

    def test_every_virus_is_declared_one_way_or_the_other(self):
        for virus in ALL_VIRUSES:
            with self.subTest(virus=virus.value):
                self.assertTrue(virus.allowed_vaccines is None or len(virus.allowed_vaccines) > 0)

    def test_mopv2_is_allowed_by_no_virus(self):
        """it stays in VACCINES so stored scopes keep working but no virus offers it."""
        for virus in ALL_VIRUSES:
            with self.subTest(virus=virus.value):
                self.assertEqual(virus.allowed_vaccines is None, virus.allows(vac.MOPV2))

    def test_allows(self):
        self.assertTrue(CVDPV2.allows(vac.NOPV2))
        self.assertFalse(CVDPV2.allows(vac.BOPV))
        self.assertFalse(CVDPV2.allows(vac.NOPV2_BOPV))
        self.assertTrue(PV1_CVDPV2.allows(vac.NOPV2_BOPV))

    def test_a_restriction_only_holds_scope_vaccines(self):
        """A scope can't hold IPV today (`in_scopes=False`), so no virus may offer it."""
        with self.assertRaises(ValueError) as error:
            Virus(value="XYZ", label="XYZ", allowed_vaccines=(vac.IPV,))

        self.assertEqual("XYZ: not scope vaccines: ['IPV']", str(error.exception))

    def test_an_empty_restriction_is_a_declaration_error(self):
        with self.assertRaises(ValueError) as error:
            Virus(value="XYZ", label="XYZ", allowed_vaccines=())

        self.assertEqual("XYZ: use None for no restriction, not an empty tuple", str(error.exception))

    def test_the_restriction_is_not_part_of_equality(self):
        """Viruses are equal by value, as before: the matrix is data hanging off the value."""
        self.assertEqual(CVDPV2, Virus(value="cVDPV2", label="another label"))


class VaccinesByVirusTestCase(SimpleTestCase):
    """The stored-string view of the matrix, which the API and the frontend mirror read."""

    def test_the_matrix_as_stored_strings(self):
        expected = {
            "PV1": ["bOPV"],
            "PV3": ["bOPV"],
            "cVDPV2": ["nOPV2"],
            "WPV1": ["bOPV"],
            "PV1 & cVDPV2": ["nOPV2", "bOPV", "nOPV2 & bOPV"],
            "cVDPV1 & cVDPV2": ["nOPV2", "bOPV", "nOPV2 & bOPV"],
        }
        self.assertEqual(expected, VACCINES_BY_VIRUS)

    def test_a_virus_with_no_restriction_has_no_key(self):
        """A missing key and an empty list must not be confused: PV2 allows everything."""
        self.assertNotIn("PV2", VACCINES_BY_VIRUS)

    def test_the_keys_are_stored_virus_values(self):
        """Keyed by what `Campaign.virus` holds, never by the frontend labels (cVDPV1/cVDPV3):
        keying on a label would silently match nothing."""
        for value in VACCINES_BY_VIRUS:
            with self.subTest(value=value):
                self.assertIs(get_virus(value), get_virus(value))
        self.assertNotIn("cVDPV1", VACCINES_BY_VIRUS)
        self.assertNotIn("cVDPV3", VACCINES_BY_VIRUS)


class AllowedVaccineValuesTestCase(SimpleTestCase):
    """`allowed_vaccine_values(stored virus)` — None means "no restriction"."""

    def test_a_virus_with_a_row(self):
        self.assertEqual(["nOPV2"], allowed_vaccine_values("cVDPV2"))
        self.assertEqual(["nOPV2", "bOPV", "nOPV2 & bOPV"], allowed_vaccine_values("PV1 & cVDPV2"))

    def test_a_virus_without_a_row(self):
        self.assertIsNone(allowed_vaccine_values("PV2"))

    def test_a_blank_or_unknown_virus_restricts_nothing(self):
        """`Campaign.virus` is nullable and holds legacy values ("ABC" exists in tests): reading
        one must not raise, and an unparseable virus can't restrict anything."""
        for value in [None, "", "XYZ", "cvdpv2", "cVDPV1"]:
            with self.subTest(value=value):
                self.assertIsNone(allowed_vaccine_values(value))


class InvalidVaccinesForVirusTestCase(SimpleTestCase):
    """`invalid_vaccines_for_virus(stored virus, submitted values)` — what the serializers reject."""

    def test_the_allowed_values_are_accepted(self):
        self.assertEqual([], invalid_vaccines_for_virus("PV1 & cVDPV2", ["nOPV2", "bOPV", "nOPV2 & bOPV"]))

    def test_a_disallowed_value_is_returned(self):
        self.assertEqual(["mOPV2"], invalid_vaccines_for_virus("cVDPV2", ["nOPV2", "mOPV2"]))
        self.assertEqual(["nOPV2 & bOPV"], invalid_vaccines_for_virus("cVDPV2", ["nOPV2 & bOPV"]))

    def test_the_order_is_kept_and_duplicates_collapse(self):
        received = invalid_vaccines_for_virus("cVDPV2", ["mOPV2", "bOPV", "mOPV2"])

        self.assertEqual(["mOPV2", "bOPV"], received)

    def test_blank_values_are_skipped(self):
        """A scope may hold no vaccine at all; 54 production campaign scopes do."""
        self.assertEqual([], invalid_vaccines_for_virus("cVDPV2", ["", None, "nOPV2"]))

    def test_a_virus_that_restricts_nothing_accepts_everything(self):
        for value in [None, "", "PV2", "XYZ"]:
            with self.subTest(virus=value):
                self.assertEqual([], invalid_vaccines_for_virus(value, ["mOPV2", "nOPV2 & bOPV"]))

    def test_an_unknown_vaccine_is_invalid(self):
        """It isn't in the allowed list, so it is reported rather than passed through — the field
        choices reject it too, this just names it first."""
        self.assertEqual(["XYZ"], invalid_vaccines_for_virus("cVDPV2", ["XYZ"]))
