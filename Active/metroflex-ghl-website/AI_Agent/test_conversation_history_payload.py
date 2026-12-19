"""Documented conversation payloads must not 500 before a bot reply."""

from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(__file__))

import ghl_conversation_agent as conv


DOCUMENTED_PAYLOAD = {
    "contact_id": "ghl_xyz123",
    "contact_name": "John Doe",
    "contact_phone": "+15551234567",
    "lpr_score": 72,
    "message": "Sounds good but I need to talk to my wife first",
    "conversation_history": [
        {"sender": "bot", "content": "Hi John! Are you interested in licensing?"},
        {"sender": "lead", "content": "Yes, tell me more"},
    ],
    "business_context": "licensing",
    "channel": "sms",
}


def _fake_handle(conversation_state, new_message, channel="sms"):
    return {
        "response": "That makes total sense.",
        "detected_objection": {
            "objection_type": "authority",
            "confidence": 95,
            "sentiment": "curious",
            "urgency_level": "medium",
        },
        "awareness_assessment": {"awareness_level": 4},
        "handoff_decision": {
            "handoff_score": 40,
            "handoff_urgency": "medium",
            "handoff_reason": "Authority objection (multi-stakeholder decision)",
        },
        "framework_used": "hook-story-offer",
        "next_action": "send_response",
        "update_contact_fields": {
            "awareness_level": 4,
            "last_objection": "authority",
            "handoff_score": 40,
            "conversation_turn_count": len(conversation_state.message_history) + 1,
            "last_bot_response": "That makes total sense.",
        },
    }


class ConversationHistoryPayloadTests(unittest.TestCase):
    def test_documented_history_without_timestamps_builds_state(self):
        history = conv._history_from_request(DOCUMENTED_PAYLOAD["conversation_history"])
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0].sender, "bot")
        self.assertEqual(history[1].content, "Yes, tell me more")
        self.assertIsInstance(history[0].timestamp, datetime)

    def test_explicit_timestamp_is_preserved(self):
        history = conv._history_from_request(
            [
                {
                    "timestamp": "2026-05-15T12:00:00",
                    "sender": "lead",
                    "content": "Tell me more",
                }
            ]
        )
        self.assertEqual(history[0].timestamp, datetime(2026, 5, 15, 12, 0, 0))

    def test_zulu_timestamp_parses(self):
        parsed = conv._parse_history_timestamp("2026-05-15T12:00:00Z")
        self.assertEqual(parsed.year, 2026)
        self.assertEqual(parsed.month, 5)
        self.assertEqual(parsed.day, 15)

    @patch.object(conv, "handle_conversation", side_effect=_fake_handle)
    def test_documented_payload_returns_bot_reply(self, _mock_handle):
        result = conv.conversation_api(DOCUMENTED_PAYLOAD)
        self.assertEqual(result["response"], "That makes total sense.")
        self.assertTrue(result["send_response"])
        self.assertFalse(result["trigger_handoff"])
        _mock_handle.assert_called_once()
        state = _mock_handle.call_args.kwargs["conversation_state"]
        self.assertEqual(len(state.message_history), 2)
        self.assertEqual(state.contact_id, "ghl_xyz123")

    @patch.object(conv, "handle_conversation", side_effect=_fake_handle)
    def test_history_with_timestamps_still_works(self, _mock_handle):
        payload = dict(DOCUMENTED_PAYLOAD)
        payload["conversation_history"] = [
            {
                "timestamp": "2026-05-15T12:00:00",
                "sender": "bot",
                "content": "Hi John!",
            }
        ]
        result = conv.conversation_api(payload)
        self.assertEqual(result["response"], "That makes total sense.")
        state = _mock_handle.call_args.kwargs["conversation_state"]
        self.assertEqual(state.message_history[0].timestamp, datetime(2026, 5, 15, 12, 0, 0))

    @patch.object(conv, "handle_conversation", side_effect=_fake_handle)
    def test_flask_route_accepts_documented_payload(self, _mock_handle):
        import unified_api_server as api

        client = api.app.test_client()
        resp = client.post("/api/conversation/handle", json=DOCUMENTED_PAYLOAD)
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["response"], "That makes total sense.")
        self.assertTrue(body["send_response"])
        _mock_handle.assert_called_once()


if __name__ == "__main__":
    unittest.main()
