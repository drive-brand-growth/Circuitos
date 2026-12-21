#!/usr/bin/env python3
"""
MetroFlex Events Chat Agent

Answers competitor, spectator, vendor, and sponsor questions from the
events knowledge base and prepares a GHL payload for high-intent leads.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from openai import OpenAI

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DEFAULT_KB_PATH = "METROFLEX_EVENTS_KB_V3_EVENTS_ONLY.json"

HIGH_INTENT_KEYWORDS = (
    "sponsor",
    "sponsorship",
    "vendor booth",
    "vendor",
    "booth",
    "exhibitor",
    "register",
    "compete",
    "sign up",
    "buy tickets",
    "tickets",
    "how much",
)


class EventsAgent:
    """Events Q&A + high-intent lead capture for the unified API server."""

    def __init__(self, openai_api_key: Optional[str], knowledge_base_path: str = DEFAULT_KB_PATH):
        self.api_key = openai_api_key
        self._client: Optional[OpenAI] = None
        self.knowledge_base = self._load_knowledge_base(knowledge_base_path)
        self.model = "gpt-4o-mini"
        self.high_intent_keywords = self._collect_high_intent_keywords()

    def _get_openai_client(self) -> OpenAI:
        if self._client is None:
            if not self.api_key:
                raise ValueError("OPENAI_API_KEY not provided")
            self._client = OpenAI(api_key=self.api_key)
        return self._client

    def _load_knowledge_base(self, path: str) -> Dict[str, Any]:
        with open(path, "r") as handle:
            kb = json.load(handle)
        if not isinstance(kb, dict) or "metroflex_events" not in kb:
            raise ValueError(f"Events knowledge base missing metroflex_events: {path}")
        return kb

    def _collect_high_intent_keywords(self) -> tuple[str, ...]:
        keywords = list(HIGH_INTENT_KEYWORDS)
        triggers = self.knowledge_base.get("high_intent_triggers") or {}
        if isinstance(triggers, dict):
            for values in triggers.values():
                if isinstance(values, list):
                    keywords.extend(str(item).lower() for item in values if item)
        # Preserve order while dropping duplicates.
        seen = set()
        unique = []
        for keyword in keywords:
            lowered = keyword.lower()
            if lowered not in seen:
                seen.add(lowered)
                unique.append(lowered)
        return tuple(unique)

    def detect_high_intent(self, query: str) -> bool:
        query_lower = query.lower()
        return any(keyword in query_lower for keyword in self.high_intent_keywords)

    def generate_response(self, query: str, lead_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        high_intent = self.detect_high_intent(query)
        system_prompt = f"""You are the MetroFlex Events assistant for metroflexevents.com.

Answer competitor registration, spectator tickets, vendor booths, and sponsorship questions using ONLY this knowledge base. If a fact is not in the knowledge base, say you do not have it and point the visitor to Brian Dobson.

KNOWLEDGE BASE:
{json.dumps(self.knowledge_base, indent=2)}

TONE: Helpful, specific, and concise. Include dates, prices, and registration or ticketing URLs when they are in the knowledge base.
"""
        response = self._get_openai_client().chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query},
            ],
            temperature=0.4,
            max_tokens=700,
        )
        ai_response = response.choices[0].message.content

        result: Dict[str, Any] = {
            "response": ai_response,
            "high_intent": high_intent,
        }

        contact = lead_data if isinstance(lead_data, dict) else {}
        email = str(contact.get("email") or "").strip()
        phone = str(contact.get("phone") or "").strip()
        name = str(contact.get("name") or "").strip()
        if high_intent and (email or phone):
            result["ghl_payload"] = {
                "contact": {
                    "name": name or "Unknown",
                    "email": email,
                    "phone": phone,
                    "tags": ["MetroFlex Events", "High Intent"],
                    "custom_fields": {
                        "lead_source": "Events AI Chat",
                        "last_query": query,
                    },
                },
                "alert": {
                    "type": "events_lead",
                    "message": f"High-intent events inquiry from {name or email or phone}: {query}",
                },
            }

        return result
