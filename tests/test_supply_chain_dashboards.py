from datetime import date

from django.utils import timezone
from rest_framework import status

from iaso import models as m
from iaso.models.base import Account
from iaso.models.org_unit import OrgUnit, OrgUnitType
from iaso.test import APITestCase
from plugins.polio.models import (
    Campaign,
    CampaignScope,
    DestructionReport,
    OutgoingStockMovement,
    RoundScope,
    VaccineArrivalReport,
    VaccinePreAlert,
    VaccineRequestForm,
    VaccineStock,
)
from plugins.polio.models.base import Round
from plugins.polio.permissions import POLIO_VACCINE_SUPPLY_CHAIN_READ_PERMISSION


class SupplyChainDashboardsAPITestCase(APITestCase):
    @classmethod
    def setUp(cls):
        cls.vrf_url = "/api/polio/dashboards/vaccine_request_forms/"
        cls.pre_alerts_url = "/api/polio/dashboards/pre_alerts/"
        cls.arrival_reports_url = "/api/polio/dashboards/arrival_reports/"
        organization = m.Organization.objects.create(name="test account")
        cls.data_source = m.DataSource.objects.create(name="Default source", organization=organization)
        cls.source_version_1 = m.SourceVersion.objects.create(data_source=cls.data_source, number=1)
        cls.account = Account.objects.create(
            name="test account", default_version=cls.source_version_1, organization=organization
        )
        cls.other_account = Account.objects.create(name="other account")
        cls.authorized_user_read = cls.create_user_with_profile(
            username="authorized_read",
            account=cls.account,
            permissions=[POLIO_VACCINE_SUPPLY_CHAIN_READ_PERMISSION],
        )
        cls.unauthorized_user = cls.create_user_with_profile(
            username="unAuthorized", account=cls.account, permissions=[]
        )
        # We need the org unit type to be able to use campaign.country
        cls.country_type = OrgUnitType.objects.create(name="country", category="COUNTRY", organization=organization)
        cls.country = OrgUnit.objects.create(name="Outsiplou", org_unit_type=cls.country_type)
        cls.campaign = Campaign.objects.create(
            obr_name="Outsiplou-2024", account=cls.account, initial_org_unit=cls.country
        )
        cls.vaccine_type = "mOPV2"
        cls.other_campaign = Campaign.objects.create(obr_name="Not the expected result", account=cls.other_account)
        cls.vrf = VaccineRequestForm.objects.create(
            campaign=cls.campaign,
            date_vrf_signature=timezone.now().date(),
            date_vrf_reception=timezone.now().date(),
            date_dg_approval=timezone.now().date(),
            quantities_ordered_in_doses=1000,
            vaccine_type=cls.vaccine_type,
        )

        cls.round_1 = Round.objects.create(
            campaign=cls.campaign, number=1, started_at=date(2022, 1, 1), ended_at=date(2022, 1, 10)
        )
        cls.round_2 = Round.objects.create(
            campaign=cls.campaign, number=2, started_at=date(2022, 2, 1), ended_at=date(2022, 2, 10)
        )

        cls.vrf.rounds.set([cls.round_1, cls.round_2])
        cls.other_vrf = VaccineRequestForm.objects.create(
            campaign=cls.other_campaign,
            date_vrf_signature=timezone.now().date(),
            date_vrf_reception=timezone.now().date(),
            date_dg_approval=timezone.now().date(),
            quantities_ordered_in_doses=1000,
            vaccine_type=cls.vaccine_type,
        )
        cls.other_vrf.rounds.set([])
        cls.pre_alert = VaccinePreAlert.objects.create(
            request_form=cls.vrf, date_pre_alert_reception=timezone.now().date(), doses_per_vial=20
        )
        cls.other_pre_alert = VaccinePreAlert.objects.create(
            request_form=cls.other_vrf, date_pre_alert_reception=timezone.now().date(), doses_per_vial=20
        )
        cls.arrival_report = VaccineArrivalReport.objects.create(
            request_form=cls.vrf, arrival_report_date=timezone.now().date(), doses_received=1000, doses_per_vial=20
        )
        cls.other_arrival_report = VaccineArrivalReport.objects.create(
            request_form=cls.other_vrf,
            arrival_report_date=timezone.now().date(),
            doses_received=1000,
            doses_per_vial=20,
        )

        cls.vaccine_stock = VaccineStock.objects.create(
            country=cls.country, vaccine=cls.vaccine_type, account=cls.account
        )

        cls.form_a = OutgoingStockMovement.objects.create(
            campaign=cls.campaign,
            vaccine_stock=cls.vaccine_stock,
            report_date=timezone.now().date(),
            form_a_reception_date=date(2022, 2, 2),
            usable_vials_used=100,
            doses_per_vial=20,
        )

        cls.destruction_report = DestructionReport.objects.create(
            vaccine_stock=cls.vaccine_stock,
            rrt_destruction_report_reception_date=date(2022, 2, 9),
            destruction_report_date=timezone.now().date(),
            unusable_vials_destroyed=10,
            action="destroyed",
            doses_per_vial=20,
        )

    def test_user_has_permission_vrf(self):
        self.client.force_authenticate(self.unauthorized_user)
        response = self.client.get(self.vrf_url)
        self.assertJSONResponse(response, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.authorized_user_read)
        response = self.client.get(self.vrf_url)
        self.assertJSONResponse(response, status.HTTP_200_OK)

    def test_user_has_permission_pre_alert(self):
        self.client.force_authenticate(self.unauthorized_user)
        response = self.client.get(self.pre_alerts_url)
        self.assertJSONResponse(response, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.authorized_user_read)
        response = self.client.get(self.pre_alerts_url)
        self.assertJSONResponse(response, status.HTTP_200_OK)

    def test_user_has_permission_arrival_reports(self):
        self.client.force_authenticate(self.unauthorized_user)
        response = self.client.get(self.arrival_reports_url)
        self.assertJSONResponse(response, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.authorized_user_read)
        response = self.client.get(self.arrival_reports_url)
        self.assertJSONResponse(response, status.HTTP_200_OK)
        # uncomment when write permission is effectively read-write
        # self.client.force_authenticate(self.authorized_user_write)
        # response = self.client.get(self.arrival_reports_url)
        # self.assertJSONResponse(response, status.HTTP_200_OK)

    def test_vrf_filters_by_account(self):
        self.client.force_authenticate(self.authorized_user_read)
        response = self.client.get(self.vrf_url)
        jr = self.assertJSONResponse(response, status.HTTP_200_OK)
        results = jr["results"]
        self.assertEqual(len(results), 1)
        vrf = results[0]
        self.assertEqual(vrf["obr_name"], self.campaign.obr_name)

    def test_vrf_new_fields(self):
        self.client.force_authenticate(self.authorized_user_read)

        response = self.client.get(self.vrf_url)

        jr = self.assertJSONResponse(response, status.HTTP_200_OK)
        results = jr["results"]
        self.assertEqual(len(results), 1)
        vrf = results[0]
        self.assertEqual(vrf["obr_name"], self.campaign.obr_name)
        self.assertIn("stock_in_hand", vrf)
        self.assertIn("form_a_reception_date", vrf)
        self.assertIn("destruction_report_reception_date", vrf)

        # Check if the dates match with the created ArrivalReport and DestructionReport
        self.assertEqual(vrf["form_a_reception_date"], str(self.form_a.form_a_reception_date))
        self.assertEqual(
            vrf["destruction_report_reception_date"], str(self.destruction_report.rrt_destruction_report_reception_date)
        )

    def test_pre_alerts_filters_by_account(self):
        self.client.force_authenticate(self.authorized_user_read)
        response = self.client.get(self.pre_alerts_url)
        jr = self.assertJSONResponse(response, status.HTTP_200_OK)
        results = jr["results"]
        self.assertEqual(len(results), 1)
        pre_alert = results[0]
        self.assertEqual(pre_alert["request_form"], self.vrf.pk)

    def test_arrival_reports_filters_by_account(self):
        self.client.force_authenticate(self.authorized_user_read)
        response = self.client.get(self.arrival_reports_url)
        jr = self.assertJSONResponse(response, status.HTTP_200_OK)
        results = jr["results"]
        self.assertEqual(len(results), 1)
        arrival_report = results[0]
        self.assertEqual(arrival_report["request_form"], self.vrf.pk)

    def test_vrf_correct_dates_with_multiple_entries(self):
        self.client.force_authenticate(self.authorized_user_read)

        # Create another campaign and associated VaccineRequestForm, VaccinePreAlert, and VaccineArrivalReport
        new_campaign = Campaign.objects.create(
            obr_name="NewCampaign-2024",
            account=self.account,
            initial_org_unit=self.country,
            separate_scopes_per_round=True,
        )

        new_vrf = VaccineRequestForm.objects.create(
            campaign=new_campaign,
            date_vrf_signature=timezone.now().date(),
            date_vrf_reception=timezone.now().date(),
            date_dg_approval=timezone.now().date(),
            quantities_ordered_in_doses=2000,
            vaccine_type=self.vaccine_type,
        )
        new_vrf_round_1 = Round.objects.create(
            campaign=new_campaign, number=1, started_at=date(2023, 1, 1), ended_at=date(2023, 1, 10)
        )

        jedi_squad = m.OrgUnitType.objects.create(
            name="Jedi Squad", short_name="Jds", organization=self.account.organization
        )

        district_1 = OrgUnit.objects.create(
            id=5460, name="district 1", org_unit_type=jedi_squad, version=self.account.default_version
        )

        org_units_group_1 = m.Group.objects.create(name="group_1")
        org_units_group_1.org_units.add(district_1)
        org_units_group_1.save()

        RoundScope.objects.create(vaccine=self.vaccine_type, round=new_vrf_round_1, group=org_units_group_1)

        new_vrf_round_2 = Round.objects.create(
            campaign=new_campaign, number=2, started_at=date(2024, 1, 1), ended_at=date(2024, 1, 10)
        )
        new_vrf.rounds.set([new_vrf_round_1, new_vrf_round_2])
        VaccinePreAlert.objects.create(
            request_form=new_vrf, date_pre_alert_reception=timezone.now().date(), doses_per_vial=20
        )
        VaccineArrivalReport.objects.create(
            request_form=new_vrf, arrival_report_date=timezone.now().date(), doses_received=2000, doses_per_vial=20
        )

        # Should appear only in 2nd VRF
        new_forma = OutgoingStockMovement.objects.create(
            campaign=new_campaign,
            vaccine_stock=self.vaccine_stock,
            report_date=timezone.now().date(),
            form_a_reception_date=date(2024, 2, 1),
            usable_vials_used=60,
            doses_per_vial=20,
        )

        DestructionReport.objects.create(
            vaccine_stock=self.vaccine_stock,
            rrt_destruction_report_reception_date=date(2023, 3, 3),
            destruction_report_date=date(2023, 3, 3),
            unusable_vials_destroyed=6,
            action="destroyed",
            doses_per_vial=20,
        )

        last_dr = DestructionReport.objects.create(
            vaccine_stock=self.vaccine_stock,
            rrt_destruction_report_reception_date=date(2024, 2, 15),
            destruction_report_date=date(2024, 2, 15),
            unusable_vials_destroyed=6,
            action="destroyed",
            doses_per_vial=20,
        )

        response = self.client.get(self.vrf_url)
        jr = self.assertJSONResponse(response, status.HTTP_200_OK)
        results = jr["results"]
        self.assertEqual(len(results), 2)
        vrf1 = results[0]

        # Check if the latest dates are returned
        self.assertEqual(vrf1["id"], self.vrf.id)
        self.assertEqual(vrf1["form_a_reception_date"], str(self.form_a.form_a_reception_date))
        self.assertEqual(
            vrf1["destruction_report_reception_date"],
            str(self.destruction_report.rrt_destruction_report_reception_date),
        )

        vrf2 = results[1]

        # Check if the latest dates are returned
        self.assertEqual(vrf2["id"], new_vrf.id)
        self.assertEqual(vrf2["form_a_reception_date"], str(new_forma.form_a_reception_date))
        self.assertEqual(vrf2["destruction_report_reception_date"], str(last_dr.rrt_destruction_report_reception_date))

    # The destruction report window of a VRF closes when the next campaign using the same vaccine
    # starts. The VRF campaign's first round starts on 2022-01-01 and the later campaigns on
    # 2022-03-01, so the first report below is inside the window and the second one isn't.
    IN_WINDOW_REPORT_DATE = date(2022, 2, 15)
    AFTER_WINDOW_REPORT_DATE = date(2022, 3, 15)

    def create_vrf_with_destruction_reports(self, vaccine):
        """A VRF of `self.campaign`, its stock, and a destruction report on each side of 2022-03-01."""
        vrf = VaccineRequestForm.objects.create(
            campaign=self.campaign,
            date_vrf_signature=timezone.now().date(),
            date_vrf_reception=timezone.now().date(),
            date_dg_approval=timezone.now().date(),
            quantities_ordered_in_doses=1000,
            vaccine_type=vaccine,
        )
        vrf.rounds.set([self.round_1, self.round_2])
        stock = VaccineStock.objects.create(country=self.country, vaccine=vaccine, account=self.account)
        for reception_date in [self.IN_WINDOW_REPORT_DATE, self.AFTER_WINDOW_REPORT_DATE]:
            DestructionReport.objects.create(
                vaccine_stock=stock,
                rrt_destruction_report_reception_date=reception_date,
                destruction_report_date=reception_date,
                unusable_vials_destroyed=5,
                action="destroyed",
                doses_per_vial=5,
            )
        return vrf

    def create_later_campaign(self, obr_name, vaccine, *, separate_scopes_per_round=False):
        """A campaign of the same country starting on 2022-03-01, with one campaign or round scope.
        The scope group holds an org unit: the campaign vaccine lists ignore empty scopes."""
        campaign = Campaign.objects.create(
            obr_name=obr_name,
            account=self.account,
            initial_org_unit=self.country,
            separate_scopes_per_round=separate_scopes_per_round,
        )
        round = Round.objects.create(
            campaign=campaign, number=1, started_at=date(2022, 3, 1), ended_at=date(2022, 3, 10)
        )
        district_type, _ = OrgUnitType.objects.get_or_create(
            name="district", defaults={"short_name": "dis", "organization": self.account.organization}
        )
        district = OrgUnit.objects.create(
            name=f"{obr_name} district", org_unit_type=district_type, version=self.source_version_1
        )
        group = m.Group.objects.create(name=f"{obr_name} scope")
        group.org_units.add(district)
        if separate_scopes_per_round:
            RoundScope.objects.create(round=round, vaccine=vaccine, group=group)
        else:
            CampaignScope.objects.create(campaign=campaign, vaccine=vaccine, group=group)
        return campaign

    def get_destruction_report_reception_dates(self):
        response = self.client.get(self.vrf_url)
        received = self.assertJSONResponse(response, status.HTTP_200_OK)
        return {result["id"]: result["destruction_report_reception_date"] for result in received["results"]}

    def test_vrf_destruction_report_window_is_closed_by_a_combined_campaign(self):
        """A `nOPV2 & bOPV` campaign uses both the nOPV2 and the bOPV vaccines, so it closes the
        window of a VRF of either one."""
        self.client.force_authenticate(self.authorized_user_read)
        vrfs = {vaccine: self.create_vrf_with_destruction_reports(vaccine) for vaccine in ["nOPV2", "bOPV"]}
        self.create_later_campaign("nOPV2-bOPV-follow-up", "nOPV2 & bOPV")

        received = self.get_destruction_report_reception_dates()

        for vaccine, vrf in vrfs.items():
            with self.subTest(vaccine=vaccine):
                self.assertEqual(str(self.IN_WINDOW_REPORT_DATE), received[vrf.id])

    def test_vrf_destruction_report_window_is_closed_by_a_round_scope(self):
        self.client.force_authenticate(self.authorized_user_read)
        nopv2_vrf = self.create_vrf_with_destruction_reports("nOPV2")
        self.create_later_campaign("nOPV2-bOPV-rounds", "nOPV2 & bOPV", separate_scopes_per_round=True)

        received = self.get_destruction_report_reception_dates()

        self.assertEqual(str(self.IN_WINDOW_REPORT_DATE), received[nopv2_vrf.id])

    def test_vrf_destruction_report_window_stays_open_after_a_campaign_using_another_vaccine(self):
        self.client.force_authenticate(self.authorized_user_read)
        nopv2_vrf = self.create_vrf_with_destruction_reports("nOPV2")
        self.create_later_campaign("mOPV2-follow-up", "mOPV2")

        received = self.get_destruction_report_reception_dates()

        self.assertEqual(str(self.AFTER_WINDOW_REPORT_DATE), received[nopv2_vrf.id])

    def test_an_unknown_stored_value_raises(self):
        """The dashboard reads `campaign.single_vaccines_extended_list`, which parses stored scope
        values strictly: a value outside the choices is a data error, not something to skip."""
        self.client.force_authenticate(self.authorized_user_read)
        self.create_vrf_with_destruction_reports("nOPV2")
        self.create_later_campaign("unknown-follow-up", "mOPV2 & bOPV")

        with self.assertRaises(ValueError):
            self.client.get(self.vrf_url)
