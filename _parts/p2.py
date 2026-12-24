

# =========================================================================== #
# SECTION 6 — Multi-provider LLM router
# =========================================================================== #
#
# Two wire protocols are supported natively:
#   * "openai"    -> POST {root}/chat/completions    (DeepSeek, Kimi, OpenAI,
#                    Gemini's /openai shim, OpenRouter, Groq, Ollama, vLLM, custom)
#   * "anthropic" -> POST {root}/v1/messages         (Anthropic, DeepSeek /anthropic,
#                    Moonshot /anthropic, custom Anthropic-compatible gateways)
#
# Internally every conversation is stored in ONE normalised shape:
#   {"role": "system"|"user"|"assistant"|"tool", "content": str,
#    "tool_calls": [{"id","name","arguments"}], "tool_call_id": str, "reasoning": str}
# and converted to the right wire format at request time.
# =========================================================================== #

class LLMError(Exception):
    """Raised by the router; carries enough context for the UI + failover logic."""

    def __init__(self, message: str, status: Optional[int] = None, provider: str = "",
                 retryable: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.provider = provider
        self.retryable = retryable

    def as_dict(self) -> Dict[str, Any]:
        return {"error": str(self), "status": self.status, "provider": self.provider,
                "retryable": self.retryable}


@dataclass
class ChatResult:
    """Normalised assistant turn returned by every protocol implementation."""
    text: str = ""
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)   # [{id,name,arguments}]
    reasoning: str = ""
    finish_reason: str = ""
    usage: Dict[str, Any] = field(default_factory=dict)
    provider: str = ""
    model: str = ""
    protocol: str = ""
    latency_ms: int = 0

    def assistant_message(self, preserve_reasoning: bool = False) -> Dict[str, Any]:
        """Convert to the internal message shape (keeps reasoning when asked)."""
        msg: Dict[str, Any] = {"role": "assistant", "content": self.text or "",
                               "tool_calls": self.tool_calls}
        if preserve_reasoning and self.reasoning:
            msg["reasoning"] = self.reasoning   # Kimi: must be echoed back verbatim
        return msg


# --------------------------------------------------------------------------- #
# URL helpers — every provider has its own idea of where "/v1" lives.
# --------------------------------------------------------------------------- #

_SEGMENT_IS_VERSION = re.compile(r"^v\d", re.IGNORECASE)
_OPENAI_TAIL_OK = {"openai", "api", "anthropic", "compatible-mode"}


def openai_root(base_url: str) -> str:
    """Return the OpenAI-compatible root so that {root}/chat/completions works."""
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return ""
    last = base.rsplit("/", 1)[-1].lower()
    if _SEGMENT_IS_VERSION.match(last) or last in _OPENAI_TAIL_OK:
        return base
    return base + "/v1"


def anthropic_root(base_url: str) -> str:
    """Return the Anthropic-compatible root so that {root}/v1/messages works."""
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return ""
    if _SEGMENT_IS_VERSION.match(base.rsplit("/", 1)[-1]):
        return base
    return base + "/v1"


# --------------------------------------------------------------------------- #
# Wire-format converters
# --------------------------------------------------------------------------- #

def to_openai_messages(messages: Sequence[Dict[str, Any]], preserve_reasoning: bool) -> List[Dict[str, Any]]:
    """Normalised messages -> OpenAI chat.completions `messages` array."""
    out: List[Dict[str, Any]] = []
    for m in messages:
        role = m.get("role")
        if role == "system":
            out.append({"role": "system", "content": m.get("content") or ""})
        elif role == "user":
            out.append({"role": "user", "content": m.get("content") or ""})
        elif role == "assistant":
            item: Dict[str, Any] = {"role": "assistant", "content": m.get("content") or ""}
            calls = m.get("tool_calls") or []
            if calls:
                item["tool_calls"] = [
                    {
                        "id": c.get("id") or short_id("call_"),
                        "type": "function",
                        "function": {
                            "name": c.get("name", ""),
                            "arguments": json.dumps(c.get("arguments") or {}, ensure_ascii=False),
                        },
                    }
                    for c in calls
                ]
                if not item["content"]:
                    item["content"] = None
            # Kimi/Moonshot require `reasoning_content` to be echoed back unchanged
            # inside multi-turn tool-call histories — never rewrite or re-derive it.
            if preserve_reasoning and m.get("reasoning"):
                item["reasoning_content"] = m["reasoning"]
            out.append(item)
        elif role == "tool":
            out.append({
                "role": "tool",
                "tool_call_id": m.get("tool_call_id") or "",
                "name": m.get("name") or "tool",
                "content": truncate(m.get("content") or "", 24000),
            })
    return out


def _append_anthropic_block(out: List[Dict[str, Any]], role: str, blocks: List[Dict[str, Any]]) -> None:
    """Merge consecutive same-role turns (Anthropic requires strict alternation)."""
    if out and out[-1]["role"] == role:
        out[-1]["content"].extend(blocks)
    else:
        out.append({"role": role, "content": list(blocks)})


def to_anthropic_messages(messages: Sequence[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    """Normalised messages -> (system_prompt, Anthropic `messages` array)."""
    system_parts: List[str] = []
    out: List[Dict[str, Any]] = []
    for m in messages:
        role = m.get("role")
        if role == "system":
            system_parts.append(m.get("content") or "")
        elif role == "user":
            _append_anthropic_block(out, "user", [{"type": "text", "text": m.get("content") or "(empty)"}])
        elif role == "assistant":
            blocks: List[Dict[str, Any]] = []
            if m.get("content"):
                blocks.append({"type": "text", "text": m["content"]})
            for c in (m.get("tool_calls") or []):
                blocks.append({
                    "type": "tool_use",
                    "id": c.get("id") or short_id("toolu_"),
                    "name": c.get("name", ""),
                    "input": c.get("arguments") or {},
                })
            if not blocks:
                blocks.append({"type": "text", "text": "(no output)"})
            _append_anthropic_block(out, "assistant", blocks)
        elif role == "tool":
            _append_anthropic_block(out, "user", [{
                "type": "tool_result",
                "tool_use_id": m.get("tool_call_id") or "",
                "content": truncate(m.get("content") or "", 24000),
            }])
    return "\n\n".join(p for p in system_parts if p), out


def _parse_tool_arguments(raw: Any) -> Dict[str, Any]:
    """Tool arguments arrive as a JSON string (OpenAI) or dict (Anthropic)."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except Exception:
            return {"_raw": raw}
    return {}


# --------------------------------------------------------------------------- #
# The router itself
# --------------------------------------------------------------------------- #

class LLMRouter:
    """
    Unified async client with Auto + Manual modes.

    Manual: exactly the provider the user selected, with their overrides
            (protocol / base_url / api_key / model / temperature / max_tokens /
             thinking / reasoning_effort).
    Auto:   walks every provider that has a key in the environment (or is a
            local keyless endpoint), discovers models, and fails over to the
            next candidate on 429 / 5xx / transport errors.
    """

    def __init__(self, cfg: ConfigStore, audit: Optional[AuditLog] = None) -> None:
        self.cfg = cfg
        self.audit = audit or AuditLog()
        self.last_provider: str = ""

    # ------------------------- target resolution ------------------------- #
    def provider_cfg(self, name: str) -> Dict[str, Any]:
        p = dict(self.cfg.get(f"llm.providers.{name}", {}) or {})
        preset = PROVIDER_PRESETS.get(name, {})
        p.setdefault("label", preset.get("label", name))
        p.setdefault("protocol", preset.get("protocol", "openai"))
        p.setdefault("base_url", preset.get("base_url", ""))
        p.setdefault("anthropic_base_url", preset.get("anthropic_base_url", p.get("base_url", "")))
        p.setdefault("api_key_env", preset.get("env", ""))
        p.setdefault("timeout", 90)
        p.setdefault("max_tokens", 2048)
        p.setdefault("temperature", 0.3)
        p.setdefault("preserve_reasoning", preset.get("preserve_reasoning", False))
        p.setdefault("key_optional", preset.get("key_optional", False))
        p["api_key"] = self.cfg.resolve_api_key(name, p)
        return p

    def resolve_target(self, name: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Flatten a provider config + optional overrides into a call target."""
        p = self.provider_cfg(name)
        ov = overrides or {}
        protocol = (ov.get("protocol") or p.get("protocol") or "openai").lower()
        if protocol not in {"openai", "anthropic"}:
            protocol = "openai"
        # Pick the right base URL for the chosen protocol.
        base = (ov.get("base_url") or "").strip()
        if not base:
            if protocol == "anthropic":
                base = (p.get("anthropic_base_url") or "").strip()
                # If the anthropic URL was never filled, derive it from the openai one.
                if not base or base == p.get("base_url"):
                    base = p.get("base_url") or ""
            else:
                base = p.get("base_url") or ""
        api_key = (ov.get("api_key") or p.get("api_key") or "").strip()
        model = (ov.get("model") or p.get("model") or "").strip()
        return {
            "provider": name,
            "label": p.get("label", name),
            "protocol": protocol,
            "base_url": base,
            "root": anthropic_root(base) if protocol == "anthropic" else openai_root(base),
            "api_key": api_key,
            "model": model,
            "temperature": safe_float(ov.get("temperature", p.get("temperature", 0.3)), 0.3),
            "max_tokens": safe_int(ov.get("max_tokens", p.get("max_tokens", 2048)), 2048),
            "thinking": bool(ov.get("thinking", p.get("thinking", False))),
            "reasoning_effort": (ov.get("reasoning_effort", p.get("reasoning_effort", "")) or "").strip(),
            "preserve_reasoning": bool(p.get("preserve_reasoning", False)),
            "key_optional": bool(p.get("key_optional", False)),
            "timeout": safe_float(ov.get("timeout", p.get("timeout", 90)), 90.0),
        }

    def mode(self) -> str:
        return (self.cfg.get("llm.mode", "auto") or "auto").lower()

    def candidate_names(self, manual_provider: Optional[str] = None) -> List[str]:
        """Ordered list of providers to try for the current mode."""
        if manual_provider:
            return [manual_provider]
        if self.mode() == "manual":
            return [self.cfg.get("llm.active_provider", "deepseek") or "deepseek"]

        providers = self.cfg.get("llm.providers", {}) or {}
        keyed: List[str] = []
        keyless: List[str] = []
        for name in AUTO_PROBE_ORDER:
            p = providers.get(name)
            if not p or not p.get("enabled", True):
                continue
            preset = PROVIDER_PRESETS.get(name, {})
            has_key = bool(self.cfg.resolve_api_key(name, p))
            if has_key:
                keyed.append(name)
            elif preset.get("key_optional") or p.get("key_optional"):
                keyless.append(name)
        # Keyed remote providers first, then local keyless endpoints.
        order = keyed + keyless
        # Anything the user enabled that isn't in AUTO_PROBE_ORDER goes last.
        for name, p in providers.items():
            if name not in order and p.get("enabled") and name not in PROVIDER_PRESETS:
                if self.cfg.resolve_api_key(name, p):
                    order.append(name)
        return order

    # ------------------------- low-level HTTP ------------------------- #
    async def _request(self, method: str, url: str, headers: Dict[str, str],
                       payload: Optional[Dict[str, Any]], timeout: float) -> Dict[str, Any]:
        if httpx is None:
            raise LLMError("httpx is not installed — run: pip install httpx", retryable=False)
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                resp = await client.request(method, url, headers=headers, json=payload)
        except Exception as exc:  # transport-level failure -> retryable
            raise LLMError(f"transport error talking to {url}: {exc}", retryable=True) from exc

        if resp.status_code >= 400:
            detail = ""
            try:
                body = resp.json()
                detail = (body.get("error") or {}).get("message") if isinstance(body.get("error"), dict) else str(body.get("error") or body)
            except Exception:
                detail = (resp.text or "")[:400]
            retryable = resp.status_code in (408, 409, 425, 429) or resp.status_code >= 500
            raise LLMError(f"HTTP {resp.status_code} from {url}: {truncate(str(detail), 400)}",
                           status=resp.status_code, retryable=retryable)
        try:
            return resp.json()
        except Exception as exc:
            raise LLMError(f"non-JSON response from {url}: {(resp.text or '')[:200]}",
                           status=resp.status_code, retryable=False) from exc

    # ------------------------- protocol: openai ------------------------- #
    async def _chat_openai(self, target: Dict[str, Any], messages: Sequence[Dict[str, Any]],
                           tools: Optional[Sequence[Dict[str, Any]]]) -> ChatResult:
        url = f"{target['root']}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if target["api_key"]:
            headers["Authorization"] = f"Bearer {target['api_key']}"
        if target["provider"] == "openrouter":
            headers["HTTP-Referer"] = "https://local.social-agent"
            headers["X-Title"] = APP_NAME

        body: Dict[str, Any] = {
            "model": target["model"],
            "messages": to_openai_messages(messages, target["preserve_reasoning"]),
            "temperature": target["temperature"],
            "max_tokens": target["max_tokens"],
            "stream": False,
        }
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
            body["tool_choice"] = "auto"
        # Optional reasoning controls. DeepSeek & Kimi accept a `thinking` toggle on
        # OpenAI-compatible endpoints; OpenAI o-series uses `reasoning_effort`.
        if target["reasoning_effort"]:
            body["reasoning_effort"] = target["reasoning_effort"]
        if target["thinking"]:
            if target["provider"] in {"deepseek", "moonshot"}:
                body["thinking"] = {"type": "enabled"}
            elif not target["reasoning_effort"]:
                body["reasoning_effort"] = "medium"

        t0 = time.time()
        data = await self._request("POST", url, headers, body, target["timeout"])
        msg = ((data.get("choices") or [{}])[0].get("message") or {})
        calls: List[Dict[str, Any]] = []
        for c in (msg.get("tool_calls") or []):
            fn = c.get("function") or {}
            calls.append({
                "id": c.get("id") or short_id("call_"),
                "name": fn.get("name") or c.get("name") or "",
                "arguments": _parse_tool_arguments(fn.get("arguments")),
            })
        return ChatResult(
            text=msg.get("content") or "",
            tool_calls=calls,
            reasoning=msg.get("reasoning_content") or msg.get("reasoning") or "",
            finish_reason=(data.get("choices") or [{}])[0].get("finish_reason") or "",
            usage=data.get("usage") or {},
            provider=target["provider"], model=target["model"], protocol="openai",
            latency_ms=int((time.time() - t0) * 1000),
        )

    # ------------------------- protocol: anthropic ------------------------- #
    async def _chat_anthropic(self, target: Dict[str, Any], messages: Sequence[Dict[str, Any]],
                              tools: Optional[Sequence[Dict[str, Any]]]) -> ChatResult:
        url = f"{target['root']}/messages"
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
        }
        if target["api_key"]:
            headers["x-api-key"] = target["api_key"]
        if target["provider"] == "anthropic":
            headers["anthropic-beta"] = "interleaved-thinking-2025-05-14"

        system_prompt, anth_messages = to_anthropic_messages(messages)
        max_tokens = max(256, target["max_tokens"])
        body: Dict[str, Any] = {
            "model": target["model"],
            "max_tokens": max_tokens,
            "messages": anth_messages,
        }
        if system_prompt:
            body["system"] = system_prompt
        if tools:
            body["tools"] = [{
                "name": t["name"],
                "description": t.get("description", ""),
                "input_schema": t.get("parameters") or {"type": "object", "properties": {}},
            } for t in tools]
        if target["thinking"]:
            # Anthropic requires max_tokens > budget_tokens.
            budget = max(1024, max_tokens // 2)
            body["max_tokens"] = max(max_tokens, budget + 1024)
            body["thinking"] = {"type": "enabled", "budget_tokens": budget}
        else:
            body["temperature"] = target["temperature"]

        t0 = time.time()
        data = await self._request("POST", url, headers, body, target["timeout"])

        text_parts: List[str] = []
        reasoning_parts: List[str] = []
        calls: List[Dict[str, Any]] = []
        for block in (data.get("content") or []):
            btype = block.get("type")
            if btype == "text":
                text_parts.append(block.get("text") or "")
            elif btype == "thinking":
                reasoning_parts.append(block.get("thinking") or "")
            elif btype == "tool_use":
                calls.append({
                    "id": block.get("id") or short_id("toolu_"),
                    "name": block.get("name") or "",
                    "arguments": block.get("input") or {},
                })
        return ChatResult(
            text="".join(text_parts),
            tool_calls=calls,
            reasoning="".join(reasoning_parts),
            finish_reason=data.get("stop_reason") or "",
            usage=data.get("usage") or {},
            provider=target["provider"], model=target["model"], protocol="anthropic",
            latency_ms=int((time.time() - t0) * 1000),
        )

    # ------------------------- public: chat ------------------------- #
    async def chat(self, messages: Sequence[Dict[str, Any]],
                   tools: Optional[Sequence[Dict[str, Any]]] = None,
                   provider: Optional[str] = None, model: Optional[str] = None,
                   overrides: Optional[Dict[str, Any]] = None) -> ChatResult:
        """Send one completion, with automatic cross-provider failover in Auto mode."""
        names = self.candidate_names(provider)
        if not names:
            raise LLMError(
                "No AI provider configured. Add an API key in 'AI Providers & Endpoints' "
                "or export one of: " + ", ".join(p["env"] for p in PROVIDER_PRESETS.values()),
                retryable=False)

        failover = bool(self.cfg.get("llm.auto_failover", True)) or self.mode() == "auto"
        errors: List[str] = []
        for idx, name in enumerate(names):
            target = self.resolve_target(name, overrides)
            if model:
                target["model"] = model
            if not target["base_url"]:
                errors.append(f"{name}: no base_url configured")
                continue
            if not target["api_key"] and not target["key_optional"]:
                errors.append(f"{name}: missing API key (set {PROVIDER_PRESETS.get(name, {}).get('env', 'env var')})")
                continue
            if not target["model"]:
                # Auto-discover a model on first use.
                try:
                    found = await self.fetch_models(name)
                    ids = found.get("models") or []
                    if not ids:
                        errors.append(f"{name}: no model configured and none discovered")
                        continue
                    target["model"] = ids[0]
                    self.cfg.set(f"llm.providers.{name}.model", ids[0])
                    self.cfg.save()
                except Exception as exc:
                    errors.append(f"{name}: model discovery failed ({exc})")
                    continue
            try:
                if target["protocol"] == "anthropic":
                    result = await self._chat_anthropic(target, messages, tools)
                else:
                    result = await self._chat_openai(target, messages, tools)
                self.last_provider = name
                self.audit.log("llm", f"{name}/{target['model']} responded in {result.latency_ms}ms",
                               provider=name, model=target["model"], protocol=target["protocol"],
                               tool_calls=len(result.tool_calls), latency_ms=result.latency_ms)
                return result
            except LLMError as exc:
                errors.append(f"{name}: {exc}")
                self.audit.log("llm_error", f"{name} failed: {exc}", provider=name,
                               status=exc.status, retryable=exc.retryable)
                if exc.retryable and failover and idx < len(names) - 1:
                    continue  # 429 / 5xx / transport -> next provider
                if not exc.retryable:
                    raise LLMError(str(exc), status=exc.status, provider=name, retryable=False) from exc
                continue
            except Exception as exc:  # unexpected shape/parse errors
                errors.append(f"{name}: unexpected error: {exc}")
                continue

        raise LLMError("All providers failed:\n  - " + "\n  - ".join(errors), retryable=False)

    # ------------------------- discovery / diagnostics ------------------------- #
    def _headers_for(self, target: Dict[str, Any]) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if target["protocol"] == "anthropic":
            headers["anthropic-version"] = "2023-06-01"
            if target["api_key"]:
                headers["x-api-key"] = target["api_key"]
        elif target["api_key"]:
            headers["Authorization"] = f"Bearer {target['api_key']}"
        return headers

    async def fetch_models(self, provider: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """GET {base}/models for either protocol. Never raises — returns diagnostics."""
        if provider not in PROVIDER_PRESETS and not self.cfg.get(f"llm.providers.{provider}"):
            return {"ok": False, "models": [], "detail": f"unknown provider '{provider}'"}
        target = self.resolve_target(provider, overrides)
        if not target["base_url"]:
            return {"ok": False, "models": [], "detail": "Base URL is empty — fill it in first"}
        root = target["root"]
        url = f"{root}/models"
        try:
            data = await self._request("GET", url, self._headers_for(target), None, min(target["timeout"], 30))
            raw = data.get("data") if isinstance(data, dict) else data
            ids: List[str] = []
            for item in (raw or []):
                if isinstance(item, dict):
                    mid = item.get("id") or item.get("name") or item.get("model")
                    if mid:
                        ids.append(str(mid))
                elif isinstance(item, str):
                    ids.append(item)
            ids = sorted(dict.fromkeys(ids))
            if ids:
                self.cfg.set(f"llm.providers.{provider}.models", ids[:500])
                self.cfg.save()
            return {"ok": True, "models": ids, "detail": f"{len(ids)} models from {url}", "url": url}
        except LLMError as exc:
            preset_models = list(PROVIDER_PRESETS.get(provider, {}).get("models", []))
            return {"ok": False, "models": preset_models, "detail": str(exc), "url": url,
                    "hint": "Showing preset models instead. Check the Base URL / API key / network."}
        except Exception as exc:
            return {"ok": False, "models": [], "detail": f"{type(exc).__name__}: {exc}", "url": url}

    async def test_connection(self, provider: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Cheap reachability probe: model list, then a 1-token chat fallback."""
        target = self.resolve_target(provider, overrides)
        if not target["base_url"]:
            return {"ok": False, "detail": "Base URL is empty", "latency_ms": 0}
        t0 = time.time()
        models = await self.fetch_models(provider, overrides)
        if models.get("ok"):
            return {"ok": True, "detail": f"Connected — {models['detail']}",
                    "latency_ms": int((time.time() - t0) * 1000),
                    "models": models.get("models", [])}
        # Some gateways do not expose /models: try a minimal chat completion.
        probe_target = dict(target)
        probe_target["model"] = target["model"] or (PROVIDER_PRESETS.get(provider, {}).get("default_model") or "")
        probe_target["max_tokens"] = 1
        probe_target["thinking"] = False
        if probe_target["model"]:
            try:
                if probe_target["protocol"] == "anthropic":
                    await self._chat_anthropic(probe_target, [{"role": "user", "content": "ping"}], None)
                else:
                    await self._chat_openai(probe_target, [{"role": "user", "content": "ping"}], None)
                return {"ok": True, "detail": "Connected (chat ping ok, /models unavailable)",
                        "latency_ms": int((time.time() - t0) * 1000), "models": models.get("models", [])}
            except LLMError as exc:
                return {"ok": False, "detail": f"{models.get('detail')} | chat ping: {exc}",
                        "latency_ms": int((time.time() - t0) * 1000), "models": []}
        return {"ok": False, "detail": models.get("detail", "unreachable"),
                "latency_ms": int((time.time() - t0) * 1000), "models": []}

    async def discover(self) -> List[Dict[str, Any]]:
        """Auto-mode probe: which providers are configured AND reachable right now."""
        rows: List[Dict[str, Any]] = []
        env = self.cfg.env_snapshot()
        for name in AUTO_PROBE_ORDER:
            p = self.cfg.get(f"llm.providers.{name}", {}) or {}
            key = self.cfg.resolve_api_key(name, p)
            preset = PROVIDER_PRESETS.get(name, {})
            configured = bool(key) or bool(preset.get("key_optional"))
            row = {
                "provider": name, "label": preset.get("label", name),
                "configured": configured,
                "key_source": env.get(name) or ("config" if key else "none"),
                "reachable": False, "models": 0, "detail": "not probed",
                "base_url": p.get("base_url") or preset.get("base_url", ""),
            }
            if configured:
                res = await self.test_connection(name)
                row.update(reachable=bool(res.get("ok")), models=len(res.get("models") or []),
                           detail=res.get("detail", ""), latency_ms=res.get("latency_ms", 0))
            rows.append(row)
        return rows
