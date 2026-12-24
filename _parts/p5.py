

# =========================================================================== #
# SECTION 19 — Application object (owns the asyncio loop + event pump)
# =========================================================================== #

class SocialAgentApp:
    """
    Glue between the three concurrency worlds:

      * pywebview's GUI thread  (js_api methods arrive here)
      * a dedicated asyncio loop running on a daemon thread (all networking,
        browser automation, LLM calls)
      * the WebView's JS world  (receives events via `window.SA.onEvent`)

    Everything that mutates UI state goes through `push()`, which is
    thread-safe and falls back to the JS poller (`poll_events`) whenever
    `evaluate_js` is not available (e.g. window not ready yet).
    """

    def __init__(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        SHOT_DIR.mkdir(parents=True, exist_ok=True)

        self.cfg = ConfigStore()
        self.audit = AuditLog()
        self.idem = IdempotencyStore()
        self.limiter = RateLimiter()
        self.router = LLMRouter(self.cfg, self.audit)

        # Thread-safe event ring + monotonic sequence (JS de-dupes on seq).
        self._events: Deque[Dict[str, Any]] = deque(maxlen=600)
        self._seq = 0
        self._evt_lock = threading.Lock()
        self._js_lock = threading.Lock()
        self.window = None

        self.bctx = BackendContext(self.cfg, self.audit, self.push)
        self.registry = ToolRegistry(self.bctx)
        self.ctx = AppContext(self.cfg, self.audit, self.idem, self.limiter,
                              self.router, self.registry, self.push)
        self.loop_agent = AgentLoop(self.ctx)

        # Dedicated asyncio loop on a daemon thread.
        self.aio_loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_aio, name="social-agent-aio", daemon=True)
        self._thread.start()

        self.audit.log("app_start", f"{APP_NAME} {APP_VERSION} on {platform.platform()}")

    # ------------------------- asyncio plumbing ------------------------- #
    def _run_aio(self) -> None:
        asyncio.set_event_loop(self.aio_loop)
        self.aio_loop.run_forever()

    def submit(self, coro, timeout: float = 180.0):
        """Run a coroutine on the app loop from any thread and wait for it."""
        fut = asyncio.run_coroutine_threadsafe(coro, self.aio_loop)
        return fut.result(timeout=timeout)

    def spawn(self, coro) -> None:
        """Fire-and-forget scheduling (used for agent runs)."""
        asyncio.run_coroutine_threadsafe(coro, self.aio_loop)

    def shutdown(self) -> None:
        try:
            self.loop_agent.stop()
        except Exception:
            pass
        try:
            asyncio.run_coroutine_threadsafe(self.registry.stop_all(), self.aio_loop).result(10)
        except Exception:
            pass
        try:
            self.aio_loop.call_soon_threadsafe(self.aio_loop.stop)
        except Exception:
            pass

    # ------------------------- event pump ------------------------- #
    def push(self, kind: str, payload: Optional[Dict[str, Any]] = None) -> None:
        """Thread-safe: record an event and try to deliver it to the WebView now."""
        with self._evt_lock:
            self._seq += 1
            ev = {"seq": self._seq, "kind": kind, "payload": payload or {}, "ts": utcnow_iso()}
            self._events.append(ev)
        self._deliver(ev)

    def _deliver(self, ev: Dict[str, Any]) -> None:
        win = self.window
        if win is None:
            return
        try:
            blob = json.dumps(ev, ensure_ascii=False, default=str)
            # Guarded call: if window.SA is not defined yet, this is a no-op and
            # the JS poller will pick the event up from poll_events() instead.
            js = f"(window.SA && window.SA.onEvent({blob}), true)"
            with self._js_lock:
                win.evaluate_js(js)
        except Exception:
            pass

    def poll_events(self, since: int = 0, limit: int = 200) -> List[Dict[str, Any]]:
        with self._evt_lock:
            return [e for e in list(self._events) if e["seq"] > since][-limit:]

    # ------------------------- state snapshot ------------------------- #
    def state(self) -> Dict[str, Any]:
        return {
            "config": self.cfg.public_config(),
            "backends": self.registry.descriptors(),
            "active_backend": self.registry.active_id(),
            "logs": self.audit.tail(300),
            "idempotency": self.idem.listing(200),
            "rate": self.limiter.snapshot(),
            "running": self.loop_agent.running,
            "env": self.cfg.env_snapshot(),
            "meta": self.cfg.public_config().get("meta", {}),
        }


# =========================================================================== #
# SECTION 20 — The JS bridge (`window.pywebview.api.*`)
# =========================================================================== #

class Api:
    """
    Every public method here becomes `window.pywebview.api.<name>()` in JS and
    returns a JSON-serialisable dict. Long-running work is scheduled on the app
    loop; results stream back through `window.SA.onEvent` (or `poll_events`).
    """

    def __init__(self, app: SocialAgentApp) -> None:
        self.app = app
        self._pump_stop = threading.Event()
        self._pump = threading.Thread(target=self._pump_worker, name="event-pump", daemon=True)
        self._pump.start()

    # ---------------- background pump (keeps UI alive even if evaluate_js fails) ----
    def _pump_worker(self) -> None:
        last_seq = 0
        while not self._pump_stop.is_set():
            time.sleep(0.35)
            win = self.app.window
            if win is None:
                continue
            try:
                with self.app._evt_lock:
                    if self.app._seq == last_seq:
                        continue
                with self.app._js_lock:
                    win.evaluate_js("(window.SA && window.SA.requestPoll && window.SA.requestPoll())")
            except Exception:
                continue

    # ---------------- state ---------------- #
    def get_state(self) -> Dict[str, Any]:
        return self.app.state()

    def poll_events(self, since: int = 0) -> List[Dict[str, Any]]:
        return self.app.poll_events(safe_int(since, 0))

    # ---------------- config ---------------- #
    def save_config(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        try:
            public = self.app.cfg.update(patch or {})
            self.app.audit.log("config", "settings updated")
            self.app.push("config", {"config": public})
            return {"ok": True, "config": public}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def set_api_key(self, provider: str, api_key: str) -> Dict[str, Any]:
        try:
            where = self.app.cfg.set_api_key(provider, api_key)
            self.app.audit.log("config", f"api key {'set' if api_key else 'cleared'} for {provider} ({where})")
            return {"ok": True, "stored_in": where, "config": self.app.cfg.public_config()}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def export_config(self) -> Dict[str, Any]:
        """Export JSON WITHOUT secrets (safe to share / commit)."""
        try:
            data = json.loads(json.dumps(self.app.cfg._data))  # includes in-memory keys
            for p in data.get("llm", {}).get("providers", {}).values():
                p["api_key"] = ""
            text = json.dumps(data, indent=2, ensure_ascii=False)
            out = CONFIG_DIR / f"social_agent_config_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            out.write_text(text, encoding="utf-8")
            return {"ok": True, "json": text, "path": str(out)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def import_config(self, json_text: str) -> Dict[str, Any]:
        try:
            data = json.loads(json_text)
            if not isinstance(data, dict):
                return {"ok": False, "error": "config must be a JSON object"}
            data.pop("presets", None)
            data.pop("meta", None)
            public = self.app.cfg.replace(data)
            self.app.audit.log("config", "config imported from JSON")
            self.app.push("config", {"config": public})
            return {"ok": True, "config": public}
        except Exception as exc:
            return {"ok": False, "error": f"invalid JSON: {exc}"}

    # ---------------- providers ---------------- #
    def fetch_models(self, provider: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        try:
            res = self.app.submit(self.app.router.fetch_models(provider, overrides or {}), timeout=45)
            self.app.push("models", {"provider": provider, **res})
            if res.get("ok"):
                return {"ok": True, "models": res.get("models", []), "detail": res.get("detail", ""),
                        "config": self.app.cfg.public_config()}
            return {"ok": False, "models": res.get("models", []), "detail": res.get("detail", ""),
                    "hint": res.get("hint", "")}
        except Exception as exc:
            return {"ok": False, "models": [], "detail": str(exc)}

    def test_connection(self, provider: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        try:
            res = self.app.submit(self.app.router.test_connection(provider, overrides or {}), timeout=60)
            self.app.push("connection", {"provider": provider, **res})
            return res
        except Exception as exc:
            return {"ok": False, "detail": str(exc), "latency_ms": 0}

    def discover_providers(self) -> Dict[str, Any]:
        try:
            rows = self.app.submit(self.app.router.discover(), timeout=120)
            return {"ok": True, "providers": rows}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "providers": []}

    # ---------------- browser backends ---------------- #
    def get_backends(self) -> List[Dict[str, Any]]:
        return self.app.registry.descriptors()

    def refresh_backends(self) -> List[Dict[str, Any]]:
        """Re-scan availability (after the user installed a package, say)."""
        self.app.registry._build()
        rows = self.app.registry.descriptors()
        self.app.push("backends", {"backends": rows})
        return rows

    def start_backend(self, backend_id: str = "") -> Dict[str, Any]:
        try:
            if backend_id:
                self.app.cfg.set("browser.backend", backend_id)
                self.app.cfg.save()
            res = self.app.submit(self.app.registry.start_active(), timeout=120)
            return {"ok": res.ok, "text": res.text, "error": res.error, "hint": res.hint}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def stop_backends(self) -> Dict[str, Any]:
        try:
            self.app.submit(self.app.registry.stop_all(), timeout=60)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def health(self, backend_id: str = "") -> Dict[str, Any]:
        try:
            backend = self.app.registry.get(backend_id) or self.app.registry.active()
            res = self.app.submit(backend.health_check(), timeout=60)
            return {"ok": res.ok, "text": res.text, "error": res.error, "hint": res.hint, "backend": backend.id}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def quick_screenshot(self) -> Dict[str, Any]:
        """One-click screenshot through the active backend (Browser Tools view)."""
        try:
            async def _shot():
                backend = self.app.registry.active()
                if not backend.is_available():
                    return ToolResult(ok=False, action="screenshot", backend=backend.id,
                                      error=f"{backend.label} is unavailable: {backend._diag}",
                                      hint=backend.install_hint)
                return await backend.execute("screenshot", {})
            res = self.app.submit(_shot(), timeout=90)
            if res.screenshot_data_url:
                self.app.push("screenshot", {"data_url": res.screenshot_data_url,
                                             "caption": f"quick screenshot · {res.backend}"})
            return {"ok": res.ok, "text": res.text, "error": res.error, "hint": res.hint,
                    "screenshot": res.screenshot_data_url}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ---------------- agent run ---------------- #
    def run_task(self, task: str) -> Dict[str, Any]:
        task = (task or "").strip()
        if not task:
            return {"ok": False, "error": "task prompt is empty"}
        if self.app.loop_agent.running:
            return {"ok": False, "error": "an agent run is already in progress"}
        self.app.audit.log("user_task", truncate(task, 500))
        self.app.spawn(self.app.loop_agent.run(task))
        return {"ok": True, "started": True}

    def stop_task(self) -> Dict[str, Any]:
        self.app.loop_agent.stop()
        return {"ok": True}

    def resolve_approval(self, approval_id: str, approved: bool) -> Dict[str, Any]:
        ok = self.app.loop_agent.resolve_approval(approval_id, approved)
        return {"ok": ok}

    # ---------------- logs / memory / safety ---------------- #
    def get_logs(self, limit: int = 300) -> List[Dict[str, Any]]:
        return self.app.audit.tail(safe_int(limit, 300))

    def get_idempotency(self) -> List[Dict[str, Any]]:
        return self.app.idem.listing(300)

    def get_rate(self) -> Dict[str, Any]:
        return {"snapshot": self.app.limiter.snapshot(),
                "limits": self.app.cfg.get("safety.rate_limits", {})}

    def reset_rate_limits(self) -> Dict[str, Any]:
        self.app.limiter.reset()
        self.app.audit.log("safety", "rate limiter reset by user")
        return {"ok": True, "rate": self.app.limiter.snapshot()}

    def reset_idempotency(self) -> Dict[str, Any]:
        self.app.idem.clear()
        self.app.audit.log("safety", "idempotency hashes cleared by user")
        return {"ok": True, "idempotency": self.app.idem.listing(200)}

    def clear_logs(self) -> Dict[str, Any]:
        try:
            self.app.audit.clear_memory()
            self.app.audit.log("safety", "audit log rotated (memory cleared, file kept)")
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_config_folder(self) -> Dict[str, Any]:
        """Reveal ~/.social_agent in the OS file manager."""
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(CONFIG_DIR)])
            elif os.name == "nt":
                os.startfile(str(CONFIG_DIR))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(CONFIG_DIR)])
            return {"ok": True, "path": str(CONFIG_DIR)}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "path": str(CONFIG_DIR)}

    def window_ready(self) -> Dict[str, Any]:
        """Called by the frontend once its DOM is live — flush a full state."""
        self.app.push("ready", {"state": self.app.state()})
        return {"ok": True}
