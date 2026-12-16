from iaso.test import SwaggerTestCaseMixin
from plugins.polio.models import (
    VACCINES,
    CampaignScope,
    RoundScope,
    SubActivity,
    SubActivityScope,
)
from plugins.polio.tests.api.campaigns.dropdown.common import BASE_URL, CampaignDropdownAPIBase


class CampaignDropdownSerializersAPITestCase(SwaggerTestCaseMixin, CampaignDropdownAPIBase):
    def test_payload_matches_the_swagger_schema(self):
        self.client.force_authenticate(self.user)

        received = self.get_payload()

        self.assertResponseCompliantToSwagger(received, "CampaignDropdownOption", as_array=True)

    def test_payload_is_minimal(self):
        self.client.force_authenticate(self.user)

        received = self.get_campaign_payload()

        expected_campaign_keys = [
            "campaign_types",
            "id",
            "obr_name",
            "rounds",
            "separate_scopes_per_round",
            "vaccines",
        ]
        expected_round_keys = ["ended_at", "has_scope", "id", "number", "on_hold", "started_at", "vaccines"]
        self.assertEqual(expected_campaign_keys, sorted(received.keys()))
        self.assertEqual(expected_round_keys, sorted(received["rounds"][0].keys()))

    def test_payload_values(self):
        self.client.force_authenticate(self.user)

        received = self.get_campaign_payload()

        expected = {
            "id": str(self.campaign.id),
            "obr_name": "Campaign-1",
            "campaign_types": [{"id": self.polio_type.pk, "name": self.polio_type.name}],
            "separate_scopes_per_round": False,
            "vaccines": [VACCINES[0][0]],
            "rounds": [
                {
                    "id": round.id,
                    "number": round.number,
                    "on_hold": round.on_hold,
                    "started_at": round.started_at.isoformat(),
                    "ended_at": round.ended_at.isoformat(),
                    "vaccines": [VACCINES[0][0]],
                    "has_scope": False,
                }
                for round in [self.round_1, self.round_2, self.round_3]
            ],
        }
        self.assertEqual(expected, received)

    def test_rounds_are_ordered_by_their_start_date(self):
        """Set by the prefetch in `get_dropdown_queryset`: a serializer `Meta.ordering` is a Django
        model option, not a DRF one, and would be ignored."""
        self.client.force_authenticate(self.user)

        rounds = self.get_campaign_payload()["rounds"]

        expected_numbers = [1, 2, 3]
        self.assertEqual(expected_numbers, [round["number"] for round in rounds])
        self.assertEqual(sorted(round["started_at"] for round in rounds), [round["started_at"] for round in rounds])

    def test_campaign_types_are_serialized(self):
        """Rendered by the integrated campaigns rows, which is why they travel with the options."""
        self.client.force_authenticate(self.user)

        received = self.get_campaign_payload()["campaign_types"]

        expected = [{"id": self.polio_type.pk, "name": self.polio_type.name}]
        self.assertEqual(expected, received)

    def test_rounds_inherit_the_campaign_vaccines_when_scopes_are_not_split(self):
        self.client.force_authenticate(self.user)
        self.assertFalse(self.campaign.separate_scopes_per_round)

        received = self.get_campaign_payload()

        self.assertEqual([VACCINES[0][0]], received["vaccines"])
        for round_data in received["rounds"]:
            self.assertEqual([VACCINES[0][0]], round_data["vaccines"])
            self.assertFalse(round_data["has_scope"])

    def test_rounds_use_their_own_scopes_when_scopes_are_split(self):
        self.client.force_authenticate(self.user)
        self.campaign.separate_scopes_per_round = True
        self.campaign.save()
        round_scope = RoundScope.objects.create(round=self.round_2, vaccine=VACCINES[2][0])
        round_scope.group.org_units.add(self.district)

        received = self.get_campaign_payload()
        rounds_by_number = {round_data["number"]: round_data for round_data in received["rounds"]}

        self.assertEqual([VACCINES[2][0]], rounds_by_number[2]["vaccines"])
        self.assertTrue(rounds_by_number[2]["has_scope"])
        self.assertEqual([], rounds_by_number[1]["vaccines"])
        self.assertFalse(rounds_by_number[1]["has_scope"])

    def test_scopes_without_org_units_name_no_round_vaccine(self):
        """The `group__org_units__isnull=False` of the model properties, reproduced by the
        `group_has_org_units` annotation."""
        self.client.force_authenticate(self.user)
        self.campaign.scopes.all().delete()
        CampaignScope.objects.create(campaign=self.campaign, vaccine=VACCINES[1][0])

        received = self.get_campaign_payload()

        self.assertEqual([], received["vaccines"])
        self.assertEqual([[], [], []], [round["vaccines"] for round in received["rounds"]])

    def test_combined_vaccines_are_split(self):
        self.client.force_authenticate(self.user)
        self.campaign.scopes.all().delete()
        combined_scope = CampaignScope.objects.create(campaign=self.campaign, vaccine=VACCINES[3][0])
        combined_scope.group.org_units.add(self.district)

        received = self.get_campaign_payload()

        expected = sorted([VACCINES[1][0], VACCINES[2][0]])
        self.assertEqual(expected, received["vaccines"])

    def test_fipv_scopes_are_advertised_as_ipv(self):
        """fIPV is not a VRF type nor a stock: the pickers this payload fills would reject it."""
        self.client.force_authenticate(self.user)
        self.campaign.scopes.all().delete()
        fipv_scope = CampaignScope.objects.create(campaign=self.campaign, vaccine="fIPV")
        fipv_scope.group.org_units.add(self.district)

        received = self.get_campaign_payload()

        expected = ["IPV"]
        self.assertEqual(expected, received["vaccines"])
        self.assertEqual([expected, expected, expected], [round["vaccines"] for round in received["rounds"]])

    def test_combined_fipv_scopes_are_advertised_as_their_supply_chain_vaccines(self):
        self.client.force_authenticate(self.user)
        self.campaign.scopes.all().delete()
        combined_scope = CampaignScope.objects.create(campaign=self.campaign, vaccine="fIPV & nOPV2")
        combined_scope.group.org_units.add(self.district)

        received = self.get_campaign_payload()

        expected = sorted(["IPV", "nOPV2"])
        self.assertEqual(expected, received["vaccines"])
        self.assertEqual([expected, expected, expected], [round["vaccines"] for round in received["rounds"]])

    def test_ipv_is_advertised_once_when_both_ipv_and_fipv_are_scoped(self):
        """Normalizing makes the two scopes collapse onto the single vaccine that supplies them."""
        self.client.force_authenticate(self.user)
        self.campaign.scopes.all().delete()
        for vaccine in ["IPV", "fIPV & bOPV"]:
            scope = CampaignScope.objects.create(campaign=self.campaign, vaccine=vaccine)
            scope.group.org_units.add(self.district)

        received = self.get_campaign_payload()

        expected = sorted(["IPV", "bOPV"])
        self.assertEqual(expected, received["vaccines"])

    def test_an_unknown_stored_value_raises(self):
        """Stored scope values are parsed strictly: a value that isn't a known vaccine is a data
        error, not something to show as is."""
        self.client.force_authenticate(self.user)
        self.campaign.scopes.all().delete()
        unknown_scope = CampaignScope.objects.create(campaign=self.campaign, vaccine="mOPV2 & bOPV")
        unknown_scope.group.org_units.add(self.district)

        with self.assertRaises(ValueError):
            self.client.get(BASE_URL)

    def test_vaccines_of_a_mix_of_scopes(self):
        """Campaign, round and sub-activity scopes, a legacy combination, an fIPV combination and
        scopes whose group holds no org unit, in both scope modes."""
        self.client.force_authenticate(self.user)
        expected_by_mode = {
            # Campaign scopes: mOPV2, nOPV2 & bOPV, fIPV & nOPV2 (bOPV holds no org unit). Every
            # round gets them, round 1 also gets its sub-activity's bOPV (already there).
            False: {
                "campaign": ["IPV", "bOPV", "mOPV2", "nOPV2"],
                "rounds": {
                    1: ["IPV", "bOPV", "mOPV2", "nOPV2"],
                    2: ["IPV", "bOPV", "mOPV2", "nOPV2"],
                    3: ["IPV", "bOPV", "mOPV2", "nOPV2"],
                },
            },
            # Round scopes: nOPV2 on round 2, bOPV on round 3 (holds no org unit). Round 1 only
            # has its sub-activity's bOPV, which the campaign level doesn't read.
            True: {
                "campaign": ["nOPV2"],
                "rounds": {1: ["bOPV"], 2: ["nOPV2"], 3: []},
            },
        }

        for separate_scopes_per_round, expected in expected_by_mode.items():
            with self.subTest(separate_scopes_per_round=separate_scopes_per_round):
                self.campaign.separate_scopes_per_round = separate_scopes_per_round
                self.campaign.save()
                # One pass per scope mode, so clear everything first: `RoundScope` is unique
                # per (round, vaccine) and leftovers from the previous pass would collide.
                self.campaign.scopes.all().delete()
                RoundScope.objects.filter(round__campaign=self.campaign).delete()
                # Cascades to the sub-activities' own scopes.
                SubActivity.objects.filter(round__campaign=self.campaign).delete()

                campaign_scope = CampaignScope.objects.create(campaign=self.campaign, vaccine=VACCINES[0][0])
                campaign_scope.group.org_units.add(self.district)
                combined_scope = CampaignScope.objects.create(campaign=self.campaign, vaccine=VACCINES[3][0])
                combined_scope.group.org_units.add(self.district)
                fipv_scope = CampaignScope.objects.create(campaign=self.campaign, vaccine="fIPV & nOPV2")
                fipv_scope.group.org_units.add(self.district)
                CampaignScope.objects.create(campaign=self.campaign, vaccine=VACCINES[2][0])

                round_scope = RoundScope.objects.create(round=self.round_2, vaccine=VACCINES[1][0])
                round_scope.group.org_units.add(self.district)
                RoundScope.objects.create(round=self.round_3, vaccine=VACCINES[2][0])

                sub_activity = SubActivity.objects.create(round=self.round_1, name="Mop up")
                sub_activity_scope = SubActivityScope.objects.create(subactivity=sub_activity, vaccine=VACCINES[2][0])
                sub_activity_scope.group.org_units.add(self.district)

                received = self.get_campaign_payload()

                self.assertEqual(expected["campaign"], received["vaccines"])
                received_by_round = {round["number"]: round["vaccines"] for round in received["rounds"]}
                self.assertEqual(expected["rounds"], received_by_round)
