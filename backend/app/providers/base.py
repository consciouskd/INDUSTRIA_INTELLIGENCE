"""Model-provider abstraction ensuring zero paid-API lock-in for local dev."""

from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel

from app.schemas.health import ProviderHealth

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class ModelProvider(ABC):
    """Vendor-agnostic interface for runtime extraction and synthesis."""

    @abstractmethod
    def generate_structured(
        self, prompt: str, response_schema: type[SchemaT], context: dict[str, Any] | None = None
    ) -> SchemaT:
        """Generate a validated Pydantic response matching response_schema."""

    @abstractmethod
    def summarise_evidence(self, text: str, max_words: int = 120) -> str:
        """Summarise retrieved evidence without fabricating unsupported facts."""

    @abstractmethod
    def extract_entities(self, text: str) -> list[dict[str, str]]:
        """Extract candidate domain entities (HS code, material, company, policy)."""

    @abstractmethod
    def classify_finding(self, title: str, excerpt: str) -> dict[str, str]:
        """Classify a finding into domain category and claim_type."""

    @abstractmethod
    def health_check(self) -> ProviderHealth:
        """Return provider readiness without exposing secrets."""


class MockModelProvider(ModelProvider):
    """Deterministic local provider requiring no paid API keys."""

    def generate_structured(
        self, prompt: str, response_schema: type[SchemaT], context: dict[str, Any] | None = None
    ) -> SchemaT:
        if context:
            return response_schema.model_validate(context)
        raise ValueError(
            "MockModelProvider requires explicit fixture context for structured output."
        )

    def summarise_evidence(self, text: str, max_words: int = 120) -> str:
        words = text.split()
        if len(words) <= max_words:
            return text.strip()
        return " ".join(words[:max_words]).strip() + "..."

    def extract_entities(self, text: str) -> list[dict[str, str]]:
        return []

    def classify_finding(self, title: str, excerpt: str) -> dict[str, str]:
        return {"category": "unclassified", "claim_type": "research_result"}

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider="mock",
            status="ok",
            paid_api_required=False,
            detail="Deterministic local fixture mode active; no paid API key required.",
        )


def get_model_provider(provider_name: str) -> ModelProvider:
    """Resolve configured model provider; defaults safely to mock."""
    normalized = provider_name.strip().lower()
    if normalized == "mock":
        return MockModelProvider()
    raise ValueError(
        f"Unsupported or unconfigured AI provider '{provider_name}'. "
        "Use 'mock' for Phase 0 local development."
    )
