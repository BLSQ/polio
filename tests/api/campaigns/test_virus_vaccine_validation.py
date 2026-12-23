from iaso.test import APITestCase
from plugins.polio.models import Campaign, CampaignScope, RoundScope
from plugins.polio.permissions import POLIO_PERMISSION
from plugins.polio.tests.api.test import PolioTestCaseMixin


class CampaignVirusVaccineValidationAPITestCase(APITestCase, PolioTestCaseMixin):
    """`CampaignSerializer` rejects scope vaccines the campaign's virus doesn't allow
    (IPV_VACCINE_TYPE_PLAN.md §3).

    Two properties the matrix alone doesn't give, both deliberate:
    - the check is gated on the **virus**, not on the polio campaign type, because legacy
      campaigns carry no type;
    - only **newly submitted** values are checked, so a campaign whose stored scopes predate the
      matrix stays saveable.
    """

    @classmethod
    def setUpTestData(cls):
        cls.account, _, cls.source_version, cls.project = cls.create_account_datasource_version_project(
            source_name="Data Source", account_name="Account", project_name="Project"
        )
        cls.user = cls.create_user_with_profile(username="user", account=cls.account, permissions=[POLIO_PERMISSION])
        cls.country_type = cls.create_org_unit_type(name="COUNTRY", projects=[cls.project])
        cls.district_type = cls.create_org_unit_type(name="DISTRICT", projects=[cls.project])

    def setUp(self):
        self.client.force_authenticate(self.user)

    def create_campaign_with_district(self, obr_name, vaccine="nOPV2"):
        campaign, round_1, _, _, _, district = self.create_campaign(
            obr_name=obr_name,
            account=self.account,
            source_version=self.source_version,
            country_ou_type=self.country_type,
            district_ou_type=self.district_type,
            country_name=f"{obr_name}_COUNTRY",
            district_name=f"{obr_name}_DISTRICT",
            vaccine=vaccine,
        )
        return campaign, round_1, district

    def post_campaign(self, obr_name, virus, scope_vaccines, district):
        payload = {
            "account": self.account.pk,
            "obr_name": obr_name,
            "virus": virus,
            "separate_scopes_per_round": False,
            "scopes": [{"vaccine": vaccine, "group": {"org_units": [district.id]}} for vaccine in scope_vaccines],
            "rounds": [],
        }
        return self.client.post("/api/polio/campaigns/", payload, format="json")

    # Creation

    def test_an_allowed_vaccine_is_accepted(self):
        _, _, district = self.create_campaign_with_district("ALLOWED")

        response = self.post_campaign("NEW_CAMPAIGN", "cVDPV2", ["nOPV2"], district)

        self.assertEqual(201, response.status_code, response.content)
        self.assertEqual("nOPV2", Campaign.objects.get(obr_name="NEW_CAMPAIGN").scopes.get().vaccine)

    def test_a_vaccine_the_virus_does_not_allow_is_rejected(self):
        _, _, district = self.create_campaign_with_district("REJECTED")

        response = self.post_campaign("NEW_CAMPAIGN", "cVDPV2", ["mOPV2"], district)

        received = self.assertJSONResponse(response, 400)
        self.assertEqual({"scopes": ["Vaccine(s) mOPV2 cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received)
        self.assertFalse(Campaign.objects.filter(obr_name="NEW_CAMPAIGN").exists())

    def test_the_error_names_every_invalid_vaccine(self):
        _, _, district = self.create_campaign_with_district("MANY_INVALID")

        response = self.post_campaign("NEW_CAMPAIGN", "cVDPV2", ["mOPV2", "nOPV2", "bOPV"], district)

        received = self.assertJSONResponse(response, 400)
        self.assertEqual(
            {"scopes": ["Vaccine(s) mOPV2, bOPV cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received
        )

    def test_a_campaign_without_a_virus_is_not_restricted(self):
        """Most campaigns have no virus (105 in production): the matrix can't say anything about
        them, so every value stays allowed — including the retired mOPV2."""
        _, _, district = self.create_campaign_with_district("NO_VIRUS")

        response = self.post_campaign("NEW_CAMPAIGN", None, ["mOPV2"], district)

        self.assertEqual(201, response.status_code, response.content)

    def test_pv2_is_not_restricted(self):
        """PV2 has no row in the matrix: it constrains nothing."""
        _, _, district = self.create_campaign_with_district("PV2_CAMPAIGN")

        response = self.post_campaign("NEW_CAMPAIGN", "PV2", ["mOPV2", "nOPV2 & bOPV"], district)

        self.assertEqual(201, response.status_code, response.content)

    def test_a_blank_scope_is_accepted(self):
        """A scope may hold no vaccine at all; 54 production campaign scopes do."""
        _, _, district = self.create_campaign_with_district("BLANK_SCOPE")

        response = self.post_campaign("NEW_CAMPAIGN", "cVDPV2", [""], district)

        self.assertEqual(201, response.status_code, response.content)

    def test_round_scopes_are_validated_too(self):
        _, _, district = self.create_campaign_with_district("ROUND_SCOPES")

        payload = {
            "account": self.account.pk,
            "obr_name": "NEW_CAMPAIGN",
            "virus": "cVDPV2",
            "separate_scopes_per_round": True,
            "scopes": [],
            "rounds": [
                {
                    "number": 1,
                    "started_at": "2026-01-01",
                    "ended_at": "2026-01-10",
                    "scopes": [{"vaccine": "bOPV", "group": {"org_units": [district.id]}}],
                }
            ],
        }

        response = self.client.post("/api/polio/campaigns/", payload, format="json")

        received = self.assertJSONResponse(response, 400)
        self.assertEqual({"scopes": ["Vaccine(s) bOPV cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received)

    # Updating a campaign whose stored scopes predate the matrix

    def get_payload(self, campaign):
        """The campaign as the UI reloads it before a save. `PATCH` is disabled on this endpoint
        on purpose (`CampaignViewSet.partial_update`), so every edit is a full PUT of this."""
        response = self.client.get(f"/api/polio/campaigns/{campaign.id}/")
        return self.assertJSONResponse(response, 200)

    def test_a_legacy_scope_can_be_resubmitted(self):
        """The UI sends the scopes back on every save. An mOPV2 scope stored under a cVDPV2
        campaign is invalid per the matrix, and must still be saveable — otherwise the matrix
        locks the campaign out of every unrelated edit."""
        campaign, _, _ = self.create_campaign_with_district("LEGACY", vaccine="mOPV2")
        campaign.virus = "cVDPV2"
        campaign.save()
        payload = self.get_payload(campaign)

        response = self.client.put(
            f"/api/polio/campaigns/{campaign.id}/",
            {**payload, "description": "an unrelated edit"},
            format="json",
        )

        self.assertEqual(200, response.status_code, response.content)
        campaign.refresh_from_db()
        self.assertEqual("an unrelated edit", campaign.description)
        self.assertEqual(["mOPV2"], list(campaign.scopes.values_list("vaccine", flat=True)))

    def test_a_new_invalid_scope_is_rejected_on_a_legacy_campaign(self):
        """Tolerance covers what is already stored, not what is added next to it."""
        campaign, _, district = self.create_campaign_with_district("LEGACY_PLUS", vaccine="mOPV2")
        campaign.virus = "cVDPV2"
        campaign.save()
        payload = self.get_payload(campaign)

        response = self.client.put(
            f"/api/polio/campaigns/{campaign.id}/",
            {
                **payload,
                "scopes": [
                    *payload["scopes"],
                    {"vaccine": "bOPV", "group": {"org_units": [district.id]}},
                ],
            },
            format="json",
        )

        received = self.assertJSONResponse(response, 400)
        self.assertEqual({"scopes": ["Vaccine(s) bOPV cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received)
        self.assertEqual(["mOPV2"], list(campaign.scopes.values_list("vaccine", flat=True)))

    def test_a_legacy_round_scope_can_be_resubmitted(self):
        """Same tolerance at round level: an invalid value already stored on a round is
        resubmitted unchanged by the UI and must not block the save."""
        campaign, round_1, district = self.create_campaign_with_district("ROUND_LEGACY", vaccine="nOPV2")
        campaign.virus = "cVDPV2"
        campaign.separate_scopes_per_round = True
        campaign.save()
        self.add_scope_to_round(round_1, [district], "bOPV", self.source_version)
        payload = self.get_payload(campaign)

        response = self.client.put(
            f"/api/polio/campaigns/{campaign.id}/",
            {**payload, "description": "an unrelated edit"},
            format="json",
        )

        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual(["bOPV"], list(RoundScope.objects.filter(round=round_1).values_list("vaccine", flat=True)))

    def test_a_stored_round_scope_cannot_be_promoted_to_campaign_level(self):
        """Stored values are compared per level: an invalid value tolerated on a round is still a
        new value when submitted as a campaign scope."""
        campaign, round_1, district = self.create_campaign_with_district("ROUND_STORED", vaccine="nOPV2")
        campaign.virus = "cVDPV2"
        campaign.separate_scopes_per_round = True
        campaign.save()
        self.add_scope_to_round(round_1, [district], "bOPV", self.source_version)
        payload = self.get_payload(campaign)

        response = self.client.put(
            f"/api/polio/campaigns/{campaign.id}/",
            {**payload, "scopes": [{"vaccine": "bOPV", "group": {"org_units": [district.id]}}]},
            format="json",
        )

        received = self.assertJSONResponse(response, 400)
        self.assertEqual({"scopes": ["Vaccine(s) bOPV cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received)
        self.assertEqual(0, CampaignScope.objects.filter(campaign=campaign, vaccine="bOPV").count())

    def test_a_stored_campaign_scope_cannot_be_moved_down_to_a_round(self):
        """The reverse direction: a legacy campaign-level value is new on a round."""
        campaign, round_1, district = self.create_campaign_with_district("CAMPAIGN_STORED", vaccine="mOPV2")
        campaign.virus = "cVDPV2"
        campaign.save()
        payload = self.get_payload(campaign)
        rounds = [
            {**round_data, "scopes": [{"vaccine": "mOPV2", "group": {"org_units": [district.id]}}]}
            if round_data["id"] == round_1.id
            else round_data
            for round_data in payload["rounds"]
        ]

        response = self.client.put(
            f"/api/polio/campaigns/{campaign.id}/",
            {**payload, "separate_scopes_per_round": True, "scopes": [], "rounds": rounds},
            format="json",
        )

        received = self.assertJSONResponse(response, 400)
        self.assertEqual({"scopes": ["Vaccine(s) mOPV2 cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received)
        self.assertEqual(0, RoundScope.objects.filter(round__campaign=campaign, vaccine="mOPV2").count())

    def test_changing_the_virus_does_not_invalidate_the_stored_scopes(self):
        """Switching virus is an edit of its own; the scopes already there are not resubmitted as
        new values, so the campaign stays saveable and the frontend can correct the scopes after."""
        campaign, _, _ = self.create_campaign_with_district("VIRUS_SWITCH", vaccine="nOPV2")
        campaign.virus = "cVDPV2"
        campaign.save()
        payload = self.get_payload(campaign)

        response = self.client.put(f"/api/polio/campaigns/{campaign.id}/", {**payload, "virus": "PV1"}, format="json")

        self.assertEqual(200, response.status_code, response.content)
        campaign.refresh_from_db()
        self.assertEqual("PV1", campaign.virus)

    def test_the_stored_virus_gates_a_save_that_omits_it(self):
        """`virus` isn't a required field, so a save may leave it out; `update()` then keeps the
        stored one, and the check has to read it from the instance rather than skip."""
        campaign, _, district = self.create_campaign_with_district("NO_VIRUS_SENT", vaccine="nOPV2")
        campaign.virus = "cVDPV2"
        campaign.save()
        payload = {key: value for key, value in self.get_payload(campaign).items() if key != "virus"}

        response = self.client.put(
            f"/api/polio/campaigns/{campaign.id}/",
            {**payload, "scopes": [{"vaccine": "mOPV2", "group": {"org_units": [district.id]}}]},
            format="json",
        )

        received = self.assertJSONResponse(response, 400)
        self.assertEqual({"scopes": ["Vaccine(s) mOPV2 cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received)
        self.assertEqual(0, CampaignScope.objects.filter(campaign=campaign, vaccine="mOPV2").count())
        self.assertEqual(0, RoundScope.objects.filter(round__campaign=campaign, vaccine="mOPV2").count())
