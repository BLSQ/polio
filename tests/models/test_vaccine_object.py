from django.test import TestCase

from plugins.polio.vaccines import (
    BOPV,
    FIPV,
    IPV,
    MOPV2,
    NOPV2,
    SCOPE_FIPV_NOPV2,
    SCOPE_VACCINES,
    SUPPLY_CHAIN_VACCINE_ALIASES,
    VACCINE_CHOICES,
    VACCINES,
    ScopeVaccine,
    get_scope_vaccine,
    parse_scope_vaccine,
)


class VaccineObjectModelTestCase(TestCase):
    """Vaccine values are declared from their parts, and the stored string is derived from them."""

    def test_the_stored_values_are_unchanged(self):
        """Migrations embed these literals, so a change here is a schema change."""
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
        self.assertEqual(expected_values, [value for value, _label in VACCINES])

    def test_a_vaccine_is_stocked_as_itself(self):
        for vaccine in [MOPV2, NOPV2, BOPV, IPV]:
            with self.subTest(vaccine=vaccine.name):
                self.assertIs(vaccine, vaccine.stock_vaccine)

    def test_fipv_is_stocked_as_ipv(self):
        """fIPV has no stock and no VRF type of its own, so Supply Chain holds it as IPV."""
        self.assertIs(IPV, FIPV.stock_vaccine)
        self.assertIsNot(IPV, FIPV)

    def test_the_stored_value_is_derived_from_the_components(self):
        self.assertEqual("fIPV & nOPV2", ScopeVaccine((FIPV, NOPV2)).value)
        self.assertEqual("IPV", ScopeVaccine((IPV,)).value)
        self.assertEqual("", ScopeVaccine().value)

    def test_every_declared_choice_spells_out_its_own_components(self):
        for scope_vaccine, _label in VACCINE_CHOICES:
            with self.subTest(vaccine=scope_vaccine.value):
                self.assertEqual(" & ".join(v.name for v in scope_vaccine.vaccines), scope_vaccine.value)

    def test_a_known_value_is_never_split(self):
        """The registry hands back the object declared from its parts, not a parsed copy of it."""
        self.assertIs(SCOPE_FIPV_NOPV2, SCOPE_VACCINES["fIPV & nOPV2"])
        self.assertIs(SCOPE_FIPV_NOPV2, get_scope_vaccine("fIPV & nOPV2"))

    def test_stock_vaccines_deduplicate_once_fipv_reads_as_ipv(self):
        self.assertEqual((IPV,), ScopeVaccine((IPV, FIPV)).stock_vaccines)
        self.assertEqual((IPV, BOPV), ScopeVaccine((FIPV, BOPV)).stock_vaccines)

    def test_the_supply_chain_aliases_are_derived_from_the_vaccines(self):
        """The fIPV to IPV rule is declared once, on the vaccine, and the mapping is read off it."""
        self.assertEqual({"fIPV": "IPV"}, SUPPLY_CHAIN_VACCINE_ALIASES)

    def test_only_an_unknown_value_is_split(self):
        received_scope = parse_scope_vaccine("mOPV2 & bOPV")
        self.assertNotIn("mOPV2 & bOPV", SCOPE_VACCINES)
        self.assertEqual((MOPV2, BOPV), received_scope.vaccines)

    def test_an_unknown_token_still_becomes_a_vaccine(self):
        """A legacy row must not raise, even when its parts are nothing the module knows."""
        received_scope = parse_scope_vaccine("XYZ & bOPV")
        self.assertEqual(("XYZ", "bOPV"), received_scope.tokens)
        self.assertEqual(("XYZ", "bOPV"), received_scope.supply_chain_vaccines)
