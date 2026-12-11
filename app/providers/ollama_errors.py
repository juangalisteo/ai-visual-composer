"""Errors of the calls to Ollama, with the reason Ollama gave (OLLAMA-ERR).

``config/ollama_errors.json`` declares every text and how a failure is
classified; every key is required, the code never invents a value:

- ``detail_line``: the line that shows what Ollama said (field ``{detail}``),
  cut to ``detail_max_length`` characters. It also goes to the error's
  ``technical_metadata`` (``ollama_detail``).
- ``rules``: in order, the first one that matches a failure names its case.
  A rule has a ``case`` and one or more conditions, all of which must hold:
  ``connection_failed`` (true/false), ``status_codes`` (HTTP codes) and
  ``markers`` (texts, any of which is in what Ollama said; case ignored).
- ``operations``: for each call of the provider (``generate``, ``unload``) the
  ``message`` and ``action`` of each case it declares (field ``{model}``).
  ``generic`` is required; a case an operation does not declare uses it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import json
from pathlib import Path

from app.shared.operational_error import OperationalError, create_operational_error


OLLAMA_ERRORS_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "ollama_errors.json"
)
OPERATION_GENERATE = "generate"
OPERATION_UNLOAD = "unload"
GENERIC_CASE = "generic"
_OPERATIONS = (OPERATION_GENERATE, OPERATION_UNLOAD)
_RESOURCE = "config/ollama_errors.json"
_RULE_CONDITIONS = ("connection_failed", "status_codes", "markers")


@dataclass(frozen=True)
class OllamaFailure:
    """What is known of one failed call to Ollama."""

    connection_failed: bool = False
    status_code: int | None = None
    detail: str | None = None


@dataclass(frozen=True)
class _Rule:
    case: str
    connection_failed: bool | None
    status_codes: tuple[int, ...] | None
    markers: tuple[str, ...] | None

    def matches(self, failure: OllamaFailure) -> bool:
        if (
            self.connection_failed is not None
            and failure.connection_failed is not self.connection_failed
        ):
            return False
        if (
            self.status_codes is not None
            and failure.status_code not in self.status_codes
        ):
            return False
        if self.markers is not None:
            said = (failure.detail or "").casefold()
            if not any(marker in said for marker in self.markers):
                return False
        return True


@dataclass(frozen=True)
class OllamaErrorTexts:
    """The texts and rules declared in ``config/ollama_errors.json``."""

    detail_line: str
    detail_max_length: int
    rules: tuple[_Rule, ...]
    operations: Mapping[str, Mapping[str, tuple[str, str]]]

    def case_for(self, operation: str, failure: OllamaFailure) -> str:
        """The case of the first rule that matches and ``operation`` declares."""
        declared = self.operations[operation]
        for rule in self.rules:
            if rule.case in declared and rule.matches(failure):
                return rule.case
        return GENERIC_CASE

    def detail(self, text) -> str | None:
        """What Ollama said, on one line and cut to ``detail_max_length``."""
        collapsed = " ".join(str(text or "").split())
        return collapsed[: self.detail_max_length] or None


def ollama_operational_error(
    failure: OllamaFailure,
    *,
    operation_key: str,
    operation: str,
    model: str,
    resource: str,
    provider_error: str,
    diagnostic_reference: str | None = None,
    path=OLLAMA_ERRORS_PATH,
) -> OperationalError:
    """The error of a failed call, with its case's texts and Ollama's detail."""
    texts = load_ollama_error_texts(path)
    case = texts.case_for(operation_key, failure)
    message, action = texts.operations[operation_key][case]
    detail = texts.detail(failure.detail)
    action = action.format(model=model)
    if detail is not None:
        action = f"{action}\n{texts.detail_line.format(detail=detail)}"
    return create_operational_error(
        family="EXTERNAL_SERVICE",
        user_message=message.format(model=model),
        recommended_action=action,
        operation=operation,
        resource=resource,
        diagnostic_reference=diagnostic_reference,
        technical_metadata={
            "service": "ollama",
            "model": model,
            "provider_error": provider_error,
            "case": case,
            "status_code": failure.status_code,
            "ollama_detail": detail,
        },
    )


def load_ollama_error_texts(path=OLLAMA_ERRORS_PATH) -> OllamaErrorTexts:
    """Read and check ``config/ollama_errors.json``."""
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as error:
        raise _config_error(f"no se pudo leer el archivo ({error}).") from error
    except ValueError as error:
        raise _config_error(f"el archivo no es un JSON válido ({error}).") from error
    if not isinstance(document, Mapping):
        raise _config_error("el archivo debe ser un objeto JSON.")

    detail_line = _text(_required(document, "detail_line"), "detail_line", ("detail",))
    if detail_line.format(detail="") == detail_line:
        raise _config_error("«detail_line» debe usar «{detail}».", key="detail_line")
    operations = _operations(_required(document, "operations"))
    return OllamaErrorTexts(
        detail_line=detail_line,
        detail_max_length=_max_length(_required(document, "detail_max_length")),
        rules=_rules(_required(document, "rules"), operations),
        operations=operations,
    )


def _required(document, key):
    if key not in document:
        raise _config_error(f"falta «{key}».", key=key)
    return document[key]


def _text(value, key, fields=()):
    if not isinstance(value, str) or not value.strip():
        raise _config_error(f"«{key}» debe ser un texto no vacío.", key=key)
    try:
        value.format(**{field: "1" for field in fields})
    except (KeyError, IndexError, ValueError) as error:
        allowed = ", ".join(f"{{{field}}}" for field in fields) or "ninguno"
        raise _config_error(
            f"«{key}» usa un campo entre llaves que no existe. Campos que "
            f"admite: {allowed}.",
            key=key,
        ) from error
    return value


def _max_length(value):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise _config_error(
            "«detail_max_length» debe ser un número entero de caracteres mayor "
            "que cero.",
            key="detail_max_length",
        )
    return value


def _operations(value):
    if not isinstance(value, Mapping):
        raise _config_error("«operations» debe ser un objeto.", key="operations")
    operations = {}
    for operation in _OPERATIONS:
        where = f"operations.{operation}"
        cases = value.get(operation)
        if not isinstance(cases, Mapping):
            raise _config_error(f"falta «{where}» o no es un objeto.", key=where)
        if GENERIC_CASE not in cases:
            raise _config_error(f"falta «{where}.{GENERIC_CASE}».", key=where)
        operations[operation] = {
            case: _case_texts(texts, f"{where}.{case}") for case, texts in cases.items()
        }
    return operations


def _case_texts(value, where):
    if not isinstance(value, Mapping):
        raise _config_error(f"«{where}» debe ser un objeto.", key=where)
    return tuple(
        _text(_required_in(value, name, where), f"{where}.{name}", ("model",))
        for name in ("message", "action")
    )


def _required_in(value, name, where):
    if name not in value:
        raise _config_error(f"falta «{where}.{name}».", key=f"{where}.{name}")
    return value[name]


def _rules(value, operations):
    if not isinstance(value, list):
        raise _config_error("«rules» debe ser una lista.", key="rules")
    declared = {case for cases in operations.values() for case in cases}
    rules = []
    for index, raw in enumerate(value):
        where = f"rules[{index}]"
        if not isinstance(raw, Mapping):
            raise _config_error(f"«{where}» debe ser un objeto.", key=where)
        unknown = sorted(set(raw) - {"case", *_RULE_CONDITIONS})
        if unknown:
            raise _config_error(
                f"«{where}» tiene claves desconocidas: {', '.join(unknown)}.",
                key=where,
            )
        case = raw.get("case")
        if not isinstance(case, str) or case not in declared:
            raise _config_error(
                f"«{where}.case» debe ser un caso declarado en «operations».",
                key=f"{where}.case",
            )
        if not any(condition in raw for condition in _RULE_CONDITIONS):
            raise _config_error(
                f"«{where}» necesita al menos una condición: "
                f"{', '.join(_RULE_CONDITIONS)}.",
                key=where,
            )
        rules.append(
            _Rule(
                case=case,
                connection_failed=_connection_failed(raw, where),
                status_codes=_status_codes(raw, where),
                markers=_markers(raw, where),
            )
        )
    return tuple(rules)


def _connection_failed(raw, where):
    if "connection_failed" not in raw:
        return None
    value = raw["connection_failed"]
    if isinstance(value, bool):
        return value
    raise _config_error(
        f"«{where}.connection_failed» debe ser true o false.",
        key=f"{where}.connection_failed",
    )


def _status_codes(raw, where):
    if "status_codes" not in raw:
        return None
    value = raw["status_codes"]
    if (
        not isinstance(value, list)
        or not value
        or any(isinstance(code, bool) or not isinstance(code, int) for code in value)
    ):
        raise _config_error(
            f"«{where}.status_codes» debe ser una lista de códigos HTTP.",
            key=f"{where}.status_codes",
        )
    return tuple(value)


def _markers(raw, where):
    if "markers" not in raw:
        return None
    value = raw["markers"]
    if (
        not isinstance(value, list)
        or not value
        or any(not isinstance(marker, str) or not marker.strip() for marker in value)
    ):
        raise _config_error(
            f"«{where}.markers» debe ser una lista de textos no vacíos.",
            key=f"{where}.markers",
        )
    return tuple(marker.casefold() for marker in value)


def _config_error(message, *, key=None):
    return create_operational_error(
        family="CONFIG",
        user_message=f"Configuración de los errores de Ollama no válida: {message}",
        recommended_action=f"Corrige {_RESOURCE} y vuelve a intentarlo.",
        operation="Cargar los textos de los errores de Ollama",
        resource=_RESOURCE,
        technical_metadata={"key": key} if key is not None else None,
    )
