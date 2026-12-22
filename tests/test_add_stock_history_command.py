from django.core.management import call_command

from iaso import models as m
from iaso.models import Account
from iaso.test import TestCase
from plugins.polio import models as pm
from plugins.polio.tests.api.test import PolioTestCaseMixin


class AddStockHistoryCommandTestCase(TestCase, PolioTestCaseMixin):
    """`manage.py add_stock_history` archives the stock of the rounds that have none.

    It loops over the values a scope can hold and looks for a stock of the same value, so a round
    is archived against the stock named exactly like its scope. These tests pin that: POLIO-2239
    changes it, so that a combined scope is archived against the stock of each of its vaccines.
    """

    @classmethod
    def setUpTestData(cls):
        organization = m.Organization.objects.create(name="polio")
        cls.data_source = m.DataSource.objects.create(name="Default source", organization=organization)
        cls.source_version = m.SourceVersion.objects.create(data_source=cls.data_source, number=1)
        cls.account = Account.objects.create(
            name="polio", default_version=cls.source_version, organization=organization
        )
        # `category="COUNTRY"` matters: Campaign.save() recomputes `country` from the COUNTRY-category
        # ancestor, and the command looks the stock up by country.
        cls.country_type = m.OrgUnitType.objects.create(
            name="COUNTRY", short_name="country", category="COUNTRY", organization=organization
        )
        cls.district_type = m.OrgUnitType.objects.create(
            name="DISTRICT", short_name="district", organization=organization
        )

    def campaign_with_scope_and_stocks(self, obr_name, vaccine, stock_vaccines, vrf_vaccine):
        """A campaign scoped `vaccine`, a VRF on its first round, and one stock per stock vaccine."""
        campaign, round_1, _round_2, _round_3, country, _district = self.create_campaign(
            obr_name=obr_name,
            account=self.account,
            source_version=self.source_version,
            country_ou_type=self.country_type,
            district_ou_type=self.district_type,
            country_name=f"{obr_name}-country",
            district_name=f"{obr_name}-district",
            vaccine=vaccine,
        )
        vaccine_request_form = pm.VaccineRequestForm.objects.create(
            campaign=campaign,
            vaccine_type=vrf_vaccine,
            quantities_ordered_in_doses=500,
        )
        vaccine_request_form.rounds.set([round_1])
        for stock_vaccine in stock_vaccines:
            pm.VaccineStock.objects.get_or_create(country=country, vaccine=stock_vaccine, account=self.account)
        return round_1

    def archived_vaccines(self, round):
        return sorted(
            pm.VaccineStockHistory.objects.filter(round=round).values_list("vaccine_stock__vaccine", flat=True)
        )

    def test_a_single_vaccine_scope_is_archived_against_its_stock(self):
        round_1 = self.campaign_with_scope_and_stocks("CAMPAIGN_NOPV2", "nOPV2", ["nOPV2"], vrf_vaccine="nOPV2")

        call_command("add_stock_history")

        self.assertEqual(["nOPV2"], self.archived_vaccines(round_1))

    def test_a_combined_scope_is_archived_against_the_stock_of_the_same_name(self):
        """The combination is one of the values a stock can hold, so the loop finds it."""
        round_1 = self.campaign_with_scope_and_stocks(
            "CAMPAIGN_COMBINED_STOCK", "nOPV2 & bOPV", ["nOPV2 & bOPV"], vrf_vaccine="nOPV2"
        )

        call_command("add_stock_history")

        self.assertEqual(["nOPV2 & bOPV"], self.archived_vaccines(round_1))

    def test_a_combined_scope_is_not_archived_against_the_stocks_of_its_vaccines(self):
        """Today's behaviour: the lookup is an exact match, so a `nOPV2 & bOPV` round archives
        nothing when only the nOPV2 and bOPV stocks exist. POLIO-2239 changes this."""
        round_1 = self.campaign_with_scope_and_stocks(
            "CAMPAIGN_COMPONENT_STOCKS", "nOPV2 & bOPV", ["nOPV2", "bOPV"], vrf_vaccine="nOPV2"
        )

        call_command("add_stock_history")

        self.assertEqual([], self.archived_vaccines(round_1))

    def test_a_vaccine_no_scope_can_hold_is_never_archived(self):
        """The loop runs over the scope values, so an IPV stock is never reached: IPV is only a VRF
        vaccine type."""
        round_1 = self.campaign_with_scope_and_stocks("CAMPAIGN_IPV_STOCK", "mOPV2", ["mOPV2", "IPV"], "mOPV2")

        call_command("add_stock_history")

        self.assertEqual(["mOPV2"], self.archived_vaccines(round_1))

    def test_running_twice_adds_no_duplicate_history(self):
        round_1 = self.campaign_with_scope_and_stocks("CAMPAIGN_TWICE", "bOPV", ["bOPV"], vrf_vaccine="bOPV")

        call_command("add_stock_history")
        call_command("add_stock_history")

        self.assertEqual(["bOPV"], self.archived_vaccines(round_1))
