# BrandDesk-Social Agent AI MAc

A single-file desktop AI agent for browser-based social media work — it drives a real browser, understands images/video/audio/documents, and **never publishes, replies, DMs or deletes without your explicit approval**.

Runs as a native window on macOS (Windows and Linux use the same code path via pywebview). Everything lives in one Python file: config store, LLM router, browser backends, 58 tools, safety guardrails, agent loop, and the glassmorphic UI.

```
python3 social_agent.py              # launch the desktop app
python3 social_agent.py --selftest   # 97 headless checks, no GUI / no network
python3 social_agent.py --version
```

---

## Highlights

- **Human-in-the-loop by design.** `publish_post`, `reply_to_comment`, `send_dm`, `delete_post` and `file_delete` pause and wait for a click. Nothing is sent if you reject it.
- **7 browser backends, one interface.** Playwright, Chrome DevTools (CDP), agent-browser, Browser Use, Stagehand, Skyvern, Selenium — hot-switchable with `select_backend`.
- **Self-healing browser.** If a tab or the whole browser dies mid-run, the next action transparently adopts a live tab, opens a fresh one, or restarts the browser.
- **Local media toolkit.** 42 tools for image, video, audio, document and file work — Pillow, macOS AVFoundation, PDFKit and `textutil` do the heavy lifting. `ffmpeg` is optional.
- **Prompt-injection isolation.** Scraped page text is wrapped as untrusted data with explicit delimiters before it reaches the model.
- **Domain allowlist + rate caps + idempotency.** Blocked domains never load, repeated posts are refused without re-prompting, and duplicate actions are caught by hash.
- **6 UI views**: Agent Studio, Providers, Tools, Files & Media, Settings, Logs & Safety.

---

## Requirements

- **Python 3.9+**
- **macOS** (tested on 15.x), Windows, or Linux with a pywebview-capable GUI backend

### Core install

```bash
pip install pywebview httpx pydantic
```

### Optional extras

Every adapter degrades gracefully with an exact install hint when its package is missing — install only what you need.

```bash
# Browser automation backends
pip install playwright selenium
python -m playwright install chromium      # browser binaries for Playwright
pip install browser-use                    # Browser Use local SDK (goal-driven agent)
npm i -g agent-browser                     # Vercel agent-browser (Rust CLI + MCP)
npx -y @browserbasehq/stagehand-mcp        # Stagehand MCP server (optional)
npx -y chrome-devtools-mcp@latest          # Chrome DevTools MCP server (optional)

# Secrets
pip install keyring                        # OS-keychain-backed API key storage

# Media codecs (optional)
brew install ffmpeg                        # MP3 / extra video codecs; native tools work without it
```

`Pillow` is needed for the image tools; `image_describe` needs a vision-capable model.

---

## Quick start

1. **Launch**: `python3 social_agent.py`
2. **Providers** tab → pick a provider, paste your API key, choose a model, hit **Test**. Auto mode discovers keys from env vars and fails over; Manual mode pins one provider.
3. **Studio** tab → type a task, e.g. *"check my bio on TikTok"* or *"draft a post about our new espresso blend and publish it to X"*.
4. Approve or reject the modal when the agent wants to publish, reply, DM or delete.
5. **Logs & Safety** tab shows the full audit trail of every action.

### API keys

Keys are resolved in this priority order:

1. The key you typed in the Providers tab
2. The provider's environment variable (e.g. `DEEPSEEK_API_KEY`)
3. `~/.social_agent/.env` (`KEY=VALUE` lines, chmod 600)
4. The OS keyring (service `social_agent`, account = provider id)

Supported presets: **DeepSeek, Kimi (Moonshot), OpenAI, Anthropic, Google Gemini, OpenRouter, Groq** — plus their OpenAI-compatible and Anthropic-compatible endpoints.

---

## The 58 tools

### Browser (11)

| Tool | What it does |
|---|---|
| `browser_navigate` | Go to a URL (allowlist-enforced) |
| `browser_snapshot` | Accessibility tree of the page |
| `browser_click` | Click an element |
| `browser_type` | Type into a field |
| `browser_extract_text` | Read the page's visible text |
| `browser_screenshot` | Capture the viewport |
| `browser_wait` | Wait for a selector or delay |
| `browser_upload_file` | Attach a file to an `<input type=file>` |
| `browser_run_task` | Goal-driven task (Browser Use / Stagehand / Skyvern only) |
| `select_backend` / `browser_health` | Switch backend / report status |

### Publishing & social (5)

`publish_post`, `reply_to_comment`, `send_dm`, `delete_post`, `finish`, plus `media` attachments on the first three — so an approved post can carry an image or video.

### Image (12)

`image_info`, `image_resize` (contain/cover/stretch), `image_crop`, `image_rotate`, `image_flip`, `image_convert`, `image_compress` (target KB), `image_optimize` (x / instagram / linkedin / tiktok / youtube presets), `image_thumbnail`, `image_watermark`, `image_collage`, `image_describe`

### Video (13)

`video_info` (duration/fps/size/codec), `video_extract_frame`, `video_extract_frames`, `video_thumbnail`, `video_trim`, `video_convert`, `video_compress`, `video_resize`, `video_to_gif`, `video_extract_audio`, `video_set_speed`, `video_mute`, `video_concat`

### Audio (3)

`audio_info`, `audio_convert`, `audio_trim`

### Documents (2)

`doc_extract_text`, `doc_info` — PDF, DOCX, RTF, ODT, HTML

### Files (8)

`file_list`, `file_read`, `file_write`, `file_mkdir`, `file_copy`, `file_move`, `file_delete` *(approval-gated)*, `file_search`

### Media library & web (4)

`media_list`, `media_save`, `media_info` — read your uploads  
`web_download` — pull a URL down (allowlist-enforced)

### Tool sandbox

- Writes are only allowed inside the workspace, uploads and downloads folders.
- Reads are blocked in `~/.social_agent` (API keys), `~/.ssh` and `~/.aws`.

---

## Files & Media view

- **Drag & drop** anywhere in the window, use the native file picker, or paste paths.
- Uploads land in `~/.social_agent/uploads` with thumbnails (images and video posters), SHA-256 de-duplication, size limits, kind/dimensions/duration metadata, and a Remove button.
- **Attach** puts a file on your next task prompt — upload ids and paths are injected into the prompt, and the agent reaches them with `media_list`.
- A **tool playground** lets you run any tool directly from the UI.

---

## Settings

Three cards, every switch wired to real behaviour.

**User** — name, handle, email, timezone, language, tone, brand notes, signature, default platforms, quiet hours (actually blocks publishing).

**AI** — persona, custom instructions, verbosity, reply language, plan-first, blocked topics (blocks publishing), tool-result size, 8 tool-family toggles that really filter the schemas sent to the model, media defaults.

**App** — theme (dark/midnight/light), accent colour, interface zoom, compact density, inline screenshots, auto-scroll, timeline cap, notification + chime when a run ends, audit retention, uploads/workspace folders, max upload size, auto-start browser, confirm destructive tools, HTTP proxy.

---

## Safety guardrails

| Guardrail | Behaviour |
|---|---|
| **Human approval** | Publishing, replying, DMs and `file_delete` pause for a click. Rejection means nothing executes and nothing is recorded as done. |
| **Domain allowlist** | Blocked domains are refused before the request leaves the machine, and the attempt is audited. |
| **Quiet hours** | Publishing is refused inside the configured window. |
| **Blocked topics** | A request mentioning a blocked topic is refused before the post. |
| **Rate caps** | Caps the number of publishing actions per window. |
| **Idempotency** | Duplicate actions are refused by hash — without re-prompting you. |
| **Prompt-injection isolation** | Scraped page text is wrapped as untrusted data with delimiters the model is told to ignore as instructions. |
| **Dead-end guard** | Three identical tool failures and the loop stops with a clear reason instead of burning the step budget. |

**Output is yours to review.** The agent can get things wrong — read the approval modal before you click Approve.

---

## Where it writes

Nothing is written inside the app folder.

```
~/.social_agent/config.json       non-sensitive settings
~/.social_agent/.env              optional local API keys (chmod 600)
~/.social_agent/audit.jsonl       append-only action audit log
~/.social_agent/idempotency.json  idempotency hashes (prevents double-posting)
~/.social_agent/screenshots/      inline screenshot previews
~/.social_agent/browser_profile   Playwright persistent user-data-dir
~/.social_agent/uploads/          files you uploaded (the media library)
~/.social_agent/workspace/        sandbox where the agent writes its output
~/.social_agent/downloads/        files pulled in by web_download
```

---

## Architecture

All in one file, `social_agent.py`:

1. Config store + secret store + audit log + rate limiter + allowlist
2. Multi-provider async LLM router — OpenAI-compatible and Anthropic-compatible protocols, Auto mode via env-var discovery and failover, Manual mode override
3. `ToolBackend` abstract base class + 7 concrete browser-automation adapters + a minimal MCP stdio client
4. Tool registry and safety guardrails (approvals, prompt-injection isolation, allowlist, rate caps, idempotency)
5. Local media toolkit (image / video / audio / document / file / web) plus the `MediaLibrary` upload store
6. Async agent loop — tool-calling, max steps, abort, live UI streaming
7. pywebview JS bridge (`Api`) — thread-safe event pump into the WebView
8. Embedded HTML/CSS/JS frontend (6 views, dark glass UI, approval modal)

### Self-test

```bash
python3 social_agent.py --selftest
# → 97/97 checks passed
```

It covers the allowlist, approval gating, idempotency, quiet hours, blocked topics, the media toolkit, upload de-duplication, tool-family filtering, the system prompt, the browser recovery paths, the dead-end guard and a full headless agent loop with a fake LLM and fake browser.

---

## CLI

| Flag | Effect |
|---|---|
| `--selftest` | Run the headless self-tests and exit |
| `--debug` | Enable pywebview devtools / debug mode |
| `--version` | Print the version and exit |

---

## Known limitations

- `ffmpeg` is not installed by default. Everything core works natively; MP3 and extra video codecs need `brew install ffmpeg`, and the app picks it up automatically (Files & Media shows `ffmpeg ✗/✓`).
- `image_describe` requires a vision-capable model.
- `browser_run_task` only works on the goal-driven backends (Browser Use, Stagehand, Skyvern).
- `social_agent.py` is the file that runs; `app.py` is a kept-in-sync copy. `_parts/` holds older source fragments — ignore it unless you plan to rebuild from them.

---

## License

No license file yet — add one before publishing. Until then, all rights reserved by the author.
