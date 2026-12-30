"""Structured ranking with deterministic fallback."""

import logging
import os

from app.config import setting

logger = logging.getLogger(__name__)


class Planner:
    def __init__(self, provider=None):
        self.model = None
        provider = provider or setting("PROVIDER", "groq")
        self.provider = provider
        try:
            if provider == "groq" and os.getenv("GROQ_API_KEY"):
                from langchain_groq import ChatGroq

                self.model = ChatGroq(
                    model=setting("GROQ_MODEL", "openai/gpt-oss-20b"),
                    timeout=4,
                    max_retries=0,
                )
            if provider == "gemini" and os.getenv("GEMINI_API_KEY"):
                from langchain_google_genai import ChatGoogleGenerativeAI

                self.model = ChatGoogleGenerativeAI(
                    model=setting("GEMINI_MODEL") or "gemini-3.1-flash-lite",
                    api_key=os.environ["GEMINI_API_KEY"],
                    timeout=12,
                    max_retries=0,
                )
        except Exception as error:  # noqa: BLE001 - optional provider SDKs raise distinct exceptions
            logger.warning("Waymark provider setup failed (%s)", type(error).__name__)

    def choose(self, fallback, prompt, valid):
        if self.model is not None:
            try:
                options = {"method": "json_schema"} if self.provider == "gemini" else {}
                response = self.model.with_structured_output(
                    type(fallback), **options
                ).invoke(prompt)
                value = type(fallback).model_validate(response)
                if valid(value):
                    return value, "provider"
            except Exception as error:  # noqa: BLE001 - optional provider SDKs raise distinct exceptions
                logger.warning("Waymark ranking fallback (%s)", type(error).__name__)
        return fallback, "fallback"
