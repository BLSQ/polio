import datetime

from collections import defaultdict

from django.utils import timezone

from iaso import models as m
from iaso.test import APITestCase
from plugins.polio import models as pm
from plugins.polio.permissions import POLIO_PERMISSION
from plugins.polio.tests.api.test import PolioTestCaseMixin
from plugins.polio.vaccines import vaccines as v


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
    """These tests pin the query count so that expansion stays one indexed `IN` instead of growing
    with the number of matching rounds.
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

        # A combination scope that only mentions fIPV: its 3 rounds must answer an IPV filter.
        cls.combination_campaign = cls.create_scoped_campaign("COMBINATION", "fIPV & nOPV2")

        # Round scopes instead of a campaign scope, to cover the other branch of the filter's Q.
        cls.round_scope_campaign = cls.create_scoped_campaign("ROUND_SCOPE", "mOPV2")
        cls.round_scope_campaign.separate_scopes_per_round = True
        cls.round_scope_campaign.save()
        round_scope_rounds = cls.round_scope_campaign.rounds.order_by("number")
        cls.add_scope_to_round(
            rnd=round_scope_rounds[0],
            org_units=[],
            vaccine="IPV",
            source_version=cls.source_version,
        )
        cls.add_scope_to_round(
            rnd=round_scope_rounds[1],
            org_units=[],
            vaccine="bOPV",
            source_version=cls.source_version,
        )

        # Must never match an IPV filter: mOPV2 is the one vaccine no combination contains.
        cls.unrelated_campaign = cls.create_scoped_campaign("UNRELATED", "mOPV2")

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
    def add_campaign_scope(cls, campaign, vaccine):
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
        received = defaultdict(list)
        for rnd in rounds.order_by("number"):
            received[rnd.campaign.obr_name].append(rnd.number)
        return dict(received)

    def received_rounds_by_campaign(self, vaccine_name):
        return self.rounds_by_campaign(pm.Round.objects.filter_by_vaccine_name(vaccine_name))

    def test_expands_an_individual_vaccine_onto_the_scope_values_containing_it(self):
        received_rounds = pm.Round.objects.filter_by_vaccine_name("IPV")

        # 3 rounds under the "fIPV & nOPV2" campaign scope, 1 under the "IPV" round scope.
        self.assertEqual(4, received_rounds.count())
        self.assertEqual(
            {"COMBINATION", "ROUND_SCOPE"},
            {rnd.campaign.obr_name for rnd in received_rounds},
        )

    def test_does_not_match_a_vaccine_no_combination_contains(self):
        received_rounds = pm.Round.objects.filter_by_vaccine_name("mOPV2")
        self.assertEqual({"UNRELATED"}, {rnd.campaign.obr_name for rnd in received_rounds})

    def test_a_round_is_returned_once_when_several_of_its_scopes_match(self):
        campaign = self.create_scoped_campaign("TWO_SCOPES", "IPV")
        self.add_campaign_scope(campaign, "fIPV & nOPV2")

        received_rounds = list(pm.Round.objects.filter_by_vaccine_name("IPV"))

        self.assertEqual(len(received_rounds), len(set(received_rounds)))
        self.assertEqual(3, len([rnd for rnd in received_rounds if rnd.campaign_id == campaign.id]))
        # The 4 rounds the fixture already matched, plus this campaign's 3.
        self.assertEqual(7, len(received_rounds))
        self.assertEqual(7, pm.Round.objects.filter_by_vaccine_name("IPV").count())

    def test_query_count_does_not_grow_with_the_number_of_matching_rounds(self):
        with self.assertNumQueries(self.EXPECTED_QUERY_COUNT):
            self.assertEqual(4, len(self.consume(pm.Round.objects.filter_by_vaccine_name("IPV"))))

        # 3 more matching rounds, under a different scope value and a different country.
        self.create_scoped_campaign("EXTRA", "IPV & bOPV")

        with self.assertNumQueries(self.EXPECTED_QUERY_COUNT):
            self.assertEqual(7, len(self.consume(pm.Round.objects.filter_by_vaccine_name("IPV"))))

    def test_as_ui_dropdown_data_does_not_query_once_per_round(self):
        """`as_ui_dropdown_data` lives on the same queryset and reads `campaign.country.name`,
        so chaining the two must not fall back to one query per round."""
        with self.assertNumQueries(self.EXPECTED_QUERY_COUNT):
            received_data = pm.Round.objects.filter_by_vaccine_name("IPV").as_ui_dropdown_data()

        self.assertEqual(4, len(received_data["rounds"]))
        self.assertEqual(
            {"COMBINATION_COUNTRY", "ROUND_SCOPE_COUNTRY"}, {c["label"] for c in received_data["countries"]}
        )

    def test_fipv_is_filtered_as_ipv(self):
        """fIPV is administered from the IPV stock: filtering on it returns every round using that stock."""
        expected = {"COMBINATION": [1, 2, 3], "ROUND_SCOPE": [1]}
        self.assertEqual(expected, self.received_rounds_by_campaign("IPV"))
        self.assertEqual(expected, self.received_rounds_by_campaign("fIPV"))

    def test_a_combination_matches_the_scopes_using_all_of_its_stock_vaccines(self):
        self.create_scoped_campaign("IPV_NOPV2_BOPV", "IPV & nOPV2 & bOPV")
        self.create_scoped_campaign("IPV_BOPV", "IPV & bOPV")

        expected = {"COMBINATION": [1, 2, 3], "IPV_NOPV2_BOPV": [1, 2, 3]}
        for vaccine_name in ["IPV & nOPV2", "fIPV & nOPV2"]:
            with self.subTest(vaccine_name=vaccine_name):
                self.assertEqual(expected, self.received_rounds_by_campaign(vaccine_name))

    def test_a_legacy_combination_scope_matches_each_of_its_stock_vaccines(self):
        self.create_scoped_campaign("LEGACY", "nOPV2 & bOPV")

        expected_by_vaccine_name = {
            "nOPV2": {"COMBINATION": [1, 2, 3], "LEGACY": [1, 2, 3]},
            "bOPV": {"LEGACY": [1, 2, 3], "ROUND_SCOPE": [2]},
            "nOPV2 & bOPV": {"LEGACY": [1, 2, 3]},
        }
        for vaccine_name, expected in expected_by_vaccine_name.items():
            with self.subTest(vaccine_name=vaccine_name):
                self.assertEqual(expected, self.received_rounds_by_campaign(vaccine_name))

    def test_round_scopes_are_ignored_when_the_campaign_uses_campaign_scopes(self):
        """The other way round is `test_does_not_match_a_vaccine_no_combination_contains`: ROUND_SCOPE
        keeps the mOPV2 campaign scope it was created with."""
        campaign = self.create_scoped_campaign("STALE_ROUND_SCOPE", "mOPV2")
        self.add_scope_to_round(
            rnd=campaign.rounds.get(number=1),
            org_units=[],
            vaccine="IPV",
            source_version=self.source_version,
        )

        self.assertNotIn("STALE_ROUND_SCOPE", self.received_rounds_by_campaign("IPV"))
        self.assertEqual([1, 2, 3], self.received_rounds_by_campaign("mOPV2")["STALE_ROUND_SCOPE"])

    def test_unknown_and_blank_values_match_nothing(self):
        for vaccine_name in [None, "", "foo", "ipv", "mOPV2 & bOPV"]:
            with self.subTest(vaccine_name=vaccine_name):
                self.assertEqual({}, self.received_rounds_by_campaign(vaccine_name))

    def test_a_value_that_is_not_exactly_a_stored_one_matches_nothing(self):
        """No lenient parsing: a reordered, unspaced or padded value is unknown."""
        self.assertTrue(self.received_rounds_by_campaign("IPV & nOPV2"))
        for vaccine_name in ["nOPV2 & IPV", "IPV&nOPV2", " IPV ", "IPV "]:
            with self.subTest(vaccine_name=vaccine_name):
                self.assertEqual({}, self.received_rounds_by_campaign(vaccine_name))

    def test_with_scope_vaccines_matches_the_values_exactly(self):
        """No expansion: an IPV scope value doesn't match the `fIPV & nOPV2` campaign scope."""
        received = self.rounds_by_campaign(pm.Round.objects.with_scope_vaccines([v.IPV]))

        self.assertEqual({"ROUND_SCOPE": [1]}, received)

    def test_with_scope_vaccines_matches_any_of_the_values(self):
        received = self.rounds_by_campaign(pm.Round.objects.with_scope_vaccines([v.FIPV_NOPV2, v.BOPV]))

        self.assertEqual({"COMBINATION": [1, 2, 3], "ROUND_SCOPE": [2]}, received)

    def test_with_scope_vaccines_follows_the_scope_mode(self):
        """ROUND_SCOPE keeps its mOPV2 campaign scope but uses round scopes."""
        received = self.rounds_by_campaign(pm.Round.objects.with_scope_vaccines([v.MOPV2]))

        self.assertEqual({"UNRELATED": [1, 2, 3]}, received)

    def test_with_scope_vaccines_returns_each_round_once(self):
        campaign = self.create_scoped_campaign("TWO_SCOPES", "IPV")
        self.add_campaign_scope(campaign, "IPV & bOPV")

        received = list(pm.Round.objects.with_scope_vaccines([v.IPV, v.IPV_BOPV]).filter(campaign=campaign))

        self.assertEqual(3, len(received))
        self.assertEqual(3, len(set(received)))

    def test_with_no_scope_vaccine_matches_nothing(self):
        self.assertFalse(pm.Round.objects.with_scope_vaccines([]).exists())
