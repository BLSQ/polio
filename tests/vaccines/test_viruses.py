from dataclasses import FrozenInstanceError

from django.test import SimpleTestCase

from plugins.polio.models.vaccines.viruses import (
    ALL_VIRUSES,
    PV1,
    VIRUSES,
    Virus,
    get_virus,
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
