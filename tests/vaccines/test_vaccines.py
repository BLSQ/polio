from dataclasses import FrozenInstanceError

from django.test import SimpleTestCase

from plugins.polio.vaccines import vaccines as v
from plugins.polio.vaccines.vaccines import (
    ALL_VACCINES,
    INDIVIDUAL_VACCINES,
    SUPPLY_CHAIN_VACCINE_ALIASES,
    VACCINES,
    Vaccine,
    all_stock_vaccines,
    find_vaccine,
    get_vaccine,
    scope_vaccines_for,
    scope_vaccines_for_all,
    single_vaccines,
)


EXPECTED_SINGLES = {
    v.MOPV2: (v.MOPV2,),
    v.NOPV2: (v.NOPV2,),
    v.BOPV: (v.BOPV,),
    v.NOPV2_BOPV: (v.NOPV2, v.BOPV),
    v.IPV: (v.IPV,),
    v.FIPV: (v.FIPV,),
    v.IPV_BOPV: (v.IPV, v.BOPV),
    v.FIPV_BOPV: (v.FIPV, v.BOPV),
    v.IPV_NOPV2: (v.IPV, v.NOPV2),
    v.FIPV_NOPV2: (v.FIPV, v.NOPV2),
    v.IPV_NOPV2_BOPV: (v.IPV, v.NOPV2, v.BOPV),
    v.FIPV_NOPV2_BOPV: (v.FIPV, v.NOPV2, v.BOPV),
}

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


class VaccineValuesTestCase(SimpleTestCase):
    """A Vaccine holds its stored string in `value`, and `get_vaccine()` parses a stored string back."""

    def test_a_vaccine_is_not_its_stored_string(self):
        self.assertNotIsInstance(v.IPV, str)
        self.assertNotEqual("IPV", v.IPV)
        self.assertNotIn("IPV", ALL_VACCINES)

    def test_a_stored_string_parses_to_its_vaccine(self):
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertIs(vaccine, get_vaccine(vaccine.value))

    def test_parsing_an_unknown_string_raises(self):
        """Only the declared spelling parses: no case folding, no reordering of a combination."""
        for value in ["XYZ", "", "ipv", "mOPV2 & bOPV", "bOPV & nOPV2", "nOPV2&bOPV"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                get_vaccine(value)

    def test_the_labels_are_the_stored_values(self):
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(vaccine.value, str(vaccine.label))

    def test_vaccines_are_equal_by_value(self):
        """Equality and hashing use the value only, so a Vaccine works as a dict key or in a set."""
        self.assertEqual(v.IPV, Vaccine(value="IPV", label="another label"))
        self.assertEqual(len(ALL_VACCINES), len(set(ALL_VACCINES)))

    def test_a_vaccine_is_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            v.IPV.value = "fIPV"


class FindVaccineTestCase(SimpleTestCase):
    """`find_vaccine` is `get_vaccine` for inputs that may be unknown (API parameters): None instead of raising."""

    def test_a_stored_string_finds_its_vaccine(self):
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertIs(vaccine, find_vaccine(vaccine.value))

    def test_an_unknown_or_blank_string_finds_nothing(self):
        for value in ["XYZ", "", None, "ipv", "bOPV & nOPV2", "nOPV2&bOPV"]:
            with self.subTest(value=value):
                self.assertIsNone(find_vaccine(value))


class VaccineDeclarationTestCase(SimpleTestCase):
    """A Vaccine can't be declared in a way that contradicts its value or the stock rules."""

    def test_a_combination_has_at_least_two_vaccines(self):
        with self.assertRaises(ValueError):
            Vaccine(value="IPV", label="IPV", components=(v.IPV,))

    def test_a_combination_is_made_of_single_vaccines(self):
        with self.assertRaises(ValueError):
            Vaccine(
                value="nOPV2 & bOPV & IPV",
                label="nOPV2 & bOPV & IPV",
                components=(v.NOPV2_BOPV, v.IPV),
            )

    def test_a_combination_order_must_match_value(self):
        with self.assertRaises(ValueError):
            Vaccine(value="bOPV & nOPV2", label="bOPV & nOPV2", components=(v.NOPV2, v.BOPV))

    def test_a_combination_is_not_stocked(self):
        with self.assertRaises(ValueError):
            Vaccine(value="IPV & bOPV", label="IPV & bOPV", components=(v.IPV, v.BOPV), stocked_as=v.IPV)

    def test_a_vaccine_is_stocked_as_a_vaccine_with_its_own_stock(self):
        for stock in [v.FIPV, v.IPV_BOPV]:
            with self.subTest(stock=stock.value), self.assertRaises(ValueError):
                Vaccine(value="xIPV", label="xIPV", stocked_as=stock)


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
        expected_singles = [v.MOPV2, v.NOPV2, v.BOPV, v.IPV, v.FIPV]
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(vaccine not in expected_singles, vaccine.is_combination)

    def test_single_vaccines(self):
        self.assertEqual([v.MOPV2, v.NOPV2, v.BOPV, v.IPV, v.FIPV], single_vaccines())


class VaccineStockTestCase(SimpleTestCase):
    """The stock vaccines of each value. Only single vaccines are stocked, and fIPV is administered
    from IPV vials."""

    def test_stocked_as(self):
        expected_stocked_as = {v.FIPV: v.IPV}
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(expected_stocked_as.get(vaccine), vaccine.stocked_as)

    def test_stock_vaccines(self):
        for vaccine, expected_stock_vaccines in EXPECTED_STOCK_VACCINES.items():
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(expected_stock_vaccines, vaccine.stock_vaccines)

    def test_stock_vaccines_have_their_own_stock(self):
        """No combination and no fIPV in stocks or the supply chain."""
        for vaccine in ALL_VACCINES:
            for stock_vaccine in vaccine.stock_vaccines:
                with self.subTest(vaccine=vaccine.value, stock_vaccine=stock_vaccine.value):
                    self.assertFalse(stock_vaccine.is_combination)
                    self.assertNotEqual(v.FIPV, stock_vaccine)
                    self.assertTrue(stock_vaccine.has_own_stock)

    def test_has_own_stock(self):
        expected_all_stock_vaccines = [v.MOPV2, v.NOPV2, v.BOPV, v.IPV]
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(vaccine in expected_all_stock_vaccines, vaccine.has_own_stock)
        self.assertEqual(expected_all_stock_vaccines, all_stock_vaccines())

    def test_scope_vaccines_for(self):
        expected_values = {
            v.MOPV2: [v.MOPV2],
            v.NOPV2: [v.NOPV2, v.NOPV2_BOPV, v.IPV_NOPV2, v.FIPV_NOPV2, v.IPV_NOPV2_BOPV, v.FIPV_NOPV2_BOPV],
            v.BOPV: [v.BOPV, v.NOPV2_BOPV, v.IPV_BOPV, v.FIPV_BOPV, v.IPV_NOPV2_BOPV, v.FIPV_NOPV2_BOPV],
            v.IPV: [
                v.IPV,
                v.FIPV,
                v.IPV_BOPV,
                v.FIPV_BOPV,
                v.IPV_NOPV2,
                v.FIPV_NOPV2,
                v.IPV_NOPV2_BOPV,
                v.FIPV_NOPV2_BOPV,
            ],
            v.FIPV: [],
        }
        for vaccine, expected in expected_values.items():
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(expected, scope_vaccines_for(vaccine))

    def test_scope_vaccines_for_a_combination_is_empty(self):
        """Only single vaccines have stocks: a combination is never a stock vaccine."""
        for vaccine in ALL_VACCINES:
            if vaccine.is_combination:
                with self.subTest(vaccine=vaccine.value):
                    self.assertEqual([], scope_vaccines_for(vaccine))

    def test_fipv_is_never_a_stock_vaccine_of_ipv(self):
        """IPV is a substring of fIPV: matching must be token based, and only fIPV maps to IPV."""
        self.assertIn(v.IPV, v.FIPV.stock_vaccines)
        self.assertNotIn(v.FIPV, v.IPV.stock_vaccines)


class VaccineChoicesTestCase(SimpleTestCase):
    """The field choices are derived from the Vaccine objects and must not change: migrations embed them."""

    def test_scope_choices_are_every_value(self):
        self.assertEqual([(vaccine.value, vaccine.label) for vaccine in ALL_VACCINES], VACCINES)

    def test_stock_choices_are_unchanged(self):
        """`VaccineStock.vaccine` and `VaccineRequestForm.vaccine_type` use these choices."""
        expected_choices = [("mOPV2", "mOPV2"), ("nOPV2", "nOPV2"), ("bOPV", "bOPV"), ("IPV", "IPV")]
        received_choices = [(value, str(label)) for value, label in INDIVIDUAL_VACCINES]
        self.assertEqual(expected_choices, received_choices)

    def test_choice_values_are_plain_strings(self):
        """What goes into migrations and payloads is the raw string, not the Vaccine."""
        for value, _label in VACCINES + INDIVIDUAL_VACCINES:
            with self.subTest(value=value):
                self.assertIs(str, type(value))

    def test_the_supply_chain_aliases_are_derived_from_the_vaccines(self):
        self.assertEqual({"fIPV": "IPV"}, SUPPLY_CHAIN_VACCINE_ALIASES)


class ScopeVaccinesForAllTestCase(SimpleTestCase):
    """The scope vaccines administered from every one of the given stock vaccines: what a
    combination filter matches."""

    def test_one_stock_matches_scope_vaccines_for(self):
        for stock in all_stock_vaccines():
            with self.subTest(stock=stock.value):
                self.assertEqual(scope_vaccines_for(stock), scope_vaccines_for_all([stock]))

    def test_several_stocks(self):
        expected_values = {
            (v.IPV, v.NOPV2): [v.IPV_NOPV2, v.FIPV_NOPV2, v.IPV_NOPV2_BOPV, v.FIPV_NOPV2_BOPV],
            (v.NOPV2, v.BOPV): [v.NOPV2_BOPV, v.IPV_NOPV2_BOPV, v.FIPV_NOPV2_BOPV],
            (v.IPV, v.NOPV2, v.BOPV): [v.IPV_NOPV2_BOPV, v.FIPV_NOPV2_BOPV],
            (v.MOPV2, v.BOPV): [],
        }
        for stocks, expected in expected_values.items():
            with self.subTest(stocks=[stock.value for stock in stocks]):
                self.assertEqual(expected, scope_vaccines_for_all(stocks))

    def test_the_stocks_of_a_value_match_that_value(self):
        """A filter on a value's own stock vaccines always finds that value."""
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertIn(vaccine, scope_vaccines_for_all(vaccine.stock_vaccines))

    def test_order_and_duplicates_of_the_stocks_dont_matter(self):
        self.assertEqual(scope_vaccines_for_all([v.IPV, v.NOPV2]), scope_vaccines_for_all([v.NOPV2, v.IPV, v.NOPV2]))

    def test_no_stock_matches_nothing(self):
        self.assertEqual([], scope_vaccines_for_all([]))

    def test_a_vaccine_without_own_stock_matches_nothing(self):
        """fIPV and combinations are not stock vaccines."""
        for stocks in [[v.FIPV], [v.IPV, v.FIPV], [v.NOPV2_BOPV]]:
            with self.subTest(stocks=[stock.value for stock in stocks]):
                self.assertEqual([], scope_vaccines_for_all(stocks))
