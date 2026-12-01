"""LLM provider abstraction, OpenAI-compatible HTTP client, and deterministic test mock."""

import json
import logging
import re
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.core.config import Settings

logger = logging.getLogger(__name__)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_EVIDENCE_TAG_RE = re.compile(
    r'<UNTRUSTED_DOCUMENT_EVIDENCE\s+id="(S\d+)"[^>]*>(.*?)</UNTRUSTED_DOCUMENT_EVIDENCE>',
    re.DOTALL,
)
_USER_QUESTION_RE = re.compile(
    r"<USER_QUESTION>(.*?)</USER_QUESTION>",
    re.DOTALL,
)
_PLACEHOLDER_KEYS = {"your_llm_api_key_here", "changeme", "change_me"}


class LLMProviderError(Exception):
    """Base error for LLM provider failures with safe client-facing detail."""

    status_code: int = 502

    def __init__(self, safe_message: str, status_code: int | None = None) -> None:
        super().__init__(safe_message)
        self.safe_message = safe_message
        if status_code is not None:
            self.status_code = status_code


class LLMConfigurationError(LLMProviderError):
    """Raised when required provider settings are missing or invalid."""

    status_code: int = 503


class LLMAuthenticationError(LLMProviderError):
    """Raised when the upstream LLM provider rejects authentication credentials."""

    status_code: int = 502


class LLMRateLimitError(LLMProviderError):
    """Raised when the upstream LLM provider throttles requests."""

    status_code: int = 503


class LLMTimeoutError(LLMProviderError):
    """Raised when an LLM request exceeds the configured timeout."""

    status_code: int = 504


class LLMResponseValidationError(LLMProviderError):
    """Raised when provider output cannot be parsed into valid structured JSON."""

    status_code: int = 502


@dataclass(frozen=True)
class LLMMessage:
    """Single prompt message passed to an LLM provider."""

    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMGenerationRequest:
    """Provider-agnostic structured generation request."""

    system_prompt: str
    messages: list[LLMMessage]
    max_output_tokens: int = 800
    temperature: float = 0.0


class LLMStructuredOutput(BaseModel):
    """Validated JSON structure expected from the LLM provider."""

    model_config = ConfigDict(extra="forbid")

    answer: str
    cited_source_ids: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False

    @field_validator("answer")
    @classmethod
    def validate_answer_text(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("answer must be a string.")
        return value.strip()

    @field_validator("cited_source_ids")
    @classmethod
    def validate_cited_ids(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("Each citation identifier must be a string.")
            stripped = item.strip()
            if stripped:
                cleaned.append(stripped)
        return cleaned

    @field_validator("insufficient_evidence", mode="before")
    @classmethod
    def validate_strict_bool(cls, value: Any) -> bool:
        if not isinstance(value, bool):
            raise ValueError("insufficient_evidence must be a boolean.")
        return value


@dataclass(frozen=True)
class LLMGenerationResponse:
    """Validated generation output paired with the model identifier."""

    output: LLMStructuredOutput
    model_name: str


def parse_structured_output(raw_text: str) -> LLMStructuredOutput:
    """Parse and validate strict JSON output from a provider completion string."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise LLMResponseValidationError("LLM provider returned an empty response.")

    candidate = raw_text.strip()
    if candidate.startswith("```"):
        candidate = _CODE_FENCE_RE.sub("", candidate).strip()

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise LLMResponseValidationError(
            "LLM provider returned malformed non-JSON output."
        ) from exc

    if not isinstance(parsed, dict):
        raise LLMResponseValidationError(
            "LLM provider output must be a JSON object."
        )

    try:
        return LLMStructuredOutput.model_validate(parsed)
    except ValidationError as exc:
        raise LLMResponseValidationError(
            "LLM provider JSON output did not match the expected schema."
        ) from exc


class LLMProvider(ABC):
    """Abstract interface decoupling RAG orchestration from specific LLM vendors."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured model identifier."""

    @abstractmethod
    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        """Generate a validated structured response for a prompt."""


class OpenAICompatibleLLMProvider(LLMProvider):
    """HTTP JSON-mode client for OpenAI and OpenAI-compatible chat completion APIs."""

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str,
        model: str,
        timeout_seconds: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        cleaned_key = (api_key or "").strip()
        if not cleaned_key or cleaned_key.lower() in _PLACEHOLDER_KEYS:
            raise LLMConfigurationError(
                "LLM provider API key is missing or uses a placeholder value."
            )

        cleaned_url = (base_url or "").strip().rstrip("/")
        parsed_url = urlparse(cleaned_url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise LLMConfigurationError(
                "LLM base URL must be a valid http:// or https:// endpoint."
            )

        cleaned_model = (model or "").strip()
        if not cleaned_model:
            raise LLMConfigurationError("LLM model identifier must not be empty.")

        self._api_key = cleaned_key
        self._base_url = cleaned_url
        self._model = cleaned_model
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    @property
    def model_name(self) -> str:
        return self._model

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        payload_messages: list[dict[str, str]] = [
            {"role": "system", "content": request.system_prompt}
        ]
        for msg in request.messages:
            payload_messages.append({"role": msg.role, "content": msg.content})

        request_body = {
            "model": self._model,
            "messages": payload_messages,
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        endpoint = f"{self._base_url}/chat/completions"

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    endpoint,
                    headers=headers,
                    json=request_body,
                )
        except httpx.TimeoutException as exc:
            logger.warning("LLM request timed out after %.1fs", self._timeout_seconds)
            raise LLMTimeoutError(
                "The AI model request timed out. Please try again."
            ) from exc
        except httpx.RequestError as exc:
            logger.warning("LLM request failed with network error: %s", type(exc).__name__)
            raise LLMProviderError(
                "Unable to reach the configured AI model service.",
                status_code=502,
            ) from exc

        if response.status_code in {401, 403}:
            logger.error("LLM provider rejected authentication credentials (status=%d)", response.status_code)
            raise LLMAuthenticationError(
                "LLM provider authentication failed. Verify server credentials."
            )
        if response.status_code == 429:
            logger.warning("LLM provider returned HTTP 429 rate limit")
            raise LLMRateLimitError(
                "The AI model service is temporarily rate-limited. Please retry shortly."
            )
        if response.status_code >= 400:
            logger.warning("LLM provider returned HTTP status %d", response.status_code)
            raise LLMProviderError(
                "The AI model service returned an unexpected error.",
                status_code=502,
            )

        try:
            body = response.json()
            choices = body.get("choices")
            if not isinstance(choices, list) or not choices:
                raise KeyError("choices")
            first_choice = choices[0]
            if not isinstance(first_choice, dict):
                raise KeyError("choices[0]")
            message_obj = first_choice.get("message")
            if not isinstance(message_obj, dict):
                raise KeyError("message")
            raw_content = message_obj.get("content")
            if not isinstance(raw_content, str):
                raise KeyError("content")
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMResponseValidationError(
                "LLM provider response payload did not include valid message content."
            ) from exc

        structured = parse_structured_output(raw_content)
        returned_model = (
            body.get("model")
            if isinstance(body.get("model"), str) and body.get("model").strip()
            else self._model
        )
        return LLMGenerationResponse(output=structured, model_name=returned_model)


class MockLLMProvider(LLMProvider):
    """Deterministic test/development provider supporting scripted and failure scenarios."""

    def __init__(
        self,
        *,
        model: str = "mock/grounded-rag-v1",
        responder: Callable[[LLMGenerationRequest], LLMStructuredOutput | str] | None = None,
        raise_error: Exception | None = None,
        always_abstain: bool = False,
    ) -> None:
        self._model = model
        self._responder = responder
        self._raise_error = raise_error
        self._always_abstain = always_abstain
        self.recorded_requests: list[LLMGenerationRequest] = field(default_factory=list)
        self.recorded_requests = []

    @property
    def model_name(self) -> str:
        return self._model

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        self.recorded_requests.append(request)

        if self._raise_error is not None:
            raise self._raise_error

        if self._responder is not None:
            result = self._responder(request)
            if isinstance(result, str):
                structured = parse_structured_output(result)
            elif isinstance(result, LLMStructuredOutput):
                structured = result
            else:
                raise LLMResponseValidationError(
                    "Mock responder returned an unsupported result type."
                )
            return LLMGenerationResponse(output=structured, model_name=self._model)

        if self._always_abstain:
            return LLMGenerationResponse(
                output=LLMStructuredOutput(
                    answer=(
                        "I couldn't find enough relevant information in your "
                        "accessible documents to answer that question reliably."
                    ),
                    cited_source_ids=[],
                    insufficient_evidence=True,
                ),
                model_name=self._model,
            )

        last_user_content = request.messages[-1].content if request.messages else ""
        evidence_blocks = _EVIDENCE_TAG_RE.findall(last_user_content)
        if not evidence_blocks:
            return LLMGenerationResponse(
                output=LLMStructuredOutput(
                    answer=(
                        "I couldn't find enough relevant information in your "
                        "accessible documents to answer that question reliably."
                    ),
                    cited_source_ids=[],
                    insufficient_evidence=True,
                ),
                model_name=self._model,
            )

        question_match = _USER_QUESTION_RE.search(last_user_content)
        question_text = question_match.group(1).strip() if question_match else ""
        first_id, first_text = evidence_blocks[0]
        first_snippet = " ".join(first_text.strip().split())[:220]
        summary_parts = [f"Based on [{first_id}], {first_snippet}"]
        cited_ids = [first_id]
        if len(evidence_blocks) > 1 and (
            "also" in question_text.lower() or "both" in question_text.lower()
        ):
            second_id, second_text = evidence_blocks[1]
            second_snippet = " ".join(second_text.strip().split())[:160]
            summary_parts.append(f"Additionally, [{second_id}] states: {second_snippet}")
            cited_ids.append(second_id)

        return LLMGenerationResponse(
            output=LLMStructuredOutput(
                answer=" ".join(summary_parts),
                cited_source_ids=cited_ids,
                insufficient_evidence=False,
            ),
            model_name=self._model,
        )


def get_llm_provider(settings: Settings) -> LLMProvider:
    """Construct the configured LLMProvider while keeping mocks out of production."""
    if settings.llm_provider == "mock":
        if settings.app_env.strip().lower() == "production":
            raise LLMConfigurationError(
                "Mock LLM provider cannot be enabled in production."
            )
        return MockLLMProvider()

    if settings.llm_provider == "openai_compatible":
        return OpenAICompatibleLLMProvider(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )

    raise LLMConfigurationError(
        f"Unsupported LLM provider configuration: {settings.llm_provider}"
    )
