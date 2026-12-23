import datetime

from django.contrib.auth.models import AnonymousUser
from django.utils.timezone import now

from iaso.models import Account, DataSource, Group, Organization, OrgUnit, OrgUnitType, SourceVersion
from iaso.test import APITestCase
from plugins.polio.models import Campaign, Round, SubActivity, SubActivityScope


BASE_URL = "/api/polio/campaigns_subactivities/"


class SubactivitiesAPITestCase(APITestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        organization = Organization.objects.create(name="Test Account")
        cls.data_source = DataSource.objects.create(name="Default source", organization=organization)
        cls.default_source_version = SourceVersion.objects.create(data_source=cls.data_source, number=1)

        cls.now = now()
        cls.account = Account.objects.create(
            name="Test Account", default_version=cls.default_source_version, organization=organization
        )
        cls.user = cls.create_user_with_profile(username="Test User", account=cls.account, permissions=[])
        cls.anon = AnonymousUser()

        cls.default_org_unit_type = OrgUnitType.objects.create(
            name="Jedi Council", short_name="Cnc", organization=organization
        )
        cls.org_unit = OrgUnit.objects.create(
            name="Test Org Unit",
            version=cls.account.default_version,
            org_unit_type=cls.default_org_unit_type,
            validation_status=OrgUnit.VALIDATION_VALID,
        )

        cls.campaign = Campaign.objects.create(obr_name="Test Campaign", account=cls.account, country=cls.org_unit)

        cls.round = Round.objects.create(campaign=cls.campaign, number=1)
        cls.campaign.rounds.add(cls.round)

        cls.sub_activity = SubActivity.objects.create(
            name="Test SubActivity",
            round=cls.round,
            start_date=datetime.date(2022, 1, 1),
            end_date=datetime.date(2022, 1, 31),
        )

        cls.group = Group.objects.create(name="Test group", source_version=cls.default_source_version)
        cls.group.org_units.add(cls.org_unit)

        cls.sub_activity_scope = SubActivityScope.objects.create(
            subactivity=cls.sub_activity, group=cls.group, vaccine="mOPV2"
        )

    def test_create_sub_activity(self):
        data = {
            "round_number": self.round.number,
            "campaign": self.campaign.obr_name,
            "name": "New SubActivity",
            "start_date": "2022-02-01",
            "end_date": "2022-02-28",
            "scopes": [{"group": {"name": "New Group", "org_units": [self.org_unit.id]}, "vaccine": "mOPV2"}],
        }
        self.client.force_authenticate(self.user)
        response = self.client.post(BASE_URL, data, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(SubActivity.objects.count(), 2)
        self.assertEqual(SubActivityScope.objects.count(), 2)

    def test_anonymous_user_cannot_create_sub_activity(self):
        data = {
            "round_number": self.round.number,
            "campaign": self.campaign.obr_name,
            "name": "New SubActivity",
            "start_date": "2022-02-01",
            "end_date": "2022-02-28",
            "scopes": [{"group": {"name": "New Group", "org_units": [self.org_unit.id]}, "vaccine": "mOPV2"}],
        }
        self.client.force_authenticate(self.anon)
        response = self.client.post(BASE_URL, data, format="json")
        self.assertEqual(response.status_code, 403)

    def test_get_sub_activities(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(BASE_URL, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data["results"][0]["name"], "Test SubActivity")

    def test_update_sub_activity(self):
        data = {
            "round_number": self.round.number,
            "campaign": self.campaign.obr_name,
            "name": "Updated SubActivity",
            "start_date": "2022-03-01",
            "end_date": "2022-03-31",
            "im_started_at": "2022-04-30",
            "im_ended_at": "2022-05-01",
            "lqas_started_at": "2022-04-29",
            "lqas_ended_at": "2022-05-02",
            "scopes": [{"group": {"name": "Updated Group", "org_units": [self.org_unit.id]}, "vaccine": "mOPV2"}],
        }
        self.client.force_authenticate(self.user)
        response = self.client.put(BASE_URL + str(self.sub_activity.id) + "/", data, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(SubActivity.objects.get(id=self.sub_activity.id).name, "Updated SubActivity")
        self.assertEqual(SubActivity.objects.get(id=self.sub_activity.id).im_started_at, datetime.date(2022, 4, 30))
        self.assertEqual(SubActivity.objects.get(id=self.sub_activity.id).im_ended_at, datetime.date(2022, 5, 1))
        self.assertEqual(SubActivity.objects.get(id=self.sub_activity.id).lqas_started_at, datetime.date(2022, 4, 29))
        self.assertEqual(SubActivity.objects.get(id=self.sub_activity.id).lqas_ended_at, datetime.date(2022, 5, 2))

    def test_anonymous_user_cannot_delete_sub_activity(self):
        self.client.force_authenticate(self.anon)
        response = self.client.delete(BASE_URL + str(self.sub_activity.id) + "/", format="json")
        self.assertEqual(response.status_code, 403)

    def test_delete_sub_activity(self):
        self.client.force_authenticate(self.user)
        response = self.client.delete(BASE_URL + str(self.sub_activity.id) + "/", format="json")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(SubActivity.objects.count(), 0)


class SubActivityVirusVaccineValidationAPITestCase(APITestCase):
    """A sub-activity scope is validated against its **campaign's** virus, same matrix as the
    campaign scopes (IPV_VACCINE_TYPE_PLAN.md §3)."""

    @classmethod
    def setUpTestData(cls):
        cls.data_source = DataSource.objects.create(name="Default source")
        cls.source_version = SourceVersion.objects.create(data_source=cls.data_source, number=1)
        cls.account = Account.objects.create(name="Account", default_version=cls.source_version)
        cls.user = cls.create_user_with_profile(username="user", account=cls.account, permissions=[])

        cls.org_unit_type = OrgUnitType.objects.create(name="District", short_name="Dis")
        cls.org_unit = OrgUnit.objects.create(
            name="Org Unit",
            version=cls.source_version,
            org_unit_type=cls.org_unit_type,
            validation_status=OrgUnit.VALIDATION_VALID,
        )

        cls.campaign = Campaign.objects.create(
            obr_name="CVDPV2_CAMPAIGN", account=cls.account, country=cls.org_unit, virus="cVDPV2"
        )
        cls.round = Round.objects.create(campaign=cls.campaign, number=1)

        # A sub-activity whose stored scope predates the matrix: mOPV2 under a cVDPV2 campaign.
        cls.legacy_sub_activity = SubActivity.objects.create(
            name="Legacy", round=cls.round, start_date=datetime.date(2022, 1, 1), end_date=datetime.date(2022, 1, 31)
        )
        cls.legacy_group = Group.objects.create(name="Legacy group", source_version=cls.source_version)
        cls.legacy_group.org_units.add(cls.org_unit)
        SubActivityScope.objects.create(subactivity=cls.legacy_sub_activity, group=cls.legacy_group, vaccine="mOPV2")

        # Another account, to check the error can't describe a campaign the user can't see.
        cls.other_account = Account.objects.create(name="Other account", default_version=cls.source_version)
        cls.other_user = cls.create_user_with_profile(username="other_user", account=cls.other_account, permissions=[])

    def setUp(self):
        self.client.force_authenticate(self.user)

    def payload(self, name, vaccine, round_number=1, campaign=None):
        return {
            "round_number": round_number,
            "campaign": campaign or self.campaign.obr_name,
            "name": name,
            "start_date": "2022-02-01",
            "end_date": "2022-02-28",
            "scopes": [{"group": {"name": f"{name} group", "org_units": [self.org_unit.id]}, "vaccine": vaccine}],
        }

    def test_an_allowed_vaccine_is_accepted(self):
        response = self.client.post(BASE_URL, self.payload("Allowed", "nOPV2"), format="json")

        self.assertEqual(201, response.status_code, response.content)
        self.assertEqual("nOPV2", SubActivity.objects.get(name="Allowed").scopes.get().vaccine)

    def test_a_vaccine_the_campaign_virus_does_not_allow_is_rejected(self):
        response = self.client.post(BASE_URL, self.payload("Rejected", "mOPV2"), format="json")

        received = self.assertJSONResponse(response, 400)
        self.assertEqual({"scopes": ["Vaccine(s) mOPV2 cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received)
        self.assertFalse(SubActivity.objects.filter(name="Rejected").exists())

    def test_a_campaign_without_a_virus_is_not_restricted(self):
        campaign = Campaign.objects.create(obr_name="NO_VIRUS", account=self.account, country=self.org_unit)
        Round.objects.create(campaign=campaign, number=1)

        response = self.client.post(
            BASE_URL, self.payload("No virus", "mOPV2", campaign=campaign.obr_name), format="json"
        )

        self.assertEqual(201, response.status_code, response.content)

    def test_a_legacy_scope_can_be_resubmitted(self):
        """The stored mOPV2 scope is invalid per the matrix; resubmitting it must not block an
        unrelated edit of the sub-activity."""
        data = {
            "round_number": 1,
            "campaign": self.campaign.obr_name,
            "name": "Legacy renamed",
            "start_date": "2022-03-01",
            "end_date": "2022-03-31",
            "scopes": [{"group": {"name": "Legacy group", "org_units": [self.org_unit.id]}, "vaccine": "mOPV2"}],
        }

        response = self.client.put(BASE_URL + str(self.legacy_sub_activity.id) + "/", data, format="json")

        self.assertEqual(200, response.status_code, response.content)
        self.legacy_sub_activity.refresh_from_db()
        self.assertEqual("Legacy renamed", self.legacy_sub_activity.name)

    def test_a_new_invalid_scope_is_rejected_on_a_legacy_sub_activity(self):
        data = {
            "round_number": 1,
            "campaign": self.campaign.obr_name,
            "name": "Legacy plus",
            "start_date": "2022-03-01",
            "end_date": "2022-03-31",
            "scopes": [
                {"group": {"name": "Legacy group", "org_units": [self.org_unit.id]}, "vaccine": "mOPV2"},
                {"group": {"name": "New group", "org_units": [self.org_unit.id]}, "vaccine": "bOPV"},
            ],
        }

        response = self.client.put(BASE_URL + str(self.legacy_sub_activity.id) + "/", data, format="json")

        received = self.assertJSONResponse(response, 400)
        self.assertEqual({"scopes": ["Vaccine(s) bOPV cannot be used for virus cVDPV2. Allowed: nOPV2."]}, received)

    def test_the_error_does_not_describe_another_accounts_campaign(self):
        """The round is resolved scoped to the requesting account: an unscoped lookup would answer
        with that campaign's virus and its whole allowed-vaccine list."""
        self.client.force_authenticate(self.other_user)

        response = self.client.post(BASE_URL, self.payload("Leak", "mOPV2"), format="json")

        self.assertEqual(400, response.status_code, response.content)
        self.assertNotIn(b"cVDPV2", response.content)
        self.assertNotIn(b"nOPV2", response.content)
        self.assertFalse(SubActivity.objects.filter(name="Leak").exists())
