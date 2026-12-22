import datetime

from django.utils import timezone

from iaso import models as m
from iaso.test import APITestCase
from plugins.polio import models as pm
from plugins.polio.permissions import POLIO_PERMISSION
from plugins.polio.tests.api.test import PolioTestCaseMixin


class RoundModelTestCase(APITestCase, PolioTestCaseMixin):
    """
    Test Vaccine stock history API (viewset, filters, serializer).
    """

    @classmethod
    def setUpTestData(cls):
        # Datasource, source version, project and account
        cls.account, cls.datasource, cls.source_version, cls.project = cls.create_account_datasource_version_project(
            "Default source", "Default account", "Default project"
        )
        # anonymous user and user without needed permissions
        cls.user, cls.anon, cls.user_no_perms = cls.create_base_users(cls.account, [POLIO_PERMISSION])
        # org unit types to create campaigns and scopes
        cls.ou_type_country = cls.create_org_unit_type(name="COUNTRY", projects=[cls.project])
        cls.ou_type_district = cls.create_org_unit_type(name="DISTRICT", projects=[cls.project])
        cls.obr_name = "DRC-DS-XXXX-TEST"
        # campaign
        cls.campaign, cls.rnd1, cls.rnd2, cls.rnd3, cls.country, cls.district = cls.create_campaign(
            cls.obr_name,
            cls.account,
            cls.source_version,
            cls.ou_type_country,
            cls.ou_type_district,
            "GROLAND",
            "GROVILLE",
        )
        # Switch to round scopes
        cls.campaign.separate_scopes_per_round = True
        cls.campaign.save()

        # Add round scopes
        cls.rnd1_scope_group = m.Group.objects.create(name="rnd1_scope", source_version=cls.source_version)
        cls.rnd1_scope_group.org_units.set([cls.district])
        cls.rnd1_scope = pm.RoundScope.objects.create(
            round=cls.rnd1, vaccine=pm.VACCINES[0][0], group=cls.rnd1_scope_group
        )
        cls.rnd2_scope_group = m.Group.objects.create(name="rnd2_scope", source_version=cls.source_version)
        cls.rnd2_scope_group.org_units.set([cls.district])
        cls.rnd2_scope = pm.RoundScope.objects.create(
            round=cls.rnd2, vaccine=pm.VACCINES[1][0], group=cls.rnd2_scope_group
        )
        cls.rnd3_scope_group = m.Group.objects.create(name="rnd3_scope", source_version=cls.source_version)
        cls.rnd3_scope_group.org_units.set([cls.district])
        cls.rnd3_scope = pm.RoundScope.objects.create(
            round=cls.rnd3, vaccine=pm.VACCINES[2][0], group=cls.rnd3_scope_group
        )

    def test_deleting_round_deletes_scope_and_group(self):
        self.assertEqual(
            m.Group.objects.count(), 4
        )  # One was created at the campaign level, hence 3 groups for rounds scopes + 1 for campaign scope
        self.assertEqual(pm.RoundScope.objects.count(), 3)

        self.rnd3.delete()

        self.assertEqual(pm.RoundScope.objects.count(), 2)
        self.assertEqual(m.Group.objects.count(), 3)

    def test_add_chronogram(self):
        now = timezone.now()

        polio_type = pm.CampaignType.objects.get(name=pm.CampaignType.POLIO)
        self.campaign.campaign_types.add(polio_type)

        date_in_past = (now - datetime.timedelta(days=1)).date()
        round_1 = pm.Round.objects.create(number=1, campaign=self.campaign, started_at=date_in_past)
        round_1.add_chronogram()
        self.assertEqual(
            round_1.chronograms.valid().count(), 0, "No chronogram should be created when `started_at` in the past."
        )

        round_2 = pm.Round.objects.create(number=2, campaign=self.campaign, started_at=now.date())
        round_2.add_chronogram()
        self.assertEqual(
            round_2.chronograms.valid().count(), 1, "A new chronogram should be created when `started_at` >= now."
        )

        round_3 = pm.Round.objects.create(number=3, campaign=self.campaign, started_at=now)
        round_3.add_chronogram()
        self.assertEqual(
            round_3.chronograms.valid().count(),
            1,
            "A new chronogram should be created even when `started_at` is a datetime object.",
        )

        self.campaign.campaign_types.remove(polio_type)
        measles_type = pm.CampaignType.objects.get(name=pm.CampaignType.MEASLES)
        self.campaign.campaign_types.add(measles_type)
        round_4 = pm.Round.objects.create(number=1, campaign=self.campaign, started_at=now.date())
        self.assertEqual(
            round_4.chronograms.valid().count(), 0, "No chronogram should be created for non-Polio campaigns."
        )

        test_campaign, _, _, _, _, _ = self.create_campaign(
            "TEST_CAMPAIGN",
            self.account,
            self.source_version,
            self.ou_type_country,
            self.ou_type_district,
            "TEST_COUNTRY",
            "TEST_DISTRICT",
        )
        test_campaign.is_test = True
        test_campaign.campaign_types.add(polio_type)
        test_campaign.save()
        test_campaign.refresh_from_db()

        round_5 = pm.Round.objects.create(number=1, campaign=test_campaign, started_at=now.date())
        round_5.add_chronogram()
        self.assertEqual(round_5.chronograms.valid().count(), 0, "No chronogram should be created for test campaigns.")

        campaign_on_hold, _, _, _, _, _ = self.create_campaign(
            "CAMPAIGN_ON_HOLD",
            self.account,
            self.source_version,
            self.ou_type_country,
            self.ou_type_district,
            "COUNTRY_ON_HOLD",
            "DISTRICT_ON_HOLD",
        )
        campaign_on_hold.on_hold = True
        campaign_on_hold.campaign_types.add(polio_type)
        campaign_on_hold.save()
        campaign_on_hold.refresh_from_db()

        round_6 = pm.Round.objects.create(number=1, campaign=campaign_on_hold, started_at=now.date())
        round_6.add_chronogram()
        self.assertEqual(
            round_6.chronograms.valid().count(), 1, "A new chronogram should be created for a campaign on hold."
        )

    def test_str_with_campaign_and_number(self):
        self.assertEqual(str(self.rnd1), f"{self.obr_name} - Round {self.rnd1.number}")

    def test_str_without_campaign(self):
        round_without_campaign = pm.Round.objects.create(number=99)
        self.assertEqual(str(round_without_campaign), f"Round {round_without_campaign.pk}")


class RoundQuerySetVaccineFilterTestCase(APITestCase, PolioTestCaseMixin):
    """`RoundQuerySet.filter_by_vaccine_name`: the rounds whose scope holds the given value.

    The match is exact, so the combination is a value of its own: `nOPV2` doesn't find a
    `nOPV2 & bOPV` scope. POLIO-2239 expands it; these tests pin what it expands from. The query
    count is pinned too, since the filter promises prefetched scopes.
    """

    # The main query, plus one prefetch each for `scopes` and `campaign__scopes`.
    EXPECTED_QUERY_COUNT = 3

    @classmethod
    def setUpTestData(cls):
        cls.account, cls.datasource, cls.source_version, cls.project = cls.create_account_datasource_version_project(
            "Default source", "Default account", "Default project"
        )
        cls.ou_type_country = cls.create_org_unit_type(name="COUNTRY", projects=[cls.project])
        cls.ou_type_district = cls.create_org_unit_type(name="DISTRICT", projects=[cls.project])

        # A campaign scope holding the combination, and one holding a single vaccine.
        cls.combined_campaign = cls.create_scoped_campaign("COMBINED", "nOPV2 & bOPV")
        cls.single_campaign = cls.create_scoped_campaign("SINGLE", "nOPV2")

        # Round scopes instead of a campaign scope, to cover the other branch of the filter's Q.
        # The campaign keeps the mOPV2 campaign scope it was created with, which must be ignored.
        cls.round_scope_campaign = cls.create_scoped_campaign("ROUND_SCOPE", "mOPV2")
        cls.round_scope_campaign.separate_scopes_per_round = True
        cls.round_scope_campaign.save()
        round_scope_rounds = cls.round_scope_campaign.rounds.order_by("number")
        cls.add_scope_to_round(round_scope_rounds[0], [], "bOPV", cls.source_version)
        cls.add_scope_to_round(round_scope_rounds[1], [], "nOPV2 & bOPV", cls.source_version)

    @classmethod
    def create_scoped_campaign(cls, name, vaccine):
        campaign, *_ = cls.create_campaign(
            obr_name=name,
            account=cls.account,
            source_version=cls.source_version,
            country_ou_type=cls.ou_type_country,
            district_ou_type=cls.ou_type_district,
            country_name=f"{name}_COUNTRY",
            district_name=f"{name}_DISTRICT",
            vaccine=vaccine,
        )
        return campaign

    @classmethod
    def add_campaign_scope_without_org_units(cls, campaign, vaccine):
        group = m.Group.objects.create(
            name=f"{campaign.obr_name}_{vaccine}_campaign_scope", source_version=cls.source_version
        )
        return pm.CampaignScope.objects.create(campaign=campaign, vaccine=vaccine, group=group)

    @staticmethod
    def consume(queryset):
        """Read everything the queryset promises to have fetched, so a missing `select_related`
        or `prefetch_related` shows up as extra queries rather than passing silently."""
        return [
            (
                rnd.campaign.obr_name,
                [scope.vaccine for scope in rnd.scopes.all()],
                [scope.vaccine for scope in rnd.campaign.scopes.all()],
            )
            for rnd in queryset
        ]

    @staticmethod
    def rounds_by_campaign(rounds):
        """{obr_name: [round numbers]} of `rounds`."""
        received = {}
        for rnd in rounds.order_by("number"):
            received.setdefault(rnd.campaign.obr_name, []).append(rnd.number)
        return received

    def received_rounds_by_campaign(self, vaccine_name):
        return self.rounds_by_campaign(pm.Round.objects.filter_by_vaccine_name(vaccine_name))

    def test_a_single_vaccine_matches_the_scopes_holding_exactly_it(self):
        """The combined scope is not matched: that's what POLIO-2239 changes."""
        self.assertEqual({"SINGLE": [1, 2, 3]}, self.received_rounds_by_campaign("nOPV2"))
        self.assertEqual({"ROUND_SCOPE": [1]}, self.received_rounds_by_campaign("bOPV"))

    def test_the_combination_matches_the_scopes_holding_it(self):
        expected = {"COMBINED": [1, 2, 3], "ROUND_SCOPE": [2]}
        self.assertEqual(expected, self.received_rounds_by_campaign("nOPV2 & bOPV"))

    def test_round_scopes_are_ignored_when_the_campaign_uses_campaign_scopes(self):
        campaign = self.create_scoped_campaign("STALE_ROUND_SCOPE", "mOPV2")
        self.add_scope_to_round(campaign.rounds.get(number=1), [], "bOPV", self.source_version)

        self.assertNotIn("STALE_ROUND_SCOPE", self.received_rounds_by_campaign("bOPV"))
        self.assertEqual([1, 2, 3], self.received_rounds_by_campaign("mOPV2")["STALE_ROUND_SCOPE"])

    def test_campaign_scopes_are_ignored_when_the_campaign_uses_round_scopes(self):
        """ROUND_SCOPE keeps its mOPV2 campaign scope, but only its round scopes count."""
        self.assertNotIn("ROUND_SCOPE", self.received_rounds_by_campaign("mOPV2"))

    def test_a_vaccine_no_scope_holds_matches_nothing(self):
        self.assertEqual({}, self.received_rounds_by_campaign("IPV"))

    def test_an_unknown_value_matches_nothing(self):
        for vaccine_name in ["foo", "nopv2", "mOPV2 & bOPV", "nOPV2&bOPV", " nOPV2 "]:
            with self.subTest(vaccine_name=vaccine_name):
                self.assertEqual({}, self.received_rounds_by_campaign(vaccine_name))

    def test_a_blank_value_matches_the_blank_scopes(self):
        """Scope `vaccine` fields are `blank=True`, so a blank filter is an exact match on them.
        POLIO-2239 makes a blank value match nothing instead."""
        self.assertEqual({}, self.received_rounds_by_campaign(""))

        blank_campaign = self.create_scoped_campaign("BLANK", "mOPV2")
        self.add_campaign_scope_without_org_units(blank_campaign, "")

        self.assertEqual({"BLANK": [1, 2, 3]}, self.received_rounds_by_campaign(""))

    def test_a_round_matching_two_campaign_scopes_is_returned_once_per_scope(self):
        """Known shape of today's filter: it joins the scopes without `.distinct()`, so a round
        comes back once per matching scope. Only one scope can hold a given value, so this is
        only reachable through a filter matching several values, which POLIO-2239 introduces."""
        received = pm.Round.objects.filter_by_vaccine_name("nOPV2")

        self.assertEqual(3, received.count())
        self.assertEqual(3, len(set(received)))

    def test_query_count_does_not_grow_with_the_number_of_matching_rounds(self):
        with self.assertNumQueries(self.EXPECTED_QUERY_COUNT):
            self.assertEqual(3, len(self.consume(pm.Round.objects.filter_by_vaccine_name("nOPV2"))))

        # 3 more matching rounds, under a different country.
        self.create_scoped_campaign("EXTRA", "nOPV2")

        with self.assertNumQueries(self.EXPECTED_QUERY_COUNT):
            self.assertEqual(6, len(self.consume(pm.Round.objects.filter_by_vaccine_name("nOPV2"))))
