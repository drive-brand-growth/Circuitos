#!/usr/bin/env python3
"""Documented conversation smoke-test body must not 500 for a missing contact_id."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import ghl_conversation_agent
from ghl_conversation_agent import conversation_api


SMOKE_TEST_BODY = {
    "contact_name": "Test User",
    "contact_phone": "+15551234567",
    "lpr_score": 70,
    "message": "Too expensive",
    "business_context": "licensing",
    "channel": "sms",
}


class ConversationContactIdTests(unittest.TestCase):
    def test_documented_smoke_body_without_contact_id_is_accepted(self):
        fake_result = {
            "response": "I hear you on price.",
            "detected_objection": {"objection_type": "price"},
            "awareness_assessment": {"awareness_level": 3},
            "handoff_decision": {
                "handoff_score": 20,
                "handoff_urgency": "low",
                "handoff_reason": "Bot handling well",
            },
            "framework_used": "value-equation",
            "next_action": "wait_for_reply",
            "update_contact_fields": {"awareness_level": 3},
        }
        with patch.object(ghl_conversation_agent, "handle_conversation", return_value=fake_result) as handler:
            result = conversation_api(SMOKE_TEST_BODY)

        self.assertEqual(result["response"], "I hear you on price.")
        state = handler.call_args.kwargs["conversation_state"]
        self.assertEqual(state.contact_id, "+15551234567")
        self.assertEqual(state.contact_name, "Test User")
        self.assertEqual(state.contact_phone, "+15551234567")


if __name__ == "__main__":
    unittest.main()
