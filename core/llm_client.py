"""Zero-dependency OpenAI-compatible HTTP client optimized for local llama.cpp (llama-server)."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from schemas.validator import validate_against_schema

CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")


class LLMError(RuntimeError):
    """Raised when the local LLM endpoint is unreachable or returns invalid output."""


class LlamaCppClient:
    def __init__(
        self,
        base_url: str = "http://localhost:8080/v1",
        model: str = "",
        api_key: str = "",
        temperature: float = 0.35,
        max_tokens: int = 12288,
        timeout_seconds: int = 360,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model.strip()
        self.api_key = api_key.strip()
        self.temperature = float(temperature)
        self.max_tokens = int(max_tokens)
        self.timeout_seconds = int(timeout_seconds)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _request_json(self, method: str, url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, headers=self._headers(), method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:500]
            raise LLMError(f"HTTP {exc.code} von {url}: {body}") from exc
        except urllib.error.URLError as exc:
            raise LLMError(
                f"Verbindung zu {url} fehlgeschlagen ({exc.reason}). "
                "Laeuft llama.cpp (llama-server) auf dem konfigurierten Port?"
            ) from exc
        except TimeoutError as exc:
            raise LLMError(f"Zeitueberschreitung ({self.timeout_seconds}s) bei {url}.") from exc

    def list_models(self) -> list[str]:
        data = self._request_json("GET", f"{self.base_url}/models")
        models = []
        for item in data.get("data", []):
            mid = item.get("id")
            if mid:
                models.append(str(mid))
        return models

    def test_connection(self) -> dict[str, Any]:
        try:
            models = self.list_models()
            active = self.model or (models[0] if models else "default")
            return {
                "ok": True,
                "base_url": self.base_url,
                "models": models,
                "active_model": active,
                "error": "",
            }
        except Exception as exc:
            return {
                "ok": False,
                "base_url": self.base_url,
                "models": [],
                "active_model": self.model,
                "error": str(exc),
            }

    def resolve_model(self) -> str:
        if self.model:
            return self.model
        try:
            models = self.list_models()
            if models:
                self.model = models[0]
                return self.model
        except Exception:
            pass
        return "local-model"

    @staticmethod
    def _extract_json_object(text: str) -> dict[str, Any]:
        # Strip reasoning blocks (<think>...</think>) so braces like {1} in thoughts are ignored
        no_think = THINK_BLOCK_RE.sub("", text or "")
        if "</think>" in no_think.lower():
            no_think = no_think.rsplit("</think>", 1)[-1]
        cleaned = CODE_FENCE_RE.sub("", no_think.strip())

        def _try_parse(candidate: str) -> dict[str, Any] | None:
            for variant in (candidate, TRAILING_COMMA_RE.sub(r"\1", candidate)):
                try:
                    parsed = json.loads(variant)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    pass
            return None

        parsed = _try_parse(cleaned)
        if parsed is not None:
            return parsed

        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            slice_str = cleaned[start : end + 1]
            parsed = _try_parse(slice_str)
            if parsed is not None:
                return parsed
            # Re-raise original json error on the extracted slice for accurate diagnostics
            json.loads(slice_str)

        raise ValueError("Antwort enthaelt kein gueltiges JSON-Objekt.")

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
        schema_name: str = "structured_output",
        retries: int = 2,
        image_data_urls: list[str] | None = None,
    ) -> dict[str, Any]:
        """Request schema-conforming JSON from llama.cpp (supports native json_schema and multimodal images)."""
        clean_schema = dict(schema)
        clean_schema.pop("$schema", None)
        model_name = self.resolve_model()

        user_content: Any = user_prompt
        has_images = bool(image_data_urls)
        if has_images:
            parts: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
            for url in image_data_urls or []:
                parts.append({"type": "image_url", "image_url": {"url": url}})
            user_content = parts

        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    f"{system_prompt}\n\n"
                    "AUSGABEFORMAT: Antworte AUSSCHLIESSLICH mit einem gueltigen JSON-Objekt "
                    "ohne Markdown-Codebloecke und ohne zusaetzlichen Text ausserhalb des JSON."
                ),
            },
            {"role": "user", "content": user_content},
        ]

        use_strict_schema = True
        last_error = ""

        for attempt in range(retries + 2):
            payload: dict[str, Any] = {
                "model": model_name,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
            }
            if use_strict_schema:
                payload["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "strict": True,
                        "schema": clean_schema,
                    },
                }
            else:
                payload["response_format"] = {"type": "json_object"}

            try:
                resp = self._request_json("POST", f"{self.base_url}/chat/completions", payload)
            except LLMError as exc:
                err_txt = str(exc)
                # Fallback 1: loaded llama.cpp model has no vision projector (mmproj)
                if has_images and any(code in err_txt for code in ("HTTP 400", "HTTP 422", "HTTP 500")):
                    has_images = False
                    messages[1]["content"] = (
                        user_prompt
                        + "\n\n[Hinweis: Das aktive lokale Modell unterstuetzt keine Bildverarbeitung; "
                        "fahre mit den Text- und PDF-Referenzen fort.]"
                    )
                    continue
                # Fallback 2: server rejects json_schema format
                if use_strict_schema and ("HTTP 400" in err_txt or "HTTP 422" in err_txt):
                    use_strict_schema = False
                    messages[0]["content"] += (
                        "\n\nErfuelle exakt dieses JSON-Schema:\n"
                        + json.dumps(clean_schema, ensure_ascii=False)
                    )
                    continue
                raise

            choices = resp.get("choices") or []
            if not choices:
                raise LLMError("Leere Antwort vom LLM-Server (keine choices).")
            choice0 = choices[0]
            finish_reason = choice0.get("finish_reason", "")
            content = choice0.get("message", {}).get("content", "")

            if finish_reason == "length":
                last_error = (
                    f"Antwort wurde bei max_tokens={self.max_tokens} abgeschnitten (finish_reason=length). "
                    "Formuliere Felder kompakter."
                )
            else:
                try:
                    parsed = self._extract_json_object(content)
                    errors = validate_against_schema(parsed, schema, path=schema_name)
                    if not errors:
                        return parsed
                    last_error = "Schema-Fehler:\n- " + "\n- ".join(errors[:8])
                except Exception as exc:
                    last_error = f"JSON-Parse-Fehler: {exc}"

            if attempt < retries:
                if finish_reason == "length":
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Deine vorherige JSON-Ausgabe war zu lang und wurde abgeschnitten. "
                                "Bitte gib jetzt das VOLLSTAENDIGE, gueltige JSON-Objekt deutlich kompakter "
                                "(knappe Feedbacks und kurze Erwartungshorizonte) aus."
                            ),
                        }
                    )
                else:
                    messages.append({"role": "assistant", "content": content[:1500]})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Deine vorherige JSON-Ausgabe war noch nicht schemakonform:\n{last_error}\n"
                                "Bitte gib jetzt ausschliesslich das vollstaendige, syntaktisch gueltige JSON-Objekt aus "
                                "(achte auf korrekte Kommas und maskierte Anfuehrungszeichen innerhalb von Strings)."
                            ),
                        }
                    )

        raise LLMError(
            f"Konnte nach {retries + 1} Versuchen kein gueltiges JSON fuer '{schema_name}' erzeugen. "
            f"Letzter Fehler: {last_error}"
        )
