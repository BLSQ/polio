from dataclasses import FrozenInstanceError

from django.test import SimpleTestCase

from plugins.polio.models.vaccines import vaccines as v
from plugins.polio.models.vaccines.vaccines import (
    ALL_VACCINES,
    INDIVIDUAL_VACCINES,
    VACCINES,
    Vaccine,
    get_vaccine,
    scope_vaccines,
    single_vaccines,
)


EXPECTED_SINGLES = {
    v.MOPV2: (v.MOPV2,),
    v.NOPV2: (v.NOPV2,),
    v.BOPV: (v.BOPV,),
    v.NOPV2_BOPV: (v.NOPV2, v.BOPV),
    v.IPV: (v.IPV,),
}


class VaccineValuesTestCase(SimpleTestCase):
    """A Vaccine holds its stored string in `value`, and `get_vaccine()` parses a stored string back."""

    def test_a_vaccine_is_not_its_stored_string(self):
        self.assertNotIsInstance(v.NOPV2, str)
        self.assertNotEqual("nOPV2", v.NOPV2)
        self.assertNotIn("nOPV2", ALL_VACCINES)

    def test_a_stored_string_parses_to_its_vaccine(self):
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertIs(vaccine, get_vaccine(vaccine.value))

    def test_parsing_an_unknown_string_raises(self):
        """Without a default, only the declared spelling parses: no case folding, no reordering of
        a combination, and a blank value is a data error too."""
        unknown_values = [
            "XYZ",
            "",
            None,
            "nopv2",
            "mOPV2 & bOPV",
            "bOPV & nOPV2",
            "nOPV2&bOPV",
            "fIPV",
            "IPV & bOPV",
            "IPV & nOPV2",
        ]
        for value in unknown_values:
            with self.subTest(value=value), self.assertRaises(ValueError):
                get_vaccine(value)

    def test_the_labels_are_the_stored_values(self):
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(vaccine.value, str(vaccine.label))

    def test_vaccines_are_equal_by_value(self):
        """Equality and hashing use the value only, so a Vaccine works as a dict key or in a set."""
        self.assertEqual(v.NOPV2, Vaccine(value="nOPV2", label="another label"))

    def test_a_vaccine_is_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            v.NOPV2.value = "bOPV"


class GetVaccineDefaultTestCase(SimpleTestCase):
    """A `default` makes `get_vaccine` lenient, for inputs that may be unknown (API parameters):
    it is returned instead of raising."""

    def test_a_stored_string_ignores_the_default(self):
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertIs(vaccine, get_vaccine(vaccine.value, None))

    def test_an_unknown_or_blank_string_returns_the_default(self):
        for value in ["XYZ", "", None, "nopv2", "bOPV & nOPV2", "nOPV2&bOPV", "fIPV"]:
            with self.subTest(value=value):
                self.assertIsNone(get_vaccine(value, None))
                self.assertIs(v.BOPV, get_vaccine(value, v.BOPV))


class VaccineDeclarationTestCase(SimpleTestCase):
    """A Vaccine can't be declared in a way that contradicts its value."""

    def test_a_combination_has_at_least_two_vaccines(self):
        with self.assertRaises(ValueError):
            Vaccine(value="nOPV2", label="nOPV2", components=(v.NOPV2,))

    def test_a_combination_is_made_of_single_vaccines(self):
        with self.assertRaises(ValueError):
            Vaccine(
                value="nOPV2 & bOPV & mOPV2",
                label="nOPV2 & bOPV & mOPV2",
                components=(v.NOPV2_BOPV, v.MOPV2),
            )

    def test_a_combination_order_must_match_value(self):
        with self.assertRaises(ValueError):
            Vaccine(value="bOPV & nOPV2", label="bOPV & nOPV2", components=(v.NOPV2, v.BOPV))

    def test_a_combination_separator_must_match_value(self):
        with self.assertRaises(ValueError):
            Vaccine(value="nOPV2&bOPV", label="nOPV2&bOPV", components=(v.NOPV2, v.BOPV))


class VaccineComponentsTestCase(SimpleTestCase):
    """A value is one vaccine or a combination, declared from its single vaccines."""

    def test_singles(self):
        self.assertEqual(set(ALL_VACCINES), set(EXPECTED_SINGLES))
        for vaccine, expected_singles in EXPECTED_SINGLES.items():
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(expected_singles, vaccine.singles)

    def test_a_single_vaccine_has_no_components(self):
        for vaccine in single_vaccines():
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual((), vaccine.components)

    def test_every_value_spells_out_its_singles(self):
        """The literal stored value and the declared components can't drift apart."""
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(" & ".join(single.value for single in vaccine.singles), vaccine.value)

    def test_is_combination(self):
        expected_combinations = [v.NOPV2_BOPV]
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(vaccine in expected_combinations, vaccine.is_combination)


class VaccineFieldMembershipTestCase(SimpleTestCase):
    """Which values each vaccine field can hold. The two sets overlap without containing each other:
    `nOPV2 & bOPV` is a scope vaccine only, `IPV` a single vaccine only."""

    def test_scope_vaccines(self):
        self.assertEqual([v.MOPV2, v.NOPV2, v.BOPV, v.NOPV2_BOPV], scope_vaccines())

    def test_single_vaccines(self):
        self.assertEqual([v.MOPV2, v.NOPV2, v.BOPV, v.IPV], single_vaccines())

    def test_in_scopes(self):
        """IPV is a VRF vaccine type only: no scope, stock or country plan can hold it yet."""
        expected_out_of_scopes = [v.IPV]
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(vaccine not in expected_out_of_scopes, vaccine.in_scopes)

    def test_a_combination_is_a_scope_vaccine_and_not_a_single_one(self):
        self.assertIn(v.NOPV2_BOPV, scope_vaccines())
        self.assertNotIn(v.NOPV2_BOPV, single_vaccines())


class VaccineChoicesTestCase(SimpleTestCase):
    """The field choices are derived from the Vaccine objects. They are written out literally here
    because the migrations embed them: a change in this test is a migration."""

    def test_the_scope_choices_are_unchanged(self):
        """`CampaignScope`, `RoundScope`, `SubActivityScope`, `VaccineStock.vaccine` and
        `CountryPlan.vaccine` use these choices."""
        expected_choices = [
            ("mOPV2", "mOPV2"),
            ("nOPV2", "nOPV2"),
            ("bOPV", "bOPV"),
            ("nOPV2 & bOPV", "nOPV2 & bOPV"),
        ]
        self.assertEqual(expected_choices, [(value, str(label)) for value, label in VACCINES])

    def test_the_single_vaccine_choices_are_unchanged(self):
        """`VaccineRequestForm.vaccine_type` uses these choices."""
        expected_choices = [("mOPV2", "mOPV2"), ("nOPV2", "nOPV2"), ("bOPV", "bOPV"), ("IPV", "IPV")]
        self.assertEqual(expected_choices, [(value, str(label)) for value, label in INDIVIDUAL_VACCINES])

    def test_choice_values_are_plain_strings(self):
        """What goes into migrations and payloads is the raw string, not the Vaccine."""
        for value, _label in VACCINES + INDIVIDUAL_VACCINES:
            with self.subTest(value=value):
                self.assertIs(str, type(value))
