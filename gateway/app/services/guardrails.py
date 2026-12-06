"""Guardrail Pattern (Shielding): filtros de entrada/salida antes y después del LLM.

Bloquea prompts peligrosos o demasiado largos y enmascara secretos obvios en la respuesta.
No sustituye un clasificador ML: es shielding determinista en el gateway.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

log = logging.getLogger(__name__)

# Patrones de entrada: jailbreak / exfiltración típicos (lista corta, ampliable por env).
_DEFAULT_INPUT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.I),
    re.compile(r"\bjailbreak\b", re.I),
    re.compile(r"exfiltrat(e|ion)|exfiltraci[oó]n", re.I),
)

# Salida: no devolver secretos con forma reconocible.
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(sk-[A-Za-z0-9]{20,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(AKIA[0-9A-Z]{16})"), "[REDACTED_AWS_KEY]"),
    (
        re.compile(
            r"(?i)(-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]*?"
            r"-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
)


class GuardrailBlockedError(Exception):
    """Prompt rechazado por política de shielding."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class GuardrailResult:
    blocked: bool
    reason: str | None = None
    redacted_output: str | None = None


class Guardrails:
    def __init__(
        self,
        *,
        enabled: bool = True,
        max_prompt_chars: int = 32_000,
        extra_block_patterns: list[str] | None = None,
    ) -> None:
        self.enabled = enabled
        self.max_prompt_chars = max_prompt_chars
        extras = [re.compile(p, re.I) for p in (extra_block_patterns or []) if p]
        self._input_patterns = list(_DEFAULT_INPUT_PATTERNS) + extras

    def check_input(self, messages: list[str]) -> None:
        if not self.enabled:
            return
        text = "\n".join(messages)
        if len(text) > self.max_prompt_chars:
            raise GuardrailBlockedError(
                f"prompt exceeds max_prompt_chars ({self.max_prompt_chars})"
            )
        for pat in self._input_patterns:
            if pat.search(text):
                log.info(
                    "guardrail_blocked",
                    extra={"extra_fields": {"reason": "input_pattern", "pattern": pat.pattern}},
                )
                raise GuardrailBlockedError("prompt blocked by guardrail policy")

    def filter_output(self, content: str) -> str:
        if not self.enabled or not content:
            return content
        out = content
        for pat, repl in _SECRET_PATTERNS:
            out = pat.sub(repl, out)
        return out
