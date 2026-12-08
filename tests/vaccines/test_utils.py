from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from plugins.polio.vaccines import vaccines as v
from plugins.polio.vaccines.utils import (
    as_vaccine,
    component_values,
    individual_vaccines,
    invalid_vaccines_for_virus,
    normalize_vaccine_for_supply_chain,
    scope_vaccines_for_individual_vaccine,
    stock_vaccines_of,
    supply_chain_vaccines_for_scope_vaccine,
    validate_scope_vaccines,
)
from plugins.polio.vaccines.vaccines import all_stock_vaccines, scope_vaccines_for


EXPECTED_STOCK_VACCINES = {
    v.MOPV2: (v.MOPV2,),
    v.NOPV2: (v.NOPV2,),
    v.BOPV: (v.BOPV,),
    v.NOPV2_BOPV: (v.NOPV2, v.BOPV),
    v.IPV: (v.IPV,),
    v.FIPV: (v.IPV,),
    v.IPV_BOPV: (v.IPV, v.BOPV),
    v.FIPV_BOPV: (v.IPV, v.BOPV),
    v.IPV_NOPV2: (v.IPV, v.NOPV2),
    v.FIPV_NOPV2: (v.IPV, v.NOPV2),
    v.IPV_NOPV2_BOPV: (v.IPV, v.NOPV2, v.BOPV),
    v.FIPV_NOPV2_BOPV: (v.IPV, v.NOPV2, v.BOPV),
}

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


class IndividualVaccinesTestCase(SimpleTestCase):
    """The single vaccines given by stored scope values, fIPV kept as fIPV. Strict: an unknown value raises."""

    def test_singles_of_each_value(self):
        for vaccine in v.ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                expected = sorted(vaccine.singles, key=v.ALL_VACCINES.index)
                self.assertEqual(expected, individual_vaccines([vaccine.value]))

    def test_several_values_without_duplicates_in_all_vaccines_order(self):
        received = individual_vaccines(["fIPV & nOPV2", "IPV", "nOPV2 & bOPV", "nOPV2"])
        self.assertEqual([v.NOPV2, v.BOPV, v.IPV, v.FIPV], received)

    def test_legacy_values_are_unchanged(self):
        """The 4 values stored before IPV give the same single vaccines as before (BL-20)."""
        expected_singles = {
            "mOPV2": [v.MOPV2],
            "nOPV2": [v.NOPV2],
            "bOPV": [v.BOPV],
            "nOPV2 & bOPV": [v.NOPV2, v.BOPV],
        }
        for value, expected in expected_singles.items():
            with self.subTest(value=value):
                self.assertEqual(expected, individual_vaccines([value]))

    def test_fipv_is_not_read_as_ipv(self):
        self.assertEqual([v.BOPV, v.FIPV], individual_vaccines(["fIPV & bOPV"]))

    def test_blank_values_are_skipped(self):
        self.assertEqual([v.BOPV], individual_vaccines(["", None, "bOPV", ""]))
        self.assertEqual([], individual_vaccines(["", None]))
        self.assertEqual([], individual_vaccines([]))

    def test_an_unknown_value_raises(self):
        for value in ["XYZ", "mOPV2 & bOPV", "nOPV2&bOPV", "&", "ipv"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                individual_vaccines(["bOPV", value])

    def test_accepts_any_iterable(self):
        self.assertEqual([v.MOPV2, v.NOPV2], individual_vaccines(value for value in ["nOPV2", "mOPV2"]))
        self.assertEqual([v.NOPV2, v.BOPV], individual_vaccines({"nOPV2 & bOPV"}))


class StockVaccinesOfTestCase(SimpleTestCase):
    """The stock vaccines of stored scope values: fIPV counted as IPV, never a combination. Strict."""

    def test_stocks_of_each_value(self):
        for vaccine, expected_stock_vaccines in EXPECTED_STOCK_VACCINES.items():
            with self.subTest(vaccine=vaccine.value):
                received = stock_vaccines_of([vaccine.value])
                self.assertEqual(sorted(expected_stock_vaccines, key=v.ALL_VACCINES.index), received)

    def test_several_values_without_duplicates_in_all_vaccines_order(self):
        received = stock_vaccines_of(["fIPV & nOPV2", "IPV", "nOPV2 & bOPV", "mOPV2"])
        self.assertEqual([v.MOPV2, v.NOPV2, v.BOPV, v.IPV], received)

    def test_only_vaccines_with_their_own_stock(self):
        received = stock_vaccines_of(vaccine.value for vaccine in v.ALL_VACCINES)
        self.assertEqual(all_stock_vaccines(), received)

    def test_blank_values_are_skipped(self):
        self.assertEqual([v.IPV], stock_vaccines_of(["", None, "fIPV"]))
        self.assertEqual([], stock_vaccines_of(["", None]))
        self.assertEqual([], stock_vaccines_of([]))

    def test_an_unknown_value_raises(self):
        for value in ["XYZ", "mOPV2 & bOPV", "nOPV2&bOPV", "&", "ipv"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                stock_vaccines_of(["bOPV", value])


class LenientStoredValueHelpersTestCase(SimpleTestCase):
    """The helpers over stored strings. They accept values outside ALL_VACCINES (legacy or free-form
    rows) without raising, until parsing becomes strict."""

    def test_as_vaccine(self):
        self.assertIs(v.FIPV_NOPV2, as_vaccine("fIPV & nOPV2"))
        self.assertIs(v.IPV, as_vaccine(v.IPV))
        self.assertEqual("XYZ", as_vaccine("XYZ"))

    def test_component_values(self):
        expected_components = {
            "IPV": ("IPV",),
            "fIPV & nOPV2": ("fIPV", "nOPV2"),
            "nOPV2 & bOPV": ("nOPV2", "bOPV"),
            # Unknown values are split on the separator.
            "mOPV2 & bOPV": ("mOPV2", "bOPV"),
            "XYZ & bOPV": ("XYZ", "bOPV"),
        }
        for value, expected in expected_components.items():
            with self.subTest(value=value):
                received = component_values(value)
                self.assertEqual(expected, received)
                for component in received:
                    self.assertIs(str, type(component))

    def test_component_values_of_empty_and_malformed_values(self):
        for value in [None, "", "   ", "&", " & "]:
            with self.subTest(value=value):
                self.assertEqual((), component_values(value))

    def test_normalize_vaccine_for_supply_chain(self):
        expected_normalizations = {
            "mOPV2": "mOPV2",
            "nOPV2": "nOPV2",
            "bOPV": "bOPV",
            "IPV": "IPV",
            "fIPV": "IPV",
            # Combinations and unknown values come back unchanged.
            "nOPV2 & bOPV": "nOPV2 & bOPV",
            "fIPV & nOPV2": "fIPV & nOPV2",
            "XYZ": "XYZ",
        }
        for value, expected in expected_normalizations.items():
            with self.subTest(value=value):
                self.assertEqual(expected, normalize_vaccine_for_supply_chain(value))
                self.assertIs(str, type(normalize_vaccine_for_supply_chain(value)))

    def test_normalize_accepts_a_vaccine(self):
        self.assertEqual("IPV", normalize_vaccine_for_supply_chain(v.FIPV))
        self.assertEqual("fIPV & nOPV2", normalize_vaccine_for_supply_chain(v.FIPV_NOPV2))

    def test_scope_vaccines_for_individual_vaccine(self):
        for stock_vaccine in all_stock_vaccines():
            with self.subTest(vaccine=stock_vaccine.value):
                expected = [vaccine.value for vaccine in scope_vaccines_for(stock_vaccine)]
                self.assertEqual(expected, scope_vaccines_for_individual_vaccine(stock_vaccine.value))
                self.assertEqual(expected, scope_vaccines_for_individual_vaccine(stock_vaccine))

    def test_scope_vaccines_for_individual_vaccine_is_empty_without_a_stock(self):
        for value in ["fIPV", "nOPV2 & bOPV", "XYZ", ""]:
            with self.subTest(value=value):
                self.assertEqual([], scope_vaccines_for_individual_vaccine(value))

    def test_supply_chain_vaccines_for_scope_vaccine(self):
        for vaccine, expected_stock_vaccines in EXPECTED_STOCK_VACCINES.items():
            with self.subTest(vaccine=vaccine.value):
                expected = sorted(stock_vaccine.value for stock_vaccine in expected_stock_vaccines)
                self.assertEqual(expected, supply_chain_vaccines_for_scope_vaccine(vaccine.value))

    def test_supply_chain_vaccines_for_unknown_values(self):
        self.assertEqual(["bOPV", "mOPV2"], supply_chain_vaccines_for_scope_vaccine("mOPV2 & bOPV"))
        self.assertEqual(["XYZ", "bOPV"], supply_chain_vaccines_for_scope_vaccine("XYZ & bOPV"))
        self.assertEqual(["IPV"], supply_chain_vaccines_for_scope_vaccine("IPV & fIPV"))

    def test_supply_chain_vaccines_for_empty_and_malformed_values(self):
        for value in [None, "", "   ", "&", " & "]:
            with self.subTest(value=value):
                self.assertEqual([], supply_chain_vaccines_for_scope_vaccine(value))


class InvalidVaccinesForVirusTestCase(SimpleTestCase):
    """The string-based check the serializers use until they switch to `validate_scope_vaccines` (item 4b)."""

    def test_invalid_vaccines_for_virus_is_unchanged(self):
        self.assertEqual(["bOPV", "mOPV2"], invalid_vaccines_for_virus("cVDPV2", {"mOPV2", "nOPV2", "bOPV"}))
        self.assertEqual(["XYZ"], invalid_vaccines_for_virus("cVDPV2", {"XYZ", "nOPV2"}))
        for virus in [None, "", "PV2", "XYZ"]:
            with self.subTest(virus=virus):
                self.assertEqual([], invalid_vaccines_for_virus(virus, {"mOPV2", "bOPV"}))


class ValidateScopeVaccinesTestCase(SimpleTestCase):
    """The check both campaign and sub-activity serializers will share (item 4b)."""

    def test_allowed_values_pass(self):
        validate_scope_vaccines("cVDPV2", ["nOPV2", "fIPV & nOPV2", "IPV"])
        validate_scope_vaccines("PV1 & cVDPV2", EVERYTHING_BUT_MOPV2)

    def test_a_value_the_virus_does_not_allow_raises_the_serializer_message(self):
        """Same message as the serializers build today: invalid values sorted, allowed values in matrix order."""
        with self.assertRaises(ValidationError) as context:
            validate_scope_vaccines("cVDPV2", ["nOPV2", "mOPV2", "bOPV", "mOPV2"])
        self.assertEqual(
            [
                "Vaccine(s) bOPV, mOPV2 cannot be used for virus cVDPV2. "
                "Allowed: nOPV2, IPV, fIPV, IPV & nOPV2, fIPV & nOPV2"
            ],
            context.exception.messages,
        )

    def test_an_unknown_value_is_invalid(self):
        with self.assertRaises(ValidationError) as context:
            validate_scope_vaccines("PV1", ["bOPV", "XYZ"])
        self.assertIn("Vaccine(s) XYZ cannot be used for virus PV1.", context.exception.messages[0])

    def test_blank_values_are_skipped(self):
        validate_scope_vaccines("PV1", ["", None, "bOPV"])

    def test_no_restriction_without_a_restricted_virus(self):
        for virus in [None, "", "PV2", "XYZ"]:
            with self.subTest(virus=virus):
                validate_scope_vaccines(virus, ["mOPV2", "XYZ"])

    def test_no_new_values(self):
        validate_scope_vaccines("cVDPV2", [])
