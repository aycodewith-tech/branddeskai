

# =========================================================================== #
# SECTION 7 — Tool backend abstraction
# =========================================================================== #
#
# Every browser-automation stack implements the same surface:
#     is_available()  -> bool            (is the package / CLI / server present?)
#     start()         -> ToolResult      (open browser / connect / spawn server)
#     stop()          -> None            (clean shutdown)
#     execute(action, params) -> ToolResult
#     health_check()  -> ToolResult
#
# The canonical action vocabulary (shared by all adapters) is:
#     navigate, snapshot, click, type, press, extract_text, screenshot,
#     eval, wait, back, tabs, run_task, close
# Adapters that cannot perform an action return a *diagnostic* ToolResult with
# the exact install/config hint instead of raising.
# =========================================================================== #

@dataclass
class ToolResult:
    """Uniform result envelope so the agent loop never has to special-case."""
    ok: bool = False
    action: str = ""
    backend: str = ""
    data: Any = None
    text: str = ""
    screenshot_path: str = ""
    screenshot_data_url: str = ""
    error: str = ""
    hint: str = ""
    needs_human: bool = False
    takeover_reason: str = ""

    def to_llm(self) -> str:
        """Compact JSON string handed back to the model as the tool message."""
        payload: Dict[str, Any] = {"ok": self.ok, "backend": self.backend, "action": self.action}
        if self.text:
            payload["result"] = truncate(self.text, 12000)
        if self.error:
            payload["error"] = truncate(self.error, 1500)
        if self.hint:
            payload["hint"] = self.hint
        if self.needs_human:
            payload["needs_human"] = True
            payload["takeover_reason"] = self.takeover_reason
        if self.screenshot_path:
            payload["screenshot_saved"] = self.screenshot_path
        return json.dumps(payload, ensure_ascii=False)


@dataclass
class BackendContext:
    """Everything an adapter needs from the application (no globals)."""
    cfg: ConfigStore
    audit: AuditLog
    push: Callable[[str, Dict[str, Any]], None] = lambda *a, **k: None

    def enforce_allowlist(self) -> bool:
        return bool(self.cfg.get("safety.domain_allowlist_enforced", True))

    def allowlist(self) -> List[str]:
        return list(self.cfg.get("browser.domain_allowlist", []) or [])

    def check_url(self, url: str) -> Optional[str]:
        """Return an error string when the URL is outside the allowlist."""
        if not self.enforce_allowlist():
            return None
        ok, reason = url_allowed(url, self.allowlist())
        return None if ok else f"Blocked by domain allowlist: {reason}"


class ToolBackend:
    """Abstract base class for every automation adapter."""

    id: str = "base"
    label: str = "Base Backend"
    role: str = ""
    install_hint: str = ""
    actions: List[str] = []

    def __init__(self, ctx: BackendContext) -> None:
        self.ctx = ctx
        self._available: bool = False
        self._diag: str = "not probed"
        self._started: bool = False
        self._lock = asyncio.Lock()

    # ---- lifecycle (overridden) ---- #
    def is_available(self) -> bool:            # pragma: no cover - overridden
        return False

    async def start(self) -> ToolResult:       # pragma: no cover - overridden
        return self._diag_result("start")

    async def stop(self) -> None:              # pragma: no cover - overridden
        return None

    async def execute(self, action: str, params: Dict[str, Any]) -> ToolResult:  # pragma: no cover
        return self._diag_result(action)

    async def health_check(self) -> ToolResult:
        """Default health check: package availability + live probe if started."""
        ok = self.is_available()
        return ToolResult(
            ok=ok, action="health_check", backend=self.id,
            text=f"{self.label}: {'available' if ok else 'unavailable'} — {self._diag}",
            error="" if ok else self._diag, hint="" if ok else self.install_hint,
        )

    # ---- helpers ---- #
    def _diag_result(self, action: str) -> ToolResult:
        """Standard 'this adapter cannot do that yet' envelope with install hint."""
        self.is_available()
        return ToolResult(
            ok=False, action=action, backend=self.id,
            error=f"{self.label} is unavailable: {self._diag}",
            hint=self.install_hint,
        )

    def _guard_url(self, url: str, action: str = "navigate") -> Optional[ToolResult]:
        err = self.ctx.check_url(url)
        if err:
            self.ctx.audit.log("blocked", err, backend=self.id, url=url)
            return ToolResult(ok=False, action=action, backend=self.id, error=err,
                              hint="Add the domain in 'Browser Tools & MCP Hub' → Domain allowlist.")
        return None

    def _save_shot(self, png_bytes: bytes, tag: str = "shot") -> Tuple[str, str]:
        """Persist a screenshot and return (path, data-url) for inline UI preview."""
        try:
            SHOT_DIR.mkdir(parents=True, exist_ok=True)
            name = f"{self.id}_{tag}_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}_{short_id()}.png"
            path = SHOT_DIR / name
            path.write_bytes(png_bytes)
            b64 = base64.b64encode(png_bytes).decode("ascii")
            return str(path), f"data:image/png;base64,{b64}"
        except Exception as exc:
            self.ctx.audit.log("warn", f"screenshot save failed: {exc}", backend=self.id)
            return "", ""

    def _finish(self, action: str, text: str, *, shot: Tuple[str, str] = ("", ""),
                needs_human: bool = False, reason: str = "", data: Any = None) -> ToolResult:
        """Build a successful ToolResult, flagging human takeover when detected."""
        if not needs_human:
            pat = detect_human_takeover(text)
            if pat:
                needs_human, reason = True, f"page matched human-verification pattern /{pat}/"
        return ToolResult(ok=True, action=action, backend=self.id, text=text, data=data,
                          screenshot_path=shot[0], screenshot_data_url=shot[1],
                          needs_human=needs_human, takeover_reason=reason)


# =========================================================================== #
# SECTION 8 — Adapter 1: Playwright (+ Playwright MCP)
# =========================================================================== #

class PlaywrightBackend(ToolBackend):
    """
    Accessibility-snapshot & DOM control across Chromium / Firefox / WebKit.

    * Deterministic flows: navigate → snapshot → click/type by ref, text or CSS.
    * Persistent profile (`browser.user_data_dir`) OR reusable auth state
      (`browser.storage_state` = storage_state.json exported with
      `context.storage_state(path=...)`).
    * Optional tracing (context.tracing) and video recording.
    * MCP mode: if an MCP server named "playwright" is enabled in the config,
      `execute` forwards the action to that server instead of the local API.
    """

    id = "playwright"
    label = "Playwright + Playwright MCP"
    role = "Accessibility-snapshot & DOM control across Chromium/Firefox/WebKit"
    install_hint = "pip install playwright && python -m playwright install chromium"
    actions = ["navigate", "snapshot", "click", "type", "press", "extract_text", "screenshot",
               "eval", "wait", "back", "tabs", "close"]

    def __init__(self, ctx: BackendContext) -> None:
        super().__init__(ctx)
        self._pw = None            # async_playwright() instance
        self._ctx = None           # BrowserContext
        self._page = None          # active Page
        self._engine = "chromium"

    # ---- availability ---- #
    def is_available(self) -> bool:
        try:
            import playwright.async_api  # noqa: F401
            self._available = True
            self._diag = "playwright import ok"
        except Exception as exc:
            self._available = False
            self._diag = f"playwright not installed ({exc})"
        return self._available

    # ---- lifecycle ---- #
    async def start(self) -> ToolResult:
        async with self._lock:
            if self._started and self._ctx:
                return ToolResult(ok=True, action="start", backend=self.id,
                                  text=f"{self.label} already running")
            if not self.is_available():
                return self._diag_result("start")
            from playwright.async_api import async_playwright

            b = self.ctx.cfg.get("browser", {}) or {}
            headless = bool(b.get("headless", False))
            slow_mo = safe_int(b.get("slow_mo_ms", 0), 0)
            viewport = b.get("viewport") or {"width": 1440, "height": 900}
            udd = Path(str(b.get("user_data_dir") or (CONFIG_DIR / "browser_profile"))).expanduser()
            state_path = Path(str(b.get("storage_state") or (CONFIG_DIR / "storage_state.json"))).expanduser()
            self._engine = (b.get("engine") or "chromium").lower()
            if self._engine not in {"chromium", "firefox", "webkit"}:
                self._engine = "chromium"

            self._pw = await async_playwright().start()
            launcher = getattr(self._pw, self._engine)
            kwargs: Dict[str, Any] = {"headless": headless, "slow_mo": slow_mo, "viewport": viewport}
            if b.get("record_video"):
                (SHOT_DIR / "video").mkdir(parents=True, exist_ok=True)
                kwargs["record_video_dir"] = str(SHOT_DIR / "video")
                kwargs["record_video_size"] = viewport

            errors: List[str] = []
            # 1) preferred: persistent profile (keeps you logged in across runs)
            try:
                udd.mkdir(parents=True, exist_ok=True)
                self._ctx = await launcher.launch_persistent_context(str(udd), **kwargs)
            except Exception as exc:
                errors.append(f"persistent profile failed: {exc}")
                # 2) fallback: ephemeral context + storage_state.json
                try:
                    browser = await launcher.launch(headless=headless, slow_mo=slow_mo)
                    ctx_kwargs: Dict[str, Any] = {"viewport": viewport}
                    if state_path.exists():
                        ctx_kwargs["storage_state"] = str(state_path)
                    self._ctx = await browser.new_context(**ctx_kwargs)
                except Exception as exc2:
                    errors.append(f"ephemeral context failed: {exc2}")
                    await self.stop()
                    return ToolResult(ok=False, action="start", backend=self.id,
                                      error=" | ".join(errors), hint=self.install_hint)

            if b.get("tracing"):
                try:
                    await self._ctx.tracing.start(screenshots=True, snapshots=True, sources=False)
                    self.ctx.audit.log("browser", "playwright tracing started", backend=self.id)
                except Exception as exc:
                    self.ctx.audit.log("warn", f"tracing failed: {exc}", backend=self.id)

            self._page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()
            self._started = True
            self.ctx.audit.log("browser", f"playwright started ({self._engine}, headless={headless})",
                               backend=self.id)
            return ToolResult(ok=True, action="start", backend=self.id,
                              text=f"Playwright {self._engine} started (headless={headless}, profile={udd})")

    async def stop(self) -> None:
        async with self._lock:
            try:
                if self._ctx is not None:
                    if self.ctx.cfg.get("browser.tracing", False):
                        try:
                            trace_path = SHOT_DIR / f"trace_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
                            SHOT_DIR.mkdir(parents=True, exist_ok=True)
                            await self._ctx.tracing.stop(path=str(trace_path))
                        except Exception:
                            pass
                    try:
                        state_path = Path(str(self.ctx.cfg.get("browser.storage_state", ""))).expanduser()
                        if str(state_path):
                            state_path.parent.mkdir(parents=True, exist_ok=True)
                            await self._ctx.storage_state(path=str(state_path))
                    except Exception:
                        pass
                    await self._ctx.close()
            except Exception:
                pass
            finally:
                try:
                    if self._pw is not None:
                        await self._pw.stop()
                except Exception:
                    pass
                self._ctx = None
                self._page = None
                self._pw = None
                self._started = False

    async def health_check(self) -> ToolResult:
        if not self.is_available():
            return ToolResult(ok=False, action="health_check", backend=self.id,
                              error=self._diag, hint=self.install_hint)
        if not self._started:
            return ToolResult(ok=True, action="health_check", backend=self.id,
                              text=f"{self.label} installed; browser not launched yet")
        try:
            url = self._page.url if self._page else "about:blank"
            return ToolResult(ok=True, action="health_check", backend=self.id,
                              text=f"{self.label} running ({self._engine}) on {url}")
        except Exception as exc:
            return ToolResult(ok=False, action="health_check", backend=self.id, error=str(exc))

    # ---- dispatch ---- #
    async def execute(self, action: str, params: Dict[str, Any]) -> ToolResult:
        # MCP passthrough when the Playwright MCP server is enabled in the hub.
        mcp = self._mcp_bridge()
        if mcp is not None and action in {"snapshot", "click", "type", "navigate"}:
            return await mcp.forward(action, params)
        if not self.is_available():
            return self._diag_result(action)
        if not self._started:
            started = await self.start()
            if not started.ok:
                return started
        handler = getattr(self, f"_act_{action}", None)
        if handler is None:
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=f"unsupported action '{action}'",
                              hint=f"{self.label} supports: {', '.join(self.actions)}")
        try:
            return await handler(params or {})
        except Exception as exc:
            self.ctx.audit.log("tool_error", f"{self.id}.{action}: {exc}", backend=self.id)
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=f"{type(exc).__name__}: {exc}",
                              hint="Check the selector/ref, or take a snapshot first.")

    def _mcp_bridge(self):
        return None  # wired by ToolRegistry (see McpBackendBridge in Section 15)

    # ---- actions ---- #
    async def _act_navigate(self, p: Dict[str, Any]) -> ToolResult:
        url = str(p.get("url") or "").strip()
        if not url:
            return ToolResult(ok=False, action="navigate", backend=self.id, error="url is required")
        blocked = self._guard_url(url)
        if blocked:
            return blocked
        await self._page.goto(url, wait_until="domcontentloaded", timeout=safe_int(p.get("timeout_ms"), 45000))
        try:
            await self._page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        title = await self._page.title()
        shot = self._save_shot(await self._page.screenshot(type="png"), "nav")
        return self._finish("navigate", f"Navigated to {self._page.url}\nTitle: {title}", shot=shot,
                            data={"url": self._page.url, "title": title})

    async def _act_snapshot(self, p: Dict[str, Any]) -> ToolResult:
        """ARIA snapshot (preferred, compact) with visible-text fallback."""
        text = ""
        try:
            text = await self._page.locator("body").aria_snapshot()
        except Exception:
            try:
                text = await self._page.inner_text("body")
            except Exception as exc:
                return ToolResult(ok=False, action="snapshot", backend=self.id, error=str(exc))
        shot = self._save_shot(await self._page.screenshot(type="png"), "snap")
        limit = safe_int(p.get("max_chars"), 8000)
        body = wrap_untrusted(truncate(text, limit), source=f"page:{self._page.url}")
        return self._finish("snapshot", f"Page: {self._page.url}\n{body}", shot=shot,
                            data={"url": self._page.url})

    async def _act_click(self, p: Dict[str, Any]) -> ToolResult:
        target = self._resolve_target(p)
        if target is None:
            return ToolResult(ok=False, action="click", backend=self.id,
                              error="provide one of: ref, selector, text, or role+name")
        await target.click(timeout=safe_int(p.get("timeout_ms"), 15000))
        shot = self._save_shot(await self._page.screenshot(type="png"), "click")
        return self._finish("click", f"Clicked {p.get('ref') or p.get('selector') or p.get('text')}",
                            shot=shot)

    async def _act_type(self, p: Dict[str, Any]) -> ToolResult:
        target = self._resolve_target(p)
        if target is None:
            return ToolResult(ok=False, action="type", backend=self.id,
                              error="provide one of: ref, selector, text, or role+name")
        value = str(p.get("value") or p.get("text_value") or "")
        await target.click(timeout=safe_int(p.get("timeout_ms"), 15000))
        await target.fill(value)
        if p.get("submit"):
            await self._page.keyboard.press("Enter")
            try:
                await self._page.wait_for_load_state("domcontentloaded", timeout=8000)
            except Exception:
                pass
        shot = self._save_shot(await self._page.screenshot(type="png"), "type")
        return self._finish("type", f"Typed {len(value)} chars into the field"
                            + (" and submitted" if p.get("submit") else ""), shot=shot)

    async def _act_press(self, p: Dict[str, Any]) -> ToolResult:
        await self._page.keyboard.press(str(p.get("key") or "Enter"))
        return self._finish("press", f"Pressed {p.get('key') or 'Enter'}")

    async def _act_extract_text(self, p: Dict[str, Any]) -> ToolResult:
        selector = str(p.get("selector") or "body")
        raw = await self._page.inner_text(selector)
        limit = safe_int(p.get("max_chars"), 6000)
        return self._finish("extract_text",
                            wrap_untrusted(truncate(raw, limit), source=f"{self._page.url} :: {selector}"))

    async def _act_screenshot(self, p: Dict[str, Any]) -> ToolResult:
        shot = self._save_shot(await self._page.screenshot(type="png", full_page=bool(p.get("full_page"))), "manual")
        return self._finish("screenshot", f"Screenshot saved to {shot[0]}", shot=shot)

    async def _act_eval(self, p: Dict[str, Any]) -> ToolResult:
        js = str(p.get("script") or p.get("js") or "")
        if not js:
            return ToolResult(ok=False, action="eval", backend=self.id, error="script is required")
        # Read-only posture: extraction JS is fine, cookie/localStorage dumps are not.
        if re.search(r"(document\.cookie|localStorage|sessionStorage|password|token)", js, re.I):
            return ToolResult(ok=False, action="eval", backend=self.id,
                              error="eval blocked: script touches cookies/storage/credentials",
                              hint="Use snapshot/extract_text instead.")
        result = await self._page.evaluate(js)
        return self._finish("eval", wrap_untrusted(json.dumps(result, default=str)[:6000],
                                                   source="eval-result"))

    async def _act_wait(self, p: Dict[str, Any]) -> ToolResult:
        if p.get("selector"):
            await self._page.wait_for_selector(str(p["selector"]), timeout=safe_int(p.get("timeout_ms"), 15000))
            return self._finish("wait", f"Selector appeared: {p['selector']}")
        ms = min(safe_int(p.get("ms"), 1500), 30000)
        await self._page.wait_for_timeout(ms)
        return self._finish("wait", f"Waited {ms}ms")

    async def _act_back(self, p: Dict[str, Any]) -> ToolResult:
        await self._page.go_back()
        return self._finish("back", f"Went back to {self._page.url}")

    async def _act_tabs(self, p: Dict[str, Any]) -> ToolResult:
        pages = self._ctx.pages if self._ctx else []
        listing = [{"index": i, "url": pg.url, "title": (await pg.title() if pg else "")}
                   for i, pg in enumerate(pages)]
        if p.get("open"):
            self._page = await self._ctx.new_page()
            await self._page.goto(str(p["open"]))
            return self._finish("tabs", f"Opened tab {self._page.url}")
        if p.get("select") is not None:
            self._page = pages[safe_int(p.get("select"), 0)]
            return self._finish("tabs", f"Switched to {self._page.url}")
        return self._finish("tabs", json.dumps(listing), data=listing)

    async def _act_close(self, p: Dict[str, Any]) -> ToolResult:
        await self.stop()
        return ToolResult(ok=True, action="close", backend=self.id, text="Browser closed")

    # ---- target resolution (ref / selector / text / role+name) ---- #
    def _resolve_target(self, p: Dict[str, Any]):
        page = self._page
        if p.get("ref"):
            ref = str(p["ref"]).lstrip("@")
            # agent-browser style @e1 refs map to our own data-ref markers, then ARIA.
            for cand in (f"[data-ref='{ref}']", f"[data-e1='{ref}']", f"#{ref}"):
                loc = page.locator(cand)
                if loc.count() > 0:
                    return loc.first
            return page.get_by_role("button").first if False else page.locator(f"text={ref}").first
        if p.get("selector"):
            return page.locator(str(p["selector"])).first
        if p.get("text"):
            return page.get_by_text(str(p["text"]), exact=bool(p.get("exact", False))).first
        if p.get("role"):
            kwargs: Dict[str, Any] = {}
            if p.get("name"):
                kwargs["name"] = str(p["name"])
            return page.get_by_role(str(p["role"]), **kwargs).first
        return None


# =========================================================================== #
# SECTION 9 — Adapter 2: Chrome DevTools MCP / Puppeteer (CDP)
# =========================================================================== #

class ChromeDevtoolsBackend(PlaywrightBackend):
    """
    CDP-level inspection & control.

    * Attaches to an EXISTING Chrome started with
      `chrome --remote-debugging-port=9222 --user-data-dir=/tmp/chrome-debug`
      (uses Playwright's connect_over_cdp when available).
    * Without Playwright it still works read-only over the raw CDP HTTP
      endpoint: /json/version, /json/list  (live session / tab inspection).
    * Console + network capture is enabled on the attached pages.
    * Prefers the "chrome-devtools" MCP server when it is enabled in the hub.
    """

    id = "chrome_devtools"
    label = "Chrome DevTools MCP / Puppeteer (CDP)"
    role = "CDP-level inspection & browser control (attach to a live Chrome)"
    install_hint = ("Start Chrome with: chrome --remote-debugging-port=9222 "
                    "--user-data-dir=/tmp/chrome-debug   |   optional MCP: npx -y chrome-devtools-mcp@latest")
    actions = ["attach", "navigate", "snapshot", "click", "type", "extract_text", "screenshot",
               "console", "network", "tabs", "eval", "close"]

    def __init__(self, ctx: BackendContext) -> None:
        super().__init__(ctx)
        self._console: Deque[Dict[str, Any]] = deque(maxlen=300)
        self._network: Deque[Dict[str, Any]] = deque(maxlen=300)
        self._browser = None

    def is_available(self) -> bool:
        """Available when Playwright can drive CDP OR the raw endpoint answers."""
        try:
            import playwright.async_api  # noqa: F401
            self._available = True
            self._diag = "playwright CDP driver available"
            return True
        except Exception:
            pass
        url = str(self.ctx.cfg.get("browser.cdp_url") or "http://127.0.0.1:9222")
        try:
            if httpx is not None:
                r = httpx.get(f"{url}/json/version", timeout=3.0)
                self._available = r.status_code == 200
                self._diag = (f"raw CDP endpoint reachable at {url}" if self._available
                              else f"CDP endpoint returned HTTP {r.status_code}")
            else:
                self._available = False
                self._diag = "httpx missing for raw CDP probing"
        except Exception as exc:
            self._available = False
            self._diag = f"no Chrome listening on {url} ({type(exc).__name__})"
        return self._available

    async def start(self) -> ToolResult:
        if self._started:
            return ToolResult(ok=True, action="start", backend=self.id, text="already attached")
        cdp_url = str(self.ctx.cfg.get("browser.cdp_url") or "http://127.0.0.1:9222")
        try:
            import playwright.async_api  # noqa: F401
            from playwright.async_api import async_playwright
        except Exception:
            if self.is_available():  # raw read-only mode
                self._started = True
                return ToolResult(ok=True, action="start", backend=self.id,
                                  text=f"Attached read-only to Chrome DevTools at {cdp_url} "
                                       f"(install playwright for full control)")
            return self._diag_result("start")

        try:
            self._pw = await async_playwright().start()
            self._browser = await self._pw.chromium.connect_over_cdp(cdp_url)
            self._ctx = self._browser.contexts[0] if self._browser.contexts else await self._browser.new_context()
            self._page = self._ctx.pages[0] if self._ctx.pages else await self._ctx.new_page()
            # Wire console + network capture for this page.
            self._page.on("console", lambda m: self._console.append(
                {"ts": utcnow_iso(), "type": m.type, "text": truncate(m.text, 500)}))
            self._page.on("request", lambda r: self._network.append(
                {"ts": utcnow_iso(), "method": r.method, "url": truncate(r.url, 300)}))
            self._started = True
            self.ctx.audit.log("browser", f"attached to Chrome CDP at {cdp_url}", backend=self.id)
            return ToolResult(ok=True, action="start", backend=self.id,
                              text=f"Attached to Chrome via CDP at {cdp_url} ({len(self._ctx.pages)} tabs)")
        except Exception as exc:
            self._started = False
            return ToolResult(ok=False, action="start", backend=self.id,
                              error=f"CDP attach failed: {exc}", hint=self.install_hint)

    async def stop(self) -> None:
        # Never close the user's Chrome: detach only and restore the base state.
        try:
            if self._browser is not None:
                await self._browser.close()
        except Exception:
            pass
        try:
            if self._pw is not None:
                await self._pw.stop()
        except Exception:
            pass
        self._browser = None
        self._pw = None
        self._ctx = None
        self._page = None
        self._started = False

    async def _act_console(self, p: Dict[str, Any]) -> ToolResult:
        return self._finish("console", wrap_untrusted(json.dumps(list(self._console)[-60:], indent=1),
                                                     source="browser-console"))

    async def _act_network(self, p: Dict[str, Any]) -> ToolResult:
        return self._finish("network", wrap_untrusted(json.dumps(list(self._network)[-80:], indent=1),
                                                     source="browser-network"))

    async def _act_attach(self, p: Dict[str, Any]) -> ToolResult:
        if p.get("cdp_url"):
            self.ctx.cfg.set("browser.cdp_url", str(p["cdp_url"]))
            self.ctx.cfg.save()
        return await self.start()

    async def _act_tabs(self, p: Dict[str, Any]) -> ToolResult:
        if not self._started and not self.is_available():
            return self._diag_result("tabs")
        if not self._started:
            attached = await self.start()
            if not attached.ok:
                return attached
        return await super()._act_tabs(p)


# =========================================================================== #
# SECTION 10 — Adapter 3: Vercel `agent-browser` (Rust CLI + MCP)
# =========================================================================== #

class AgentBrowserBackend(ToolBackend):
    """
    Wraps the `agent-browser` CLI (Rust) which exposes compact `@e1` element refs
    and named sessions.

        agent-browser --session social open https://x.com
        agent-browser --session social snapshot          -> "@e1 Search  @e2 Home ..."
        agent-browser --session social click @e1
        agent-browser --session social fill @e2 "hello"

    * Named session ids come from `browser.agent_browser_session`.
    * `@e1` refs are parsed out of snapshot output and returned verbatim to the
      model so it can reference elements by ref instead of by CSS selector.
    * Domain allowlist is enforced before `open`, and mutating actions are gated
      by the registry's approval pipeline.
    """

    id = "agent_browser"
    label = "Vercel agent-browser (Rust CLI + MCP)"
    role = "Compact @e1 element refs + named sessions over a Rust CLI"
    install_hint = "npm i -g agent-browser   (or cargo install agent-browser) — then `agent-browser --help`"
    actions = ["navigate", "snapshot", "click", "type", "extract_text", "screenshot", "tabs", "close"]

    REF_RE = re.compile(r"@e(\d+)")

    def _binary(self) -> str:
        return str(self.ctx.cfg.get("browser.agent_browser_bin") or "agent-browser")

    def _session(self) -> str:
        return str(self.ctx.cfg.get("browser.agent_browser_session") or "social")

    def is_available(self) -> bool:
        binary = self._binary()
        path = shutil.which(binary) or (binary if Path(binary).exists() else None)
        self._available = bool(path)
        self._diag = f"found {path}" if path else f"'{binary}' not found on PATH"
        return self._available

    async def start(self) -> ToolResult:
        if not self.is_available():
            return self._diag_result("start")
        self._started = True
        ver = await self._run_cli(["--version"])
        return ToolResult(ok=True, action="start", backend=self.id,
                          text=f"agent-browser ready (session '{self._session()}') :: {ver[1].strip()[:80]}")

    async def stop(self) -> None:
        if self._started and self.is_available():
            await self._run_cli(["close"], timeout=15)
        self._started = False

    async def _run_cli(self, args: List[str], timeout: int = 60) -> Tuple[int, str, str]:
        """Run `agent-browser --session <id> …` without blocking the event loop."""
        cmd = [self._binary(), "--session", self._session()] + args
        def _run() -> Tuple[int, str, str]:
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
                return proc.returncode, proc.stdout or "", proc.stderr or ""
            except FileNotFoundError as exc:
                return 127, "", f"{exc}"
            except subprocess.TimeoutExpired:
                return 124, "", f"timed out after {timeout}s"
            except Exception as exc:
                return 1, "", f"{type(exc).__name__}: {exc}"
        return await asyncio.get_running_loop().run_in_executor(None, _run)

    @staticmethod
    def parse_refs(text: str) -> List[Dict[str, str]]:
        """Extract '@eN <description>' pairs from snapshot output."""
        refs: List[Dict[str, str]] = []
        for line in (text or "").splitlines():
            m = re.search(r"(@e\d+)\s*(.*)", line)
            if m:
                refs.append({"ref": m.group(1), "label": m.group(2).strip()[:160]})
        return refs

    async def execute(self, action: str, params: Dict[str, Any]) -> ToolResult:
        if not self.is_available():
            return self._diag_result(action)
        params = params or {}
        try:
            if action == "navigate":
                url = str(params.get("url") or "")
                blocked = self._guard_url(url)
                if blocked:
                    return blocked
                rc, out, err = await self._run_cli(["open", url])
                return self._wrap_rc("navigate", rc, out or f"opened {url}", err)
            if action == "snapshot":
                rc, out, err = await self._run_cli(["snapshot"])
                refs = self.parse_refs(out)
                body = wrap_untrusted(truncate(out, safe_int(params.get("max_chars"), 8000)),
                                      source="agent-browser snapshot")
                header = f"{len(refs)} element refs found (use @eN in click/type)\n"
                return self._wrap_rc("snapshot", rc, header + body, err, data={"refs": refs})
            if action == "click":
                ref = str(params.get("ref") or "")
                if ref and not ref.startswith("@"):
                    ref = "@" + ref.lstrip("@")
                args = ["click", ref] if ref else ["click", str(params.get("selector") or params.get("text") or "")]
                rc, out, err = await self._run_cli(args)
                return self._wrap_rc("click", rc, out or f"clicked {ref or params.get('selector')}", err)
            if action == "type":
                ref = str(params.get("ref") or "")
                if ref and not ref.startswith("@"):
                    ref = "@" + ref.lstrip("@")
                value = str(params.get("value") or "")
                rc, out, err = await self._run_cli(["fill", ref, value])
                if rc == 0 and params.get("submit"):
                    rc, out2, err = await self._run_cli(["press", "Enter"])
                    out = (out or "") + (out2 or "")
                return self._wrap_rc("type", rc, out or f"filled {ref}", err)
            if action == "extract_text":
                rc, out, err = await self._run_cli(["read", str(params.get("ref") or "")])
                return self._wrap_rc("extract_text", rc,
                                     wrap_untrusted(truncate(out, 6000), source="agent-browser read"), err)
            if action == "screenshot":
                target = str(SHOT_DIR / f"agentbrowser_{short_id()}.png")
                SHOT_DIR.mkdir(parents=True, exist_ok=True)
                rc, out, err = await self._run_cli(["screenshot", target])
                data_url = ""
                if Path(target).exists():
                    data_url = "data:image/png;base64," + base64.b64encode(Path(target).read_bytes()).decode()
                return ToolResult(ok=rc == 0, action="screenshot", backend=self.id,
                                  text=f"screenshot -> {target}" if rc == 0 else (err or out),
                                  screenshot_path=target if Path(target).exists() else "",
                                  screenshot_data_url=data_url, error=err if rc else "")
            if action == "tabs":
                rc, out, err = await self._run_cli(["tabs"])
                return self._wrap_rc("tabs", rc, out, err)
            if action == "close":
                rc, out, err = await self._run_cli(["close"])
                self._started = False
                return self._wrap_rc("close", rc, out or "session closed", err)
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=f"unsupported action '{action}'",
                              hint=f"{self.label} supports: {', '.join(self.actions)}")
        except Exception as exc:
            return ToolResult(ok=False, action=action, backend=self.id, error=f"{type(exc).__name__}: {exc}")

    def _wrap_rc(self, action: str, rc: int, out: str, err: str, data: Any = None) -> ToolResult:
        if rc != 0:
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=(err or out or f"exit code {rc}").strip()[:800],
                              hint="Run `agent-browser --help` to confirm the sub-command syntax.")
        return self._finish(action, (out or "").strip()[:12000], data=data)


# =========================================================================== #
# SECTION 11 — Adapter 4: Browser Use (SDK / Cloud / MCP)
# =========================================================================== #

class BrowserUseBackend(ToolBackend):
    """
    Goal-driven LLM browser agent over CDP — ideal for shifting UI layouts and
    composer/form interactions where CSS selectors rot.

    Modes (`browser.browser_use.mode`):
      * sdk   — local `browser_use.Agent(task=..., llm=...)` (pip install browser-use)
      * cloud — Browser Use Cloud REST API (BROWSER_USE_API_KEY + base_url)
      * mcp   — forward to an MCP server (see the MCP section of the hub)
    """

    id = "browser_use"
    label = "Browser Use (SDK / Cloud / MCP)"
    role = "Goal-driven LLM browser agent over CDP"
    install_hint = ("pip install browser-use        # local SDK\n"
                    "or set BROWSER_USE_API_KEY     # cloud\n"
                    "or enable an MCP server        # mcp mode")
    actions = ["run_task", "navigate", "snapshot", "close"]

    def _mode(self) -> str:
        return str(self.ctx.cfg.get("browser.browser_use.mode") or "sdk").lower()

    def is_available(self) -> bool:
        mode = self._mode()
        if mode == "sdk":
            try:
                import browser_use  # noqa: F401
                self._available, self._diag = True, "browser_use SDK import ok"
            except Exception as exc:
                self._available, self._diag = False, f"browser_use SDK not importable ({exc})"
        elif mode == "cloud":
            key = os.environ.get(str(self.ctx.cfg.get("browser.browser_use.api_key_env") or "BROWSER_USE_API_KEY"), "")
            self._available = bool(key)
            self._diag = "cloud API key present" if key else "BROWSER_USE_API_KEY is not set"
        else:
            self._available = True
            self._diag = "mcp mode (handled by the MCP bridge)"
        return self._available

    async def start(self) -> ToolResult:
        if not self.is_available():
            return self._diag_result("start")
        self._started = True
        return ToolResult(ok=True, action="start", backend=self.id,
                          text=f"Browser Use ready in '{self._mode()}' mode")

    async def stop(self) -> None:
        self._started = False

    async def execute(self, action: str, params: Dict[str, Any]) -> ToolResult:
        params = params or {}
        if action == "run_task":
            return await self._run_task(params)
        if action in {"navigate", "snapshot"}:
            self.is_available()
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=f"Browser Use is goal-driven; use run_task instead of '{action}'",
                              hint="Call browser_run_task with a natural-language goal, e.g. "
                                   "'Open x.com, write a post about our launch and stop before posting'.")
        if action == "close":
            await self.stop()
            return ToolResult(ok=True, action="close", backend=self.id, text="Browser Use session closed")
        return self._diag_result(action)

    async def _run_task(self, p: Dict[str, Any]) -> ToolResult:
        goal = str(p.get("goal") or p.get("task") or "").strip()
        if not goal:
            return ToolResult(ok=False, action="run_task", backend=self.id, error="goal is required")
        url = str(p.get("url") or "").strip()
        if url:
            blocked = self._guard_url(url, "run_task")
            if blocked:
                return blocked
            goal = f"Start at {url}. {goal}"
        mode = self._mode()

        if mode == "cloud":
            base = str(self.ctx.cfg.get("browser.browser_use.base_url") or "https://api.browser-use.com").rstrip("/")
            env_name = str(self.ctx.cfg.get("browser.browser_use.api_key_env") or "BROWSER_USE_API_KEY")
            key = os.environ.get(env_name, "")
            if not key:
                return self._diag_result("run_task")
            if httpx is None:
                return ToolResult(ok=False, action="run_task", backend=self.id, error="httpx missing")
            try:
                async with httpx.AsyncClient(timeout=180) as client:
                    resp = await client.post(f"{base}/api/v1/tasks",
                                             headers={"X-Browser-Use-API-Key": key,
                                                      "Content-Type": "application/json"},
                                             json={"task": goal})
                    data = resp.json() if resp.content else {}
                    if resp.status_code >= 400:
                        return ToolResult(ok=False, action="run_task", backend=self.id,
                                          error=f"Browser Use Cloud HTTP {resp.status_code}: {str(data)[:300]}")
                return self._finish("run_task", json.dumps(data, default=str)[:8000], data=data)
            except Exception as exc:
                return ToolResult(ok=False, action="run_task", backend=self.id, error=str(exc))

        if mode == "sdk":
            if not self.is_available():
                return self._diag_result("run_task")
            def _run() -> str:
                from browser_use import Agent  # type: ignore
                agent = Agent(task=goal)
                res = agent.run()
                # browser_use returns either a coroutine or a final result obj
                if asyncio.iscoroutine(res):
                    res = asyncio.get_event_loop().run_until_complete(res)
                return str(getattr(res, "final_result", lambda: res)() if hasattr(res, "final_result") else res)
            try:
                out = await asyncio.get_running_loop().run_in_executor(None, _run)
                return self._finish("run_task", wrap_untrusted(truncate(out, 8000), source="browser-use"))
            except Exception as exc:
                return ToolResult(ok=False, action="run_task", backend=self.id,
                                  error=f"{type(exc).__name__}: {exc}",
                                  hint="browser-use needs an LLM key; try cloud or mcp mode if this is a local env issue.")

        # mcp mode -> the registry's MCP bridge handles it
        return ToolResult(ok=False, action="run_task", backend=self.id,
                          error="mcp mode: enable an MCP server for Browser Use in the hub",
                          hint=self.install_hint)


# =========================================================================== #
# SECTION 12 — Adapter 5: Stagehand (SDK / MCP)
# =========================================================================== #

class StagehandBackend(ToolBackend):
    """
    Hybrid code + natural-language automation: `act` / `observe` / `extract`.

    Keep sensitive login + navigation steps deterministic (scripted), and hand
    only the drift-prone composer/form steps to Stagehand.
    """

    id = "stagehand"
    label = "Stagehand (SDK / MCP)"
    role = "Hybrid code + natural-language act / observe / extract"
    install_hint = ("npm i -g @browserbasehq/stagehand   (Node SDK)  —  or run it as MCP:\n"
                    "npx -y @browserbasehq/stagehand-mcp   (set STAGEHAND_API_KEY)")
    actions = ["act", "observe", "extract", "run_task"]

    def _mode(self) -> str:
        return str(self.ctx.cfg.get("browser.stagehand.mode") or "sdk").lower()

    def is_available(self) -> bool:
        if self._mode() == "mcp":
            self._available, self._diag = True, "mcp mode (handled by the MCP bridge)"
            return True
        try:
            import stagehand  # type: ignore  # noqa: F401
            self._available, self._diag = True, "stagehand python package import ok"
        except Exception as exc:
            self._available = False
            self._diag = f"stagehand SDK not importable ({exc})"
        return self._available

    async def start(self) -> ToolResult:
        if not self.is_available():
            return self._diag_result("start")
        self._started = True
        return ToolResult(ok=True, action="start", backend=self.id,
                          text=f"Stagehand ready in '{self._mode()}' mode")

    async def stop(self) -> None:
        self._started = False

    async def execute(self, action: str, params: Dict[str, Any]) -> ToolResult:
        params = params or {}
        if action not in {"act", "observe", "extract", "run_task"}:
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=f"unsupported action '{action}'",
                              hint=f"{self.label} supports: {', '.join(self.actions)}")
        if not self.is_available():
            return self._diag_result(action)
        instruction = str(params.get("instruction") or params.get("goal") or params.get("query") or "")
        if not instruction:
            return ToolResult(ok=False, action=action, backend=self.id,
                              error="instruction is required (natural-language step)")

        def _run() -> str:
            from stagehand import Stagehand  # type: ignore
            page_or_client = Stagehand(
                env="LOCAL" if self._mode() == "sdk" else "BROWSERBASE",
                model_name=str(self.ctx.cfg.get("browser.stagehand.model") or "gpt-4.1-mini"),
            )
            if hasattr(page_or_client, "init"):
                page_or_client.init()
            page = getattr(page_or_client, "page", page_or_client)
            if action == "act":
                return str(page.act(instruction))
            if action == "observe":
                return str(page.observe(instruction))
            return str(page.extract(instruction))

        try:
            out = await asyncio.get_running_loop().run_in_executor(None, _run)
            return self._finish(action, wrap_untrusted(truncate(out, 8000), source=f"stagehand.{action}"))
        except Exception as exc:
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=f"{type(exc).__name__}: {exc}", hint=self.install_hint)


# =========================================================================== #
# SECTION 13 — Adapter 6: Skyvern (REST API or MCP)
# =========================================================================== #

class SkyvernBackend(ToolBackend):
    """
    Workflow-oriented AI browser automation over a REST API.

    POST {base_url}/api/v1/tasks  with header  x-api-key: SKYVERN_API_KEY
    Polls the task, and maps Skyvern's "waiting for human/review" states onto the
    UI approval modal (needs_human=True) so multi-step forms/uploads can pause
    for a human checkpoint.
    """

    id = "skyvern"
    label = "Skyvern (workflow AI automation)"
    role = "Multi-step form/upload workflows via REST or MCP"
    install_hint = ("export SKYVERN_API_KEY=...   (get it at https://app.skyvern.com)\n"
                    "or self-host: docker run -p 8000:8000 skyvern/skyvern  then set base_url")
    actions = ["run_task", "status", "close"]

    def _base(self) -> str:
        return str(self.ctx.cfg.get("browser.skyvern.base_url") or "https://api.skyvern.com").rstrip("/")

    def _key(self) -> str:
        env_name = str(self.ctx.cfg.get("browser.skyvern.api_key_env") or "SKYVERN_API_KEY")
        return os.environ.get(env_name, "")

    def is_available(self) -> bool:
        if httpx is None:
            self._available, self._diag = False, "httpx is required (pip install httpx)"
            return False
        key = self._key()
        self._available = bool(key)
        self._diag = f"api key present ({'…' + key[-4:] if key else 'missing'})"
        if not key:
            self._diag = "SKYVERN_API_KEY is not set"
        return self._available

    async def start(self) -> ToolResult:
        if not self.is_available():
            return self._diag_result("start")
        self._started = True
        return ToolResult(ok=True, action="start", backend=self.id,
                          text=f"Skyvern client ready against {self._base()}")

    async def stop(self) -> None:
        self._started = False

    async def execute(self, action: str, params: Dict[str, Any]) -> ToolResult:
        params = params or {}
        if not self.is_available():
            return self._diag_result(action)
        if action == "run_task":
            return await self._run_task(params)
        if action == "status":
            task_id = str(params.get("task_id") or "")
            if not task_id:
                return ToolResult(ok=False, action="status", backend=self.id, error="task_id is required")
            return await self._poll(task_id)
        if action == "close":
            await self.stop()
            return ToolResult(ok=True, action="close", backend=self.id, text="Skyvern session closed")
        return self._diag_result(action)

    async def _run_task(self, p: Dict[str, Any]) -> ToolResult:
        goal = str(p.get("goal") or p.get("task") or p.get("prompt") or "").strip()
        url = str(p.get("url") or "").strip()
        if not goal:
            return ToolResult(ok=False, action="run_task", backend=self.id, error="goal is required")
        if url:
            blocked = self._guard_url(url, "run_task")
            if blocked:
                return blocked
        payload = {
            "prompt": goal,
            "url": url or "https://example.com",
            "data_extraction_schema": p.get("schema"),
            "proxy_location": "US",
            "wait_for_completion": False,
        }
        if self.ctx.cfg.get("browser.skyvern.workflow_id"):
            payload["workflow_id"] = self.ctx.cfg.get("browser.skyvern.workflow_id")
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.post(f"{self._base()}/api/v1/tasks",
                                         headers={"x-api-key": self._key(),
                                                  "Content-Type": "application/json"},
                                         json=payload)
                if resp.status_code >= 400:
                    return ToolResult(ok=False, action="run_task", backend=self.id,
                                      error=f"Skyvern HTTP {resp.status_code}: {resp.text[:300]}")
                data = resp.json()
        except Exception as exc:
            return ToolResult(ok=False, action="run_task", backend=self.id, error=str(exc))
        task_id = str(data.get("task_id") or data.get("id") or "")
        self.ctx.push("log", {"level": "info", "text": f"Skyvern task {task_id} started"})
        return await self._poll(task_id, fallback=data)

    async def _poll(self, task_id: str, fallback: Optional[Dict[str, Any]] = None) -> ToolResult:
        if not task_id:
            return self._finish("status", json.dumps(fallback or {}, default=str)[:4000], data=fallback)
        deadline = time.time() + 120
        last: Dict[str, Any] = {}
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                while time.time() < deadline:
                    resp = await client.get(f"{self._base()}/api/v1/tasks/{task_id}",
                                            headers={"x-api-key": self._key()})
                    if resp.status_code >= 400:
                        return ToolResult(ok=False, action="status", backend=self.id,
                                          error=f"Skyvern HTTP {resp.status_code}: {resp.text[:200]}")
                    last = resp.json()
                    status = str(last.get("status") or "").lower()
                    if status in {"completed", "failed", "terminated"}:
                        break
                    if status in {"waiting_for_review", "needs_human", "paused", "awaiting_input"}:
                        return ToolResult(ok=True, action="run_task", backend=self.id,
                                          text=wrap_untrusted(json.dumps(last, default=str)[:6000],
                                                              source="skyvern-task"),
                                          needs_human=True,
                                          takeover_reason=f"Skyvern task {task_id} paused for review ({status})")
                    await asyncio.sleep(4)
        except Exception as exc:
            return ToolResult(ok=False, action="status", backend=self.id, error=str(exc))
        return self._finish("run_task", wrap_untrusted(json.dumps(last, default=str)[:6000],
                                                       source="skyvern-task"), data=last)


# =========================================================================== #
# SECTION 14 — Adapter 7: Selenium (local WebDriver or remote Grid)
# =========================================================================== #

class SeleniumBackend(ToolBackend):
    """
    WebDriver automation — local drivers or a remote Selenium Grid
    (`browser.selenium.grid_url`, e.g. http://selenium-hub:4444/wd/hub) for
    existing enterprise browser fleets. Selenium's API is synchronous, so every
    call is pushed onto a worker thread to keep the asyncio loop responsive.
    """

    id = "selenium"
    label = "Selenium (WebDriver / Grid)"
    role = "WebDriver automation incl. remote Selenium Grid fleets"
    install_hint = "pip install selenium   (Chrome: also install chromedriver or use Selenium Manager)"
    actions = ["navigate", "snapshot", "click", "type", "extract_text", "screenshot", "back", "close"]

    def __init__(self, ctx: BackendContext) -> None:
        super().__init__(ctx)
        self._driver = None

    def is_available(self) -> bool:
        try:
            import selenium  # noqa: F401
            self._available = True
            self._diag = f"selenium {getattr(selenium, '__version__', '')} import ok"
        except Exception as exc:
            self._available = False
            self._diag = f"selenium not installed ({exc})"
        return self._available

    async def start(self) -> ToolResult:
        if not self.is_available():
            return self._diag_result("start")
        if self._driver is not None:
            return ToolResult(ok=True, action="start", backend=self.id, text="already running")

        def _make():
            from selenium import webdriver  # type: ignore
            from selenium.webdriver.chrome.options import Options as ChromeOptions
            from selenium.webdriver.chrome.service import Service as ChromeService
            from selenium.webdriver.firefox.options import Options as FirefoxOptions

            s = self.ctx.cfg.get("browser.selenium", {}) or {}
            browser = str(s.get("browser") or "chrome").lower()
            grid = str(s.get("grid_url") or "").strip()
            headless = bool(self.ctx.cfg.get("browser.headless", False))
            if browser == "firefox":
                opts = FirefoxOptions()
                if headless:
                    opts.add_argument("-headless")
                if grid:
                    return webdriver.Remote(command_executor=grid, options=opts)
                return webdriver.Firefox(options=opts)
            opts = ChromeOptions()
            if headless:
                opts.add_argument("--headless=new")
            opts.add_argument("--window-size=1440,900")
            opts.add_argument("--disable-blink-features=AutomationControlled")
            udd = str(self.ctx.cfg.get("browser.user_data_dir") or "")
            if udd:
                Path(udd).expanduser().mkdir(parents=True, exist_ok=True)
                opts.add_argument(f"--user-data-dir={Path(udd).expanduser()}")
            if grid:
                return webdriver.Remote(command_executor=grid, options=opts)
            driver_path = str(s.get("driver_path") or "")
            return webdriver.Chrome(service=ChromeService(driver_path or None), options=opts)

        try:
            self._driver = await asyncio.get_running_loop().run_in_executor(None, _make)
            self._started = True
            return ToolResult(ok=True, action="start", backend=self.id,
                              text=f"Selenium {self.ctx.cfg.get('browser.selenium.browser', 'chrome')} started "
                                   f"{'(grid)' if self.ctx.cfg.get('browser.selenium.grid_url') else '(local)'}")
        except Exception as exc:
            self._driver = None
            return ToolResult(ok=False, action="start", backend=self.id,
                              error=f"{type(exc).__name__}: {exc}", hint=self.install_hint)

    async def stop(self) -> None:
        d, self._driver = self._driver, None
        self._started = False
        if d is not None:
            await asyncio.get_running_loop().run_in_executor(None, lambda: _quiet(d.quit))

    async def execute(self, action: str, params: Dict[str, Any]) -> ToolResult:
        if not self.is_available():
            return self._diag_result(action)
        if self._driver is None:
            started = await self.start()
            if not started.ok:
                return started
        params = params or {}
        fn = getattr(self, f"_act_{action}", None)
        if fn is None:
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=f"unsupported action '{action}'",
                              hint=f"{self.label} supports: {', '.join(self.actions)}")
        try:
            return await fn(params)
        except Exception as exc:
            return ToolResult(ok=False, action=action, backend=self.id,
                              error=f"{type(exc).__name__}: {exc}")

    # ---- actions (each runs its WebDriver calls on a worker thread) ---- #
    async def _io(self, fn: Callable[[], Any]) -> Any:
        return await asyncio.get_running_loop().run_in_executor(None, fn)

    async def _act_navigate(self, p: Dict[str, Any]) -> ToolResult:
        url = str(p.get("url") or "")
        if not url:
            return ToolResult(ok=False, action="navigate", backend=self.id, error="url is required")
        blocked = self._guard_url(url)
        if blocked:
            return blocked
        await self._io(lambda: self._driver.get(url))
        title = await self._io(lambda: self._driver.title)
        png = await self._io(lambda: self._driver.get_screenshot_as_png())
        return self._finish("navigate", f"Navigated to {await self._io(lambda: self._driver.current_url)}\nTitle: {title}",
                            shot=self._save_shot(png, "nav"))

    async def _act_snapshot(self, p: Dict[str, Any]) -> ToolResult:
        from selenium.webdriver.common.by import By  # type: ignore
        body = await self._io(lambda: self._driver.find_element(By.TAG_NAME, "body").text)
        png = await self._io(lambda: self._driver.get_screenshot_as_png())
        return self._finish("snapshot", wrap_untrusted(truncate(body, 8000), source="selenium:body"),
                            shot=self._save_shot(png, "snap"))

    async def _act_click(self, p: Dict[str, Any]) -> ToolResult:
        from selenium.webdriver.common.by import By  # type: ignore
        if p.get("selector"):
            by, value = _selenium_locator(str(p["selector"]))
            if p.get("text") or p.get("css"):
                value = str(p.get("css") or p["selector"])
                by = By.CSS_SELECTOR
        elif p.get("text"):
            by, value = By.XPATH, f"//*[contains(normalize-space(.), '{p['text']}')]"
        else:
            return ToolResult(ok=False, action="click", backend=self.id, error="selector or text required")
        el = await self._io(lambda: self._driver.find_element(by, value))
        await self._io(lambda: el.click())
        png = await self._io(lambda: self._driver.get_screenshot_as_png())
        return self._finish("click", f"Clicked {value}", shot=self._save_shot(png, "click"))

    async def _act_type(self, p: Dict[str, Any]) -> ToolResult:
        from selenium.webdriver.common.by import By  # type: ignore
        from selenium.webdriver.common.keys import Keys  # type: ignore
        value = str(p.get("value") or "")
        if p.get("selector"):
            by, loc = _selenium_locator(str(p["selector"]))
        elif p.get("text"):
            by, loc = By.XPATH, f"//*[contains(normalize-space(.), '{p['text']}')]"
        else:
            return ToolResult(ok=False, action="type", backend=self.id, error="selector or text required")
        el = await self._io(lambda: self._driver.find_element(by, loc))
        await self._io(lambda: el.clear())
        await self._io(lambda: el.send_keys(value))
        if p.get("submit"):
            await self._io(lambda: el.send_keys(Keys.ENTER))
        return self._finish("type", f"Typed {len(value)} chars into {loc}")

    async def _act_extract_text(self, p: Dict[str, Any]) -> ToolResult:
        from selenium.webdriver.common.by import By  # type: ignore
        sel = str(p.get("selector") or "body")
        by, loc = _selenium_locator(sel)
        txt = await self._io(lambda: self._driver.find_element(by, loc).text)
        return self._finish("extract_text", wrap_untrusted(truncate(txt, 6000), source=f"selenium:{sel}"))

    async def _act_screenshot(self, p: Dict[str, Any]) -> ToolResult:
        png = await self._io(lambda: self._driver.get_screenshot_as_png())
        shot = self._save_shot(png, "manual")
        return self._finish("screenshot", f"Screenshot saved to {shot[0]}", shot=shot)

    async def _act_back(self, p: Dict[str, Any]) -> ToolResult:
        await self._io(lambda: self._driver.back())
        return self._finish("back", "Went back")

    async def _act_close(self, p: Dict[str, Any]) -> ToolResult:
        await self.stop()
        return ToolResult(ok=True, action="close", backend=self.id, text="Selenium driver closed")


def _selenium_locator(selector: str) -> Tuple[Any, str]:
    """Map 'css=...', 'xpath=...' or a bare CSS selector to a Selenium locator."""
    from selenium.webdriver.common.by import By  # type: ignore
    sel = (selector or "").strip()
    if sel.startswith("xpath="):
        return By.XPATH, sel[6:]
    if sel.startswith("css="):
        return By.CSS_SELECTOR, sel[4:]
    if sel.startswith("//") or sel.startswith("(//"):
        return By.XPATH, sel
    return By.CSS_SELECTOR, sel


def _quiet(fn: Callable[[], Any]) -> None:
    """Run a cleanup callable, swallowing every exception (shutdown paths)."""
    try:
        fn()
    except Exception:
        pass


# =========================================================================== #
# SECTION 15 — Minimal MCP stdio client + MCP-backed adapter bridge
# =========================================================================== #

class MCPClient:
    """
    Tiny JSON-RPC 2.0 client for MCP stdio servers (newline-delimited JSON, with
    Content-Length framing tolerated on read). No `mcp` package required — but if
    the server is missing we surface the exact command that failed.
    """

    def __init__(self, name: str, command: str, args: Sequence[str], timeout: float = 30.0) -> None:
        self.name = name
        self.command = command
        self.args = list(args)
        self.timeout = timeout
        self.proc: Optional[asyncio.subprocess.Process] = None
        self.tools: List[Dict[str, Any]] = []
        self._id = 0
        self._lock = asyncio.Lock()

    async def start(self) -> Tuple[bool, str]:
        if self.proc is not None:
            return True, "already running"
        exe = shutil.which(self.command)
        if not exe:
            return False, (f"MCP server '{self.name}': command '{self.command}' not found on PATH. "
                           f"Install it, e.g. `npm i -g {self.command}` or `npx -y {self.command}`.")
        try:
            self.proc = await asyncio.create_subprocess_exec(
                exe, *self.args,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, limit=4 * 1024 * 1024)
        except Exception as exc:
            return False, f"MCP server '{self.name}' failed to spawn: {exc}"
        try:
            await self._rpc("initialize", {
                "protocolVersion": "2025-06-18",
                "capabilities": {"roots": {}, "sampling": {}},
                "clientInfo": {"name": APP_NAME, "version": APP_VERSION},
            })
            await self._notify("notifications/initialized", {})
            listed = await self._rpc("tools/list", {})
            self.tools = (listed or {}).get("tools", []) or []
            return True, f"connected — {len(self.tools)} tools"
        except Exception as exc:
            return False, f"MCP handshake with '{self.name}' failed: {exc}"

    async def _notify(self, method: str, params: Dict[str, Any]) -> None:
        if not self.proc or not self.proc.stdin:
            return
        self.proc.stdin.write((json.dumps({"jsonrpc": "2.0", "method": method, "params": params}) + "\n").encode())
        await self.proc.stdin.drain()

    async def _rpc(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if not self.proc or not self.proc.stdin or not self.proc.stdout:
            raise RuntimeError("MCP server is not running")
        async with self._lock:
            self._id += 1
            rid = self._id
            self.proc.stdin.write((json.dumps({"jsonrpc": "2.0", "id": rid, "method": method,
                                               "params": params}) + "\n").encode())
            await self.proc.stdin.drain()
            deadline = time.time() + self.timeout
            while time.time() < deadline:
                try:
                    line = await asyncio.wait_for(self.proc.stdout.readline(), timeout=max(0.1, deadline - time.time()))
                except asyncio.TimeoutError:
                    break
                if not line:
                    raise RuntimeError("MCP server closed stdout")
                text = line.decode("utf-8", "replace").strip()
                if not text:
                    continue
                if text.lower().startswith("content-length"):
                    length = int(text.split(":")[1].strip())
                    await self.proc.stdout.readexactly(1)  # blank line
                    payload = await self.proc.stdout.readexactly(length)
                    text = payload.decode("utf-8", "replace")
                try:
                    msg = json.loads(text)
                except Exception:
                    continue  # server logging noise on stdout
                if msg.get("id") != rid:
                    continue  # notification or unrelated response
                if "error" in msg:
                    raise RuntimeError(str(msg["error"]))
                return msg.get("result") or {}
            raise RuntimeError(f"MCP '{self.name}' timed out on {method}")

    async def call_tool(self, tool: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        return await self._rpc("tools/call", {"name": tool, "arguments": arguments or {}})

    async def stop(self) -> None:
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            if p.stdin:
                p.stdin.close()
            await asyncio.wait_for(p.wait(), timeout=3)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass


class MCPBackendBridge(ToolBackend):
    """
    A ToolBackend that fronts ANY configured MCP server (stdio or SSE), so the
    hub can expose third-party MCP servers as first-class adapters.
    """

    def __init__(self, ctx: BackendContext, server_cfg: Dict[str, Any]) -> None:
        super().__init__(ctx)
        self.server_cfg = server_cfg or {}
        self.id = f"mcp:{self.server_cfg.get('name', 'server')}"
        self.label = f"MCP · {self.server_cfg.get('name', 'server')}"
        self.role = f"MCP server ({self.server_cfg.get('transport', 'stdio')})"
        self.install_hint = (f"Configure this server in 'Browser Tools & MCP Hub': "
                             f"command={self.server_cfg.get('command')} args={self.server_cfg.get('args')}")
        self.actions = ["list_tools", "call_tool"]
        self.client: Optional[MCPClient] = None

    def is_available(self) -> bool:
        transport = str(self.server_cfg.get("transport") or "stdio").lower()
        if transport == "sse":
            self._available = bool(self.server_cfg.get("url"))
            self._diag = f"SSE endpoint {self.server_cfg.get('url')}"
        else:
            cmd = str(self.server_cfg.get("command") or "")
            self._available = bool(cmd and shutil.which(cmd))
            self._diag = (f"command '{cmd}' found" if self._available
                          else f"command '{cmd}' not on PATH")
        return self._available

    async def start(self) -> ToolResult:
        if not self.is_available():
            return self._diag_result("start")
        transport = str(self.server_cfg.get("transport") or "stdio").lower()
        if transport == "sse":
            # SSE transport: verify the endpoint answers, then track it as started.
            if httpx is None:
                return ToolResult(ok=False, action="start", backend=self.id, error="httpx missing")
            try:
                async with httpx.AsyncClient(timeout=10) as c:
                    r = await c.get(str(self.server_cfg.get("url")))
                self._started = r.status_code < 500
                return ToolResult(ok=self._started, action="start", backend=self.id,
                                  text=f"SSE endpoint answered HTTP {r.status_code}")
            except Exception as exc:
                return ToolResult(ok=False, action="start", backend=self.id, error=str(exc))
        self.client = MCPClient(str(self.server_cfg.get("name", "mcp")),
                                str(self.server_cfg.get("command")), self.server_cfg.get("args") or [])
        ok, detail = await self.client.start()
        self._started = ok
        self.ctx.audit.log("mcp", f"{self.id}: {detail}", backend=self.id)
        return ToolResult(ok=ok, action="start", backend=self.id,
                          text=detail if ok else "", error="" if ok else detail,
                          data={"tools": [t.get("name") for t in (self.client.tools if self.client else [])]})

    async def stop(self) -> None:
        if self.client:
            await self.client.stop()
        self.client = None
        self._started = False

    async def execute(self, action: str, params: Dict[str, Any]) -> ToolResult:
        if not self._started:
            started = await self.start()
            if not started.ok:
                return started
        if action in {"list_tools", "snapshot", "tabs"}:
            tools = self.client.tools if self.client else []
            return self._finish("list_tools", json.dumps(
                [{"name": t.get("name"), "description": truncate(t.get("description", ""), 200)}
                 for t in tools], indent=1))
        if action in {"call_tool", "run_task"}:
            tool = str(params.get("tool") or params.get("name") or "")
            if not tool:
                return ToolResult(ok=False, action=action, backend=self.id, error="tool name is required")
            if not self.client:
                return self._diag_result(action)
            try:
                res = await self.client.call_tool(tool, params.get("arguments") or params.get("params") or {})
                return self._finish(action, wrap_untrusted(json.dumps(res, default=str)[:8000],
                                                           source=f"{self.id}:{tool}"), data=res)
            except Exception as exc:
                return ToolResult(ok=False, action=action, backend=self.id, error=str(exc))
        return self._diag_result(action)
