"""WORLD_CLASS chat bodies must score and prepare a GHL payload.

POST /api/licensing/chat and POST /api/gym/chat examples in
WORLD_CLASS_GHL_AGENTS_COMPLETE.md omit fields the dataclasses required
and, on the gym path, send fitness_goal. Construction raised TypeError
after the model call, the route returned 500, and the lead never posted.
"""

import json
import os
import tempfile
import unittest


class _Message:
    content = "Thanks for your interest."


class _Choice:
    message = _Message()


class _Completion:
    choices = [_Choice()]


class _Completions:
    def create(self, **kwargs):
        return _Completion()


class _Chat:
    completions = _Completions()


class _Client:
    chat = _Chat()


def _write_kb(key):
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump({key: {}}, handle)
    handle.close()
    return handle.name


WORLD_CLASS_LICENSING = {
    "name": "Sarah Johnson",
    "email": "sarah@fitnessfirst.com",
    "phone": "+15551234567",
    "liquid_capital": 180000,
    "industry_experience_years": 5,
    "existing_gym": False,
    "location": "Austin, TX",
    "passion_score": 9,
}

WORLD_CLASS_GYM = {
    "name": "Mike Torres",
    "email": "mike@example.com",
    "phone": "+15559876543",
    "fitness_goal": "Build muscle",
    "commitment_level": 9,
    "budget": 2500,
}


class WorldClassChatPayloadTest(unittest.TestCase):
    def setUp(self):
        self._kb_paths = []

    def tearDown(self):
        for path in self._kb_paths:
            if os.path.exists(path):
                os.remove(path)

    def _kb(self, key):
        path = _write_kb(key)
        self._kb_paths.append(path)
        return path

    def test_world_class_licensing_body_scores_and_prepares_ghl(self):
        from licensing_agent import LicensingQualificationAgent

        agent = LicensingQualificationAgent("test-key", self._kb("metroflex_licensing"))
        agent._get_openai_client = lambda: _Client()

        result = agent.generate_response(
            "I want to open a MetroFlex gym in Austin",
            dict(WORLD_CLASS_LICENSING),
        )

        score = result["qualification_score"]
        self.assertGreaterEqual(score["total_score"], 70)
        self.assertTrue(score["send_to_ghl"])
        self.assertEqual(result["ghl_payload"]["contact"]["email"], "sarah@fitnessfirst.com")
        self.assertEqual(result["ghl_payload"]["opportunity"]["value"], 60000)

    def test_world_class_gym_body_recommends_founders_and_prepares_ghl(self):
        from gym_member_agent import GymMemberOnboardingAgent

        agent = GymMemberOnboardingAgent("test-key", self._kb("metroflex_gym_miami"))
        agent._get_openai_client = lambda: _Client()

        result = agent.generate_response(
            "How much is a membership?",
            dict(WORLD_CLASS_GYM),
        )

        self.assertEqual(result["recommendation"]["tier"], "Founder's Membership")
        self.assertEqual(result["ghl_payload"]["contact"]["email"], "mike@example.com")
        self.assertEqual(result["ghl_payload"]["opportunity"]["value"], 2500)

    def test_extra_ghl_contact_keys_do_not_crash_licensing(self):
        from licensing_agent import licensing_lead_from_payload

        payload = dict(WORLD_CLASS_LICENSING)
        payload["contact_id"] = "ghl_xyz123"
        payload["tags"] = ["licensing-lead"]
        lead = licensing_lead_from_payload(
            payload, "I want to open a MetroFlex gym in Austin"
        )
        self.assertEqual(lead.existing_gym_sqft, 0)
        self.assertEqual(lead.email, "sarah@fitnessfirst.com")

    def test_explicit_sqft_and_frequency_are_kept(self):
        from licensing_agent import licensing_lead_from_payload
        from gym_member_agent import member_prospect_from_payload

        licensing = dict(WORLD_CLASS_LICENSING)
        licensing["existing_gym"] = True
        licensing["existing_gym_sqft"] = 4500
        lead = licensing_lead_from_payload(licensing, "rebrand my gym")
        self.assertEqual(lead.existing_gym_sqft, 4500)

        gym = dict(WORLD_CLASS_GYM)
        gym["workout_frequency"] = "daily"
        gym["location"] = "Miami, FL"
        prospect = member_prospect_from_payload(gym, "How much is a membership?")
        self.assertEqual(prospect.workout_frequency, "daily")
        self.assertEqual(prospect.location, "Miami, FL")

    def test_flask_world_class_licensing_returns_200(self):
        import unified_api_server as srv

        if srv.licensing_agent is None:
            self.skipTest("licensing agent failed to initialize")
        srv.licensing_agent._get_openai_client = lambda: _Client()
        client = srv.app.test_client()
        response = client.post(
            "/api/licensing/chat",
            json={
                "query": "I want to open a MetroFlex gym in Austin",
                "lead_data": dict(WORLD_CLASS_LICENSING),
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["qualification_score"]["send_to_ghl"])
        self.assertIn("ghl_sent", body)

    def test_flask_world_class_gym_returns_200(self):
        import unified_api_server as srv

        if srv.gym_agent is None:
            self.skipTest("gym agent failed to initialize")
        srv.gym_agent._get_openai_client = lambda: _Client()
        client = srv.app.test_client()
        response = client.post(
            "/api/gym/chat",
            json={
                "query": "How much is a membership?",
                "prospect_data": dict(WORLD_CLASS_GYM),
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["recommendation"]["tier"], "Founder's Membership")
        self.assertIn("ghl_sent", body)


if __name__ == "__main__":
    unittest.main()
