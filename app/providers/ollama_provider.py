from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

import requests

from app.providers.ollama_errors import (
    OPERATION_GENERATE,
    OPERATION_UNLOAD,
    OllamaFailure,
    ollama_operational_error,
)
from app.shared.operational_error import OperationalError


class OllamaRequestError(RuntimeError):
    """A visible, actionable failure while contacting local Ollama.

    ``failure`` keeps what is known of it (connection, HTTP code and what
    Ollama said) so that the error shown names the real reason.
    """

    def __init__(self, message, *, failure=None):
        super().__init__(message)
        self.failure = failure or OllamaFailure(detail=message)


@dataclass(frozen=True)
class OllamaRequestPolicy:
    """Optional, per-call Ollama protocol settings.

    An empty policy deliberately serializes to the historical request payload.
    """

    format: str | Mapping[str, object] | None = None
    think: bool | None = None
    options: Mapping[str, object] | None = None
    timeout: float | tuple[float, float] | None = None

    def __post_init__(self):
        if isinstance(self.format, Mapping):
            object.__setattr__(
                self,
                "format",
                MappingProxyType(dict(self.format)),
            )
        if self.options is not None:
            object.__setattr__(
                self,
                "options",
                MappingProxyType(dict(self.options)),
            )


@dataclass(frozen=True)
class OllamaResponseMetadata:
    requested_model: str
    response_model: str | None
    created_at: str | None
    policy: OllamaRequestPolicy
    done: bool | None
    done_reason: str | None
    prompt_length: int
    content_length: int
    prompt_sha256: str
    content_sha256: str
    prompt_eval_count: int | None
    eval_count: int | None
    total_duration: int | None
    load_duration: int | None
    prompt_eval_duration: int | None
    eval_duration: int | None
    thinking_length: int | None
    thinking_sha256: str | None


@dataclass(frozen=True)
class OllamaProviderResult:
    content: str
    metadata: OllamaResponseMetadata


class OllamaProvider:

    def __init__(self, model, *, keep_alive=None):
        self.url = "http://localhost:11434/api/generate"
        self.model = model
        # Declared in config/ai.json; None sends nothing (Ollama's default).
        self.keep_alive = keep_alive

    def generate(
        self,
        prompt,
        *,
        policy=None,
    ):
        """Return the plain text content for existing free-text consumers."""
        return self.generate_result(
            prompt,
            policy=policy,
        ).content

    def generate_result(
        self,
        prompt,
        *,
        policy=None,
    ) -> OllamaProviderResult:
        """Return generated content separated from available response metadata."""
        prompt = str(prompt)
        policy = policy or OllamaRequestPolicy()
        if not isinstance(policy, OllamaRequestPolicy):
            raise TypeError(
                "policy debe ser OllamaRequestPolicy."
            )

        try:
            return self._generate_result(
                prompt=prompt,
                policy=policy,
            )
        except OperationalError:
            raise
        except OllamaRequestError as error:
            raise ollama_operational_error(
                error.failure,
                operation_key=OPERATION_GENERATE,
                operation="Generar respuesta con Ollama",
                model=str(self.model),
                resource=self.url,
                provider_error=type(error).__name__,
                diagnostic_reference="logs/prompt_debug.txt",
            ) from error

    def unload(self):
        """Ask Ollama to free the model now (a request with keep_alive 0).

        A call without prompt only loads or unloads the model. Like every
        call to Ollama, it has no time limit (AGENTS.md §8).
        """
        try:
            response = requests.post(
                self.url,
                json={"model": self.model, "keep_alive": 0},
            )
            response.raise_for_status()
        except requests.RequestException as error:
            raise ollama_operational_error(
                _request_failure(error),
                operation_key=OPERATION_UNLOAD,
                operation="Liberar el modelo de Ollama",
                model=str(self.model),
                resource=self.url,
                provider_error=type(error).__name__,
            ) from error

    def _generate_result(
        self,
        *,
        prompt,
        policy,
    ) -> OllamaProviderResult:
        Path("logs").mkdir(exist_ok=True)
        Path("logs/prompt_debug.txt").write_text(prompt, encoding="utf-8")

        try:
            request_kwargs = {
                "json": self._build_payload(
                    prompt=prompt,
                    policy=policy,
                ),
            }
            if policy.timeout is not None:
                request_kwargs["timeout"] = policy.timeout
            response = requests.post(
                self.url,
                **request_kwargs,
            )
            response.raise_for_status()
        except requests.Timeout as error:
            raise OllamaRequestError(
                "La comunicación con Ollama agotó su espera de red. "
                "Comprueba que el servicio y el modelo estén disponibles.",
                failure=_request_failure(error),
            ) from error
        except requests.RequestException as error:
            raise OllamaRequestError(
                f"No se pudo conectar con Ollama: {error}",
                failure=_request_failure(error),
            ) from error

        response_data = None
        try:
            response_data = response.json()
            result = response_data["response"]
        except (ValueError, KeyError, TypeError) as error:
            message = "Ollama devolvió una respuesta HTTP sin el campo 'response'."
            raise OllamaRequestError(
                message,
                failure=_answer_failure(response, response_data, message),
            ) from error

        if not isinstance(result, str):
            message = "Ollama devolvió un campo 'response' no textual."
            raise OllamaRequestError(
                message,
                failure=_answer_failure(response, response_data, message),
            )

        Path("logs/response_debug.txt").write_text(result, encoding="utf-8")

        return OllamaProviderResult(
            content=result,
            metadata=self._build_metadata(
                prompt=prompt,
                content=result,
                response_data=response_data,
                policy=policy,
            ),
        )

    def _build_payload(
        self,
        *,
        prompt,
        policy,
    ):
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }
        if self.keep_alive is not None:
            payload["keep_alive"] = self.keep_alive
        if policy.format is not None:
            payload["format"] = self._json_value(policy.format)
        if policy.think is not None:
            payload["think"] = policy.think
        if policy.options is not None:
            payload["options"] = self._json_value(policy.options)
        return payload

    def _build_metadata(
        self,
        *,
        prompt,
        content,
        response_data,
        policy,
    ):
        thinking = response_data.get("thinking")
        if not isinstance(thinking, str):
            thinking = None

        return OllamaResponseMetadata(
            requested_model=self.model,
            response_model=self._optional_text(
                response_data.get("model")
            ),
            created_at=self._optional_text(
                response_data.get("created_at")
            ),
            policy=policy,
            done=self._optional_bool(response_data.get("done")),
            done_reason=self._optional_text(
                response_data.get("done_reason")
            ),
            prompt_length=len(prompt),
            content_length=len(content),
            prompt_sha256=self._sha256(prompt),
            content_sha256=self._sha256(content),
            prompt_eval_count=self._optional_int(
                response_data.get("prompt_eval_count")
            ),
            eval_count=self._optional_int(response_data.get("eval_count")),
            total_duration=self._optional_int(
                response_data.get("total_duration")
            ),
            load_duration=self._optional_int(
                response_data.get("load_duration")
            ),
            prompt_eval_duration=self._optional_int(
                response_data.get("prompt_eval_duration")
            ),
            eval_duration=self._optional_int(
                response_data.get("eval_duration")
            ),
            thinking_length=(
                len(thinking)
                if thinking is not None
                else None
            ),
            thinking_sha256=(
                self._sha256(thinking)
                if thinking is not None
                else None
            ),
        )

    @staticmethod
    def _optional_text(value):
        return value if isinstance(value, str) else None

    @staticmethod
    def _optional_bool(value):
        return value if isinstance(value, bool) else None

    @staticmethod
    def _optional_int(value):
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    @staticmethod
    def _sha256(value):
        return sha256(value.encode("utf-8")).hexdigest()

    @staticmethod
    def _json_value(value):
        if isinstance(value, Mapping):
            return {
                key: OllamaProvider._json_value(item)
                for key, item in value.items()
            }
        if isinstance(value, (tuple, list)):
            return [
                OllamaProvider._json_value(item)
                for item in value
            ]
        return value


def _request_failure(error):
    """What a failed request says: connection, HTTP code and Ollama's text."""
    response = getattr(error, "response", None)
    return OllamaFailure(
        connection_failed=isinstance(error, requests.ConnectionError),
        status_code=_status_code(response),
        detail=_ollama_said(response) or str(error),
    )


def _answer_failure(response, response_data, message):
    """An HTTP answer without usable text: Ollama's ``error``, or ``message``."""
    return OllamaFailure(
        status_code=_status_code(response),
        detail=_error_field(response_data) or message,
    )


def _status_code(response):
    status_code = getattr(response, "status_code", None)
    if isinstance(status_code, bool) or not isinstance(status_code, int):
        return None
    return status_code


def _ollama_said(response):
    """The ``error`` field of Ollama's JSON answer, or its plain text."""
    if response is None:
        return None
    try:
        said = _error_field(response.json())
    except ValueError:
        said = None
    if said is not None:
        return said
    text = getattr(response, "text", None)
    return text if isinstance(text, str) and text.strip() else None


def _error_field(data):
    error = data.get("error") if isinstance(data, Mapping) else None
    return error if isinstance(error, str) and error.strip() else None
