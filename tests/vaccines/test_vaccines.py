from dataclasses import FrozenInstanceError

from django.test import SimpleTestCase

from plugins.polio.vaccines import vaccines as v
from plugins.polio.vaccines.vaccines import (
    ALL_VACCINES,
    INDIVIDUAL_VACCINES,
    SUPPLY_CHAIN_VACCINE_ALIASES,
    VACCINES,
    Vaccine,
    get_vaccine,
    single_vaccines,
    using_stock_of,
    with_own_stock,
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

EXPECTED_SUPPLIED_BY = {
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


def uses_stock_the_old_way(value, stock_vaccine):
    """The token matching as it was written before the Vaccine objects: split, strip, fIPV read as IPV."""
    tokens = {token.strip() for token in value.split("&")}
    return stock_vaccine in {"IPV" if token == "fIPV" else token for token in tokens}


class VaccineValuesTestCase(SimpleTestCase):
    """A Vaccine holds its stored string in `value`, and `get_vaccine()` parses a stored string back."""

    def test_the_stored_values_and_their_order_are_unchanged(self):
        """Migrations embed these literals in this order, and existing rows hold them."""
        expected_values = [
            "mOPV2",
            "nOPV2",
            "bOPV",
            "nOPV2 & bOPV",
            "IPV",
            "fIPV",
            "IPV & bOPV",
            "fIPV & bOPV",
            "IPV & nOPV2",
            "fIPV & nOPV2",
            "IPV & nOPV2 & bOPV",
            "fIPV & nOPV2 & bOPV",
        ]
        self.assertEqual(expected_values, [vaccine.value for vaccine in ALL_VACCINES])

    def test_a_vaccine_is_not_its_stored_string(self):
        """The boundary is explicit: `.value` to store or send, `get_vaccine()` to read."""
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


class VaccineDeclarationTestCase(SimpleTestCase):
    """A Vaccine can't be declared in a way that contradicts its value or the stock rules."""

    def test_a_combination_value_must_spell_out_its_components(self):
        with self.assertRaises(ValueError):
            Vaccine(value="bOPV & nOPV2", label="bOPV & nOPV2", components=(v.NOPV2, v.BOPV))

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
    """Which stocks a value draws on. Only single vaccines are stocked, and fIPV is administered
    from IPV vials."""

    def test_stocked_as(self):
        expected_stocked_as = {v.FIPV: v.IPV}
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(expected_stocked_as.get(vaccine), vaccine.stocked_as)

    def test_supplied_by(self):
        for vaccine, expected_supplied_by in EXPECTED_SUPPLIED_BY.items():
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(expected_supplied_by, vaccine.supplied_by)

    def test_supplied_by_is_only_vaccines_with_their_own_stock(self):
        """No combination and no fIPV in stocks or the supply chain."""
        for vaccine in ALL_VACCINES:
            for stock_vaccine in vaccine.supplied_by:
                with self.subTest(vaccine=vaccine.value, stock_vaccine=stock_vaccine.value):
                    self.assertFalse(stock_vaccine.is_combination)
                    self.assertNotEqual(v.FIPV, stock_vaccine)
                    self.assertTrue(stock_vaccine.has_own_stock)

    def test_has_own_stock(self):
        expected_with_own_stock = [v.MOPV2, v.NOPV2, v.BOPV, v.IPV]
        for vaccine in ALL_VACCINES:
            with self.subTest(vaccine=vaccine.value):
                self.assertEqual(vaccine in expected_with_own_stock, vaccine.has_own_stock)
        self.assertEqual(expected_with_own_stock, with_own_stock())

    def test_using_stock_of(self):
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
                self.assertEqual(expected, using_stock_of(vaccine))

    def test_using_stock_of_a_combination_is_empty(self):
        """Only single vaccines have stocks: a combination is never one of the stocks a value draws on."""
        for vaccine in ALL_VACCINES:
            if vaccine.is_combination:
                with self.subTest(vaccine=vaccine.value):
                    self.assertEqual([], using_stock_of(vaccine))

    def test_uses_stock_of_matches_the_previous_implementation(self):
        """Parity check against the string-based matching it replaces."""
        for vaccine in ALL_VACCINES:
            for stock_vaccine in with_own_stock():
                with self.subTest(vaccine=vaccine.value, stock_vaccine=stock_vaccine.value):
                    self.assertEqual(
                        uses_stock_the_old_way(vaccine.value, stock_vaccine.value),
                        vaccine.uses_stock_of(stock_vaccine),
                    )

    def test_an_ipv_value_never_draws_on_an_fipv_stock(self):
        """IPV is a substring of fIPV: matching must be token based, and only fIPV maps to IPV."""
        self.assertTrue(v.FIPV.uses_stock_of(v.IPV))
        self.assertFalse(v.IPV.uses_stock_of(v.FIPV))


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
