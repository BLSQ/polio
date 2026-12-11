from django.test import SimpleTestCase

from plugins.polio.vaccines import vaccines as v
from plugins.polio.vaccines.utils import (
    DOSES_PER_VIAL_CONFIG_SLUG,
    individual_vaccines,
    single_vaccine_values,
)


class IndividualVaccinesTestCase(SimpleTestCase):
    """The single vaccines given by stored scope values. Strict: an unknown value raises."""

    def test_singles_of_each_value(self):
        for vaccine in v.ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                expected = sorted(vaccine.singles, key=v.ALL_VACCINES.index)
                self.assertEqual(expected, individual_vaccines([vaccine.value]))

    def test_the_stored_values_give_the_same_single_vaccines_as_before(self):
        """What `Campaign.split_combined_vaccines` did, for every value a scope can hold."""
        expected_singles = {
            "mOPV2": [v.MOPV2],
            "nOPV2": [v.NOPV2],
            "bOPV": [v.BOPV],
            "nOPV2 & bOPV": [v.NOPV2, v.BOPV],
        }
        self.assertEqual(sorted(expected_singles), sorted(vaccine.value for vaccine in v.scope_vaccines()))
        for value, expected in expected_singles.items():
            with self.subTest(value=value):
                self.assertEqual(expected, individual_vaccines([value]))

    def test_several_values_without_duplicates_in_all_vaccines_order(self):
        received = individual_vaccines(["nOPV2 & bOPV", "mOPV2", "nOPV2"])
        self.assertEqual([v.MOPV2, v.NOPV2, v.BOPV], received)

    def test_blank_values_are_skipped(self):
        """Scope `vaccine` fields are `blank=True`, and 54 production campaign scopes are blank."""
        self.assertEqual([v.BOPV], individual_vaccines(["", None, "bOPV", ""]))
        self.assertEqual([], individual_vaccines(["", None]))
        self.assertEqual([], individual_vaccines([]))

    def test_an_unknown_value_raises(self):
        for value in ["XYZ", "mOPV2 & bOPV", "nOPV2&bOPV", "&", "nopv2", "fIPV"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                individual_vaccines(["bOPV", value])

    def test_accepts_any_iterable(self):
        self.assertEqual([v.MOPV2, v.NOPV2], individual_vaccines(value for value in ["nOPV2", "mOPV2"]))
        self.assertEqual([v.NOPV2, v.BOPV], individual_vaccines({"nOPV2 & bOPV"}))


class SingleVaccineValuesTestCase(SimpleTestCase):
    """`individual_vaccines` as sorted strings: what the model properties return."""

    def test_values_are_sorted_strings(self):
        received = single_vaccine_values(["nOPV2 & bOPV", "mOPV2"])
        self.assertEqual(["bOPV", "mOPV2", "nOPV2"], received)
        for value in received:
            with self.subTest(value=value):
                self.assertIs(str, type(value))

    def test_each_stored_value(self):
        expected_values = {
            "mOPV2": ["mOPV2"],
            "nOPV2": ["nOPV2"],
            "bOPV": ["bOPV"],
            "nOPV2 & bOPV": ["bOPV", "nOPV2"],
        }
        for value, expected in expected_values.items():
            with self.subTest(value=value):
                self.assertEqual(expected, single_vaccine_values([value]))

    def test_a_value_and_its_components_give_one_entry_each(self):
        self.assertEqual(["bOPV", "nOPV2"], single_vaccine_values(["nOPV2 & bOPV", "nOPV2", "bOPV"]))

    def test_blank_values_are_skipped(self):
        self.assertEqual([], single_vaccine_values(["", None]))

    def test_an_unknown_value_raises(self):
        with self.assertRaises(ValueError):
            single_vaccine_values(["XYZ"])


class DosesPerVialConfigSlugTestCase(SimpleTestCase):
    """The slug of the `Config` row holding the presentations per vaccine. It is data, not code:
    renaming it here would stop the stock pages finding the existing row."""

    def test_the_slug_is_unchanged(self):
        self.assertEqual("vaccine_doses_per_vial", DOSES_PER_VIAL_CONFIG_SLUG)
