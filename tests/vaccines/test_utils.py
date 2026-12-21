from django.test import SimpleTestCase

from plugins.polio.models.vaccines import vaccines as v
from plugins.polio.models.vaccines.utils import single_vaccine_values


class SingleVaccineValuesTestCase(SimpleTestCase):
    """The single vaccines given by stored scope values, as the sorted strings the model properties
    return. Strict: an unknown value raises."""

    def test_values_are_sorted_strings(self):
        received = single_vaccine_values(["nOPV2 & bOPV", "mOPV2"])

        self.assertEqual(["bOPV", "mOPV2", "nOPV2"], received)
        for value in received:
            with self.subTest(value=value):
                self.assertIs(str, type(value))

    def test_singles_of_each_value(self):
        for vaccine in v.ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                expected = sorted(single.value for single in vaccine.singles)
                self.assertEqual(expected, single_vaccine_values([vaccine.value]))

    def test_the_stored_values_give_the_same_single_vaccines_as_before(self):
        """What `Campaign.split_combined_vaccines` did, for every value a scope can hold."""
        expected_values = {
            "mOPV2": ["mOPV2"],
            "nOPV2": ["nOPV2"],
            "bOPV": ["bOPV"],
            "nOPV2 & bOPV": ["bOPV", "nOPV2"],
        }
        self.assertEqual(sorted(expected_values), sorted(vaccine.value for vaccine in v.scope_vaccines()))
        for value, expected in expected_values.items():
            with self.subTest(value=value):
                self.assertEqual(expected, single_vaccine_values([value]))

    def test_a_value_and_its_components_give_one_entry_each(self):
        self.assertEqual(["bOPV", "nOPV2"], single_vaccine_values(["nOPV2 & bOPV", "nOPV2", "bOPV"]))

    def test_blank_values_are_skipped(self):
        """Scope `vaccine` fields are `blank=True`, and 54 production campaign scopes are blank."""
        self.assertEqual(["bOPV"], single_vaccine_values(["", None, "bOPV", ""]))
        self.assertEqual([], single_vaccine_values(["", None]))
        self.assertEqual([], single_vaccine_values([]))

    def test_an_unknown_value_raises(self):
        for value in ["XYZ", "mOPV2 & bOPV", "nOPV2&bOPV", "&", "nopv2", "fIPV"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                single_vaccine_values(["bOPV", value])

    def test_accepts_any_iterable(self):
        self.assertEqual(["mOPV2", "nOPV2"], single_vaccine_values(value for value in ["nOPV2", "mOPV2"]))
        self.assertEqual(["bOPV", "nOPV2"], single_vaccine_values({"nOPV2 & bOPV"}))
