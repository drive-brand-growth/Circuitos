"""The published chat contracts omit `query` inside lead/prospect data.

POST /api/licensing/chat and POST /api/gym/chat send the utterance as a
top-level `query`. The dataclasses used to require that same field on the
nested object, so the documented body raised TypeError after the model
call. The route then returned 500 and never posted the lead to GHL.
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


class ChatLeadPayloadTest(unittest.TestCase):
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

    def test_documented_licensing_payload_scores_and_prepares_ghl(self):
        from licensing_agent import LicensingQualificationAgent

        agent = LicensingQualificationAgent("test-key", self._kb("metroflex_licensing"))
        agent._get_openai_client = lambda: _Client()

        # Body from WARP_DEPLOYMENT_COMPLETE.md — no nested query.
        result = agent.generate_response(
            "I want to open a MetroFlex gym in Austin",
            {
                "name": "John Smith",
                "email": "john@example.com",
                "phone": "555-1234",
                "liquid_capital": 180000,
                "industry_experience_years": 5,
                "existing_gym": False,
                "existing_gym_sqft": 0,
                "location": "Austin, TX",
                "passion_score": 9,
            },
        )

        self.assertEqual(result["response"], "Thanks for your interest.")
        score = result["qualification_score"]
        self.assertGreaterEqual(score["total_score"], 70)
        self.assertTrue(score["send_to_ghl"])
        self.assertEqual(result["ghl_payload"]["contact"]["email"], "john@example.com")
        self.assertIn("Licensing - Hot Lead", result["ghl_payload"]["contact"]["tags"])

    def test_documented_gym_payload_recommends_and_prepares_ghl(self):
        from gym_member_agent import GymMemberOnboardingAgent

        agent = GymMemberOnboardingAgent("test-key", self._kb("metroflex_gym_miami"))
        agent._get_openai_client = lambda: _Client()

        # Body from the /api/gym/chat docstring — no nested query.
        result = agent.generate_response(
            "What are your membership options?",
            {
                "name": "Sarah Johnson",
                "email": "sarah@example.com",
                "phone": "555-5678",
                "workout_frequency": "daily",
                "budget": 3000,
                "commitment_level": 9,
                "location": "Miami, FL",
            },
        )

        self.assertEqual(result["response"], "Thanks for your interest.")
        self.assertEqual(result["recommendation"]["tier"], "Founder's Membership")
        self.assertIn("founders_roi", result)
        self.assertEqual(result["ghl_payload"]["contact"]["email"], "sarah@example.com")
        self.assertEqual(result["ghl_payload"]["opportunity"]["value"], 2500)

    def test_explicit_nested_query_is_kept(self):
        from licensing_agent import LicensingLead, LicensingQualificationAgent

        agent = LicensingQualificationAgent("test-key", self._kb("metroflex_licensing"))
        agent._get_openai_client = lambda: _Client()
        captured = {}

        real_score = agent.calculate_qualification_score

        def _capture(lead):
            captured["query"] = lead.query
            return real_score(lead)

        agent.calculate_qualification_score = _capture
        agent.generate_response(
            "top-level utterance",
            {
                "name": "Jane Roe",
                "email": "jane@example.com",
                "phone": "555-0000",
                "liquid_capital": 200000,
                "industry_experience_years": 6,
                "existing_gym": True,
                "existing_gym_sqft": 4000,
                "location": "Dallas, TX",
                "passion_score": 8,
                "query": "nested utterance",
            },
        )
        self.assertEqual(captured["query"], "nested utterance")
        # Default keeps direct construction working when the chat layer
        # has not copied the utterance in yet.
        lead = LicensingLead(
            name="Jane Roe",
            email="jane@example.com",
            phone="555-0000",
            liquid_capital=200000,
            industry_experience_years=6,
            existing_gym=True,
            existing_gym_sqft=4000,
            location="Dallas, TX",
            passion_score=8,
        )
        self.assertEqual(lead.query, "")


if __name__ == "__main__":
    unittest.main()
