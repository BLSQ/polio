import datetime

from unittest.mock import patch

from rest_framework import status
from rest_framework.test import APIClient

from iaso.api.common import Custom403Exception
from iaso.permissions.core_permissions import CORE_FORMS_PERMISSION
from iaso.test import APITestCase
from plugins.polio.api.campaigns.vaccine_authorizations.utils import check_total_doses_requested
from plugins.polio.models import Campaign, CampaignScope, VaccineAuthorization
from plugins.polio.models.base import VaccineAuthorizationStatus
from plugins.polio.tests.api.test import PolioTestCaseMixin


SERIALIZER_MODULE = "plugins.polio.api.campaigns.serializers.campaigns"

# Scope values that make a round an nOPV2 round, and values that don't.
NOPV2_VALUES = ["nOPV2", "nOPV2 & bOPV"]
OTHER_VALUES = ["mOPV2", "bOPV"]


class CampaignSingleVaccinesTestCase(APITestCase, PolioTestCaseMixin):
    """The `single_vaccines` field of the campaign API, and the nOPV2 rounds checked against the
    nOPV2 vaccine authorization when a campaign is created or updated.

    Both read `Round.single_vaccine_list`, which splits the combination: a `nOPV2 & bOPV` round is
    an nOPV2 round. The checks used to search for "nOPV2" in the joined vaccine string, which gave
    the same answer for every stored value — these tests pin that answer.
    """

    BASE_URL = "/api/polio/campaigns/"

    @classmethod
    def setUpTestData(cls):
        cls.account, _, cls.source_version, project = cls.create_account_datasource_version_project(
            source_name="Data Source", account_name="Account", project_name="Project"
        )
        cls.user = cls.create_user_with_profile(
            username="user", account=cls.account, permissions=[CORE_FORMS_PERMISSION]
        )
        cls.country_type = cls.create_org_unit_type(name="COUNTRY", projects=[project])
        cls.district_type = cls.create_org_unit_type(name="DISTRICT", projects=[project])

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def campaign_with_scopes(self, obr_name, vaccines):
        """A campaign with one campaign level scope per vaccine. Returns the campaign, its rounds
        and its country."""
        campaign, round_1, round_2, round_3, country, district = self.create_campaign(
            obr_name=obr_name,
            account=self.account,
            source_version=self.source_version,
            country_ou_type=self.country_type,
            district_ou_type=self.district_type,
            vaccine=vaccines[0],
        )
        for vaccine in vaccines[1:]:
            self.add_campaign_scope(campaign, [district], vaccine, self.source_version)
        # `save()` derives the country from the org unit hierarchy, which these test org units don't have.
        Campaign.objects.filter(pk=campaign.pk).update(country=country)
        campaign.refresh_from_db()
        return campaign, [round_1, round_2, round_3], country

    def validated_authorization(self, country, quantity=100):
        return VaccineAuthorization.objects.create(
            country=country,
            account=self.account,
            status=VaccineAuthorizationStatus.VALIDATED,
            quantity=quantity,
            start_date=datetime.date(2021, 1, 1),
            expiration_date=datetime.date(2021, 12, 31),
        )

    def creation_payload(self, obr_name, vaccine, initial_org_unit):
        return {
            "account": self.account.pk,
            "obr_name": obr_name,
            "detection_status": "PENDING",
            "initial_org_unit": initial_org_unit.pk,
            "separate_scopes_per_round": False,
            "scopes": [{"vaccine": vaccine, "group": {"org_units": [initial_org_unit.pk]}}],
            "rounds": [{"number": 1, "started_at": "2021-02-01", "ended_at": "2021-02-20"}],
        }

    def put_campaign(self, campaign):
        """Re-submit what the API returns, the way the frontend does."""
        response = self.client.get(f"{self.BASE_URL}{campaign.id}/")
        data = self.assertJSONResponse(response, status.HTTP_200_OK)
        return self.client.put(f"{self.BASE_URL}{campaign.id}/", data, format="json")

    def test_single_vaccines_field(self):
        """The combination is split, and blank scopes are skipped."""
        campaign, _, _ = self.campaign_with_scopes("SINGLE_VACCINES", ["nOPV2 & bOPV", "mOPV2", ""])
        response = self.client.get(f"{self.BASE_URL}{campaign.id}/")
        data = self.assertJSONResponse(response, status.HTTP_200_OK)
        self.assertEqual("bOPV, mOPV2, nOPV2", data["single_vaccines"])

    def test_single_vaccines_field_of_a_single_vaccine(self):
        campaign, _, _ = self.campaign_with_scopes("SINGLE", ["mOPV2"])
        response = self.client.get(f"{self.BASE_URL}{campaign.id}/")
        data = self.assertJSONResponse(response, status.HTTP_200_OK)
        self.assertEqual("mOPV2", data["single_vaccines"])

    @patch(f"{SERIALIZER_MODULE}.send_missing_vaccine_authorization_for_campaign_email")
    def test_create_reports_a_missing_authorization_only_for_nopv2_scopes(self, send_email):
        for vaccine in NOPV2_VALUES + OTHER_VALUES:
            with self.subTest(vaccine=vaccine):
                send_email.reset_mock()
                _, _, country = self.campaign_with_scopes(f"EXISTING {vaccine}", ["mOPV2"])
                payload = self.creation_payload(f"NEW {vaccine}", vaccine, country)
                response = self.client.post(self.BASE_URL, payload, format="json")
                self.assertJSONResponse(response, status.HTTP_201_CREATED)
                self.assertEqual(vaccine in NOPV2_VALUES, send_email.called)

    @patch(f"{SERIALIZER_MODULE}.check_total_doses_requested")
    def test_create_checks_the_doses_of_the_nopv2_rounds(self, check_doses):
        for vaccine in NOPV2_VALUES + OTHER_VALUES:
            with self.subTest(vaccine=vaccine):
                check_doses.reset_mock()
                _, _, country = self.campaign_with_scopes(f"EXISTING {vaccine}", ["mOPV2"])
                self.validated_authorization(country)
                payload = self.creation_payload(f"NEW {vaccine}", vaccine, country)
                response = self.client.post(self.BASE_URL, payload, format="json")
                self.assertJSONResponse(response, status.HTTP_201_CREATED)

                if vaccine in NOPV2_VALUES:
                    check_doses.assert_called_once()
                    _authorization, nopv2_rounds, campaign = check_doses.call_args.args
                    self.assertEqual(list(campaign.rounds.all()), nopv2_rounds)
                else:
                    check_doses.assert_not_called()

    @patch(f"{SERIALIZER_MODULE}.check_total_doses_requested")
    def test_update_checks_the_doses_of_the_nopv2_rounds(self, check_doses):
        for vaccine in NOPV2_VALUES + OTHER_VALUES:
            with self.subTest(vaccine=vaccine):
                check_doses.reset_mock()
                campaign, rounds, country = self.campaign_with_scopes(f"UPDATED {vaccine}", [vaccine])
                self.validated_authorization(country)
                response = self.put_campaign(campaign)
                self.assertJSONResponse(response, status.HTTP_200_OK)

                if vaccine in NOPV2_VALUES:
                    check_doses.assert_called_once()
                    _authorization, nopv2_rounds, _campaign = check_doses.call_args.args
                    self.assertEqual(rounds, sorted(nopv2_rounds, key=lambda r: r.number))
                else:
                    check_doses.assert_not_called()

    def test_total_doses_count_the_nopv2_rounds_of_the_other_campaigns_of_the_country(self):
        """Saving a campaign reads the rounds of every other campaign of its country."""
        for vaccine in NOPV2_VALUES + OTHER_VALUES:
            with self.subTest(vaccine=vaccine):
                current, current_rounds, country = self.campaign_with_scopes(f"CURRENT {vaccine}", ["nOPV2"])
                other, other_rounds, _ = self.campaign_with_scopes(f"OTHER {vaccine}", [vaccine])
                Campaign.objects.filter(pk=other.pk).update(country=country)
                other_rounds[0].doses_requested = 80
                other_rounds[0].save()
                current_rounds[0].doses_requested = 30
                current_rounds[0].save()
                authorization = self.validated_authorization(country, quantity=100)

                if vaccine in NOPV2_VALUES:
                    # 30 + 80 > 100
                    with self.assertRaises(Custom403Exception) as error:
                        check_total_doses_requested(authorization, [current_rounds[0]], current)
                    self.assertIn("aggregation of all previous requested doses 80", str(error.exception.detail))
                else:
                    # The other campaign's round isn't an nOPV2 round: 30 <= 100
                    check_total_doses_requested(authorization, [current_rounds[0]], current)

    def test_the_scopes_are_stored_as_submitted(self):
        """The checks above read the stored scopes: make sure the API stores the submitted value
        unchanged, combination included."""
        _, _, country = self.campaign_with_scopes("EXISTING", ["mOPV2"])
        payload = self.creation_payload("NEW", "nOPV2 & bOPV", country)
        response = self.client.post(self.BASE_URL, payload, format="json")
        data = self.assertJSONResponse(response, status.HTTP_201_CREATED)
        stored_vaccines = CampaignScope.objects.filter(campaign_id=data["id"]).values_list("vaccine", flat=True)
        self.assertEqual(["nOPV2 & bOPV"], list(stored_vaccines))
