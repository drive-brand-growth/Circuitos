#!/usr/bin/env python3
"""Events chat must answer documented queries and capture high-intent leads."""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.chdir(os.path.dirname(os.path.abspath(__file__)))

from events_agent import EventsAgent
import unified_api_server


PLACEHOLDER = "Events agent endpoint - integrate existing metroflex_ai_agent_enhanced.py"


class _FakeCompletions:
    def create(self, **kwargs):
        user_message = kwargs["messages"][-1]["content"]
        system_prompt = kwargs["messages"][0]["content"]
        if "METROFLEX EVENTS ONLY" not in system_prompt and "metroflex_events" not in system_prompt:
            raise AssertionError("events knowledge base was not provided to the model")
        if "vendor booth" in user_message.lower():
            text = "Standard vendor booths are $500. Premium booths are $1,200."
        elif "next MetroFlex event" in user_message:
            text = "The next event is the Texas Legends Championship on March 28, 2026 in Arlington, TX."
        else:
            text = "MetroFlex hosts NPC championships in Texas."
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


class _FakeClient:
    def __init__(self):
        self.chat = SimpleNamespace(completions=_FakeCompletions())


class EventsChatTests(unittest.TestCase):
    def setUp(self):
        self.agent = EventsAgent(
            openai_api_key="test-key",
            knowledge_base_path="METROFLEX_EVENTS_KB_V3_EVENTS_ONLY.json",
        )
        self.agent._client = _FakeClient()
        unified_api_server.events_agent = self.agent
        self.client = unified_api_server.app.test_client()

    def test_deploy_query_is_answered_from_events_kb(self):
        result = self.agent.generate_response("When is the next MetroFlex event?")
        self.assertNotEqual(result["response"], PLACEHOLDER)
        self.assertIn("Texas Legends Championship", result["response"])
        self.assertIn("March 28, 2026", result["response"])

    def test_vendor_booth_query_is_high_intent_and_builds_ghl_payload(self):
        result = self.agent.generate_response(
            "How much is a vendor booth?",
            {"name": "FitSupps Inc", "email": "vendors@fitsupps.com"},
        )
        self.assertTrue(result["high_intent"])
        self.assertIn("$500", result["response"])
        self.assertEqual(result["ghl_payload"]["contact"]["email"], "vendors@fitsupps.com")
        self.assertEqual(result["ghl_payload"]["contact"]["name"], "FitSupps Inc")

    def test_flask_deploy_body_returns_real_answer(self):
        response = self.client.post(
            "/api/events/chat",
            json={"query": "When is the next MetroFlex event?"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertNotEqual(payload["response"], PLACEHOLDER)
        self.assertIn("Texas Legends Championship", payload["response"])

    def test_flask_world_class_vendor_body_posts_lead(self):
        with patch.object(unified_api_server, "send_to_ghl", return_value=True) as send:
            response = self.client.post(
                "/api/events/chat",
                json={
                    "query": "How much is a vendor booth?",
                    "lead_data": {
                        "name": "FitSupps Inc",
                        "email": "vendors@fitsupps.com",
                    },
                },
            )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["high_intent"])
        self.assertTrue(payload["ghl_sent"])
        send.assert_called_once()
        self.assertEqual(send.call_args[0][0]["contact"]["email"], "vendors@fitsupps.com")

    def test_missing_query_is_rejected(self):
        response = self.client.post("/api/events/chat", json={})
        self.assertEqual(response.status_code, 400)

    def test_health_reports_events_agent(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["agents"]["events"])


if __name__ == "__main__":
    unittest.main()
