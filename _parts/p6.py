

# =========================================================================== #
# SECTION 21 — Embedded frontend (HTML + CSS + JS, zero external assets)
# =========================================================================== #
# NOTE: raw string — backslashes are for JavaScript, not Python escapes.
# =========================================================================== #

HTML_UI = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Social Agent</title>
<style>
:root{
  --bg:#070a13; --panel:rgba(19,25,43,.60); --panel2:rgba(28,36,60,.55);
  --stroke:rgba(126,156,255,.16); --stroke2:rgba(126,156,255,.30);
  --txt:#e9eeff; --muted:#8b97bd; --acc:#5b8cff; --acc2:#a05bff;
  --ok:#39d98a; --warn:#ffb454; --bad:#ff5c7a; --mono:ui-monospace,SFMono-Regular,Menlo,monospace;
}
*{box-sizing:border-box}
html,body{height:100%;margin:0}
body{
  font:13px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  color:var(--txt); overflow:hidden;
  background:
    radial-gradient(1100px 760px at 8% -12%, #1b2450 0%, transparent 58%),
    radial-gradient(900px 700px at 102% -6%, #2b1b4e 0%, transparent 52%),
    radial-gradient(800px 600px at 50% 115%, #10233f 0%, transparent 60%),
    var(--bg);
}
::-webkit-scrollbar{width:9px;height:9px}
::-webkit-scrollbar-thumb{background:rgba(126,156,255,.24);border-radius:8px}
::-webkit-scrollbar-track{background:transparent}
#app{display:flex;height:100vh}
/* ---------------- sidebar ---------------- */
.sidebar{
  width:228px;flex:0 0 228px;display:flex;flex-direction:column;gap:14px;padding:18px 14px;
  background:linear-gradient(180deg,rgba(22,28,48,.78),rgba(12,16,30,.72));
  border-right:1px solid var(--stroke); backdrop-filter:blur(22px) saturate(150%);
}
.brand{display:flex;gap:10px;align-items:center;padding:4px 6px 2px}
.logo{width:32px;height:32px;border-radius:10px;flex:0 0 32px;
  background:linear-gradient(140deg,var(--acc),var(--acc2));
  box-shadow:0 0 22px rgba(91,140,255,.5);display:grid;place-items:center;font-weight:800;font-size:14px}
.brand h1{font-size:14px;margin:0;letter-spacing:.2px}
.brand span{font-size:10px;color:var(--muted);letter-spacing:.6px;text-transform:uppercase}
nav{display:flex;flex-direction:column;gap:6px;margin-top:6px}
.nav-item{
  text-align:left;padding:10px 12px;border-radius:12px;border:1px solid transparent;cursor:pointer;
  background:transparent;color:var(--muted);font:inherit;font-weight:600;transition:.18s;
  display:flex;gap:9px;align-items:center}
.nav-item:hover{background:rgba(126,156,255,.08);color:var(--txt)}
.nav-item.active{
  background:linear-gradient(120deg,rgba(91,140,255,.22),rgba(160,91,255,.16));
  border-color:var(--stroke2);color:#fff;box-shadow:inset 0 1px 0 rgba(255,255,255,.06)}
.nav-item .ico{font-size:13px;opacity:.9}
.side-foot{margin-top:auto;display:flex;flex-direction:column;gap:8px}
.pill{display:inline-flex;align-items:center;gap:7px;padding:6px 10px;border-radius:999px;
  background:rgba(126,156,255,.10);border:1px solid var(--stroke);font-size:11px;font-weight:700;
  letter-spacing:.3px;text-transform:uppercase;color:var(--muted)}
.pill .dot{width:7px;height:7px;border-radius:50%;background:var(--muted)}
.pill.run .dot{background:var(--acc);box-shadow:0 0 10px var(--acc);animation:pulse 1.1s infinite}
.pill.ok .dot{background:var(--ok);box-shadow:0 0 10px var(--ok)}
.pill.err .dot{background:var(--bad);box-shadow:0 0 10px var(--bad)}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
.small{font-size:11px;color:var(--muted)}
/* ---------------- main ---------------- */
main{flex:1;min-width:0;display:flex;flex-direction:column}
.topbar{display:flex;align-items:center;gap:12px;padding:14px 22px;border-bottom:1px solid var(--stroke);
  background:rgba(12,16,30,.35);backdrop-filter:blur(14px)}
.topbar h2{margin:0;font-size:15px;font-weight:700;letter-spacing:.2px}
.topbar .spacer{flex:1}
.chip{font-family:var(--mono);font-size:11px;padding:4px 9px;border-radius:8px;background:rgba(126,156,255,.10);
  border:1px solid var(--stroke);color:var(--muted);white-space:nowrap}
.chip b{color:var(--txt);font-weight:600}
.views{flex:1;overflow:hidden;position:relative}
.view{position:absolute;inset:0;overflow-y:auto;padding:20px 22px 28px;display:none;animation:fade .22s ease}
.view.active{display:block}
@keyframes fade{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.card{background:var(--panel);border:1px solid var(--stroke);border-radius:18px;padding:16px;
  backdrop-filter:blur(20px) saturate(150%);box-shadow:0 18px 50px rgba(0,0,0,.35)}
.card + .card{margin-top:14px}
.card h3{margin:0 0 4px;font-size:13px;font-weight:700;letter-spacing:.2px}
.card p.sub{margin:0 0 12px;color:var(--muted);font-size:12px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
label.f{display:flex;flex-direction:column;gap:5px;font-size:11px;color:var(--muted);font-weight:600;
  text-transform:uppercase;letter-spacing:.5px}
input[type=text],input[type=password],input[type=number],select,textarea{
  width:100%;padding:9px 11px;border-radius:11px;border:1px solid var(--stroke);
  background:rgba(8,12,24,.72);color:var(--txt);font:inherit;font-size:12.5px;outline:none;transition:.15s}
input:focus,select:focus,textarea:focus{border-color:var(--acc);box-shadow:0 0 0 3px rgba(91,140,255,.16)}
textarea{resize:vertical;font-family:var(--mono);font-size:12px;line-height:1.5}
button{font:inherit;font-weight:650;cursor:pointer;border-radius:11px;border:1px solid var(--stroke);
  background:rgba(126,156,255,.10);color:var(--txt);padding:9px 14px;transition:.16s}
button:hover{background:rgba(126,156,255,.20);border-color:var(--stroke2)}
button:disabled{opacity:.45;cursor:not-allowed}
button.primary{background:linear-gradient(120deg,var(--acc),var(--acc2));border-color:transparent;color:#fff;
  box-shadow:0 8px 26px rgba(91,140,255,.35)}
button.primary:hover{filter:brightness(1.08)}
button.danger{background:rgba(255,92,122,.14);border-color:rgba(255,92,122,.34);color:#ffb3c2}
button.ghost{background:transparent}
button.sm{padding:6px 10px;font-size:11.5px;border-radius:9px}
.switch{display:inline-flex;align-items:center;gap:9px;cursor:pointer;user-select:none;font-size:12px}
.switch input{display:none}
.switch .track{width:38px;height:21px;border-radius:999px;background:rgba(126,156,255,.16);
  border:1px solid var(--stroke);position:relative;transition:.18s;flex:0 0 38px}
.switch .track::after{content:"";position:absolute;top:2px;left:2px;width:15px;height:15px;border-radius:50%;
  background:var(--muted);transition:.18s}
.switch input:checked + .track{background:rgba(91,140,255,.45);border-color:var(--stroke2)}
.switch input:checked + .track::after{left:19px;background:#fff;box-shadow:0 0 10px rgba(91,140,255,.85)}
.badge{font-size:10.5px;font-weight:800;letter-spacing:.4px;text-transform:uppercase;padding:3px 8px;
  border-radius:999px;border:1px solid var(--stroke);color:var(--muted);background:rgba(126,156,255,.08)}
.badge.ok{color:#8ff0c0;border-color:rgba(57,217,138,.4);background:rgba(57,217,138,.12)}
.badge.bad{color:#ffb3c2;border-color:rgba(255,92,122,.4);background:rgba(255,92,122,.12)}
.badge.warn{color:#ffd79a;border-color:rgba(255,180,84,.4);background:rgba(255,180,84,.12)}
/* ---------------- studio ---------------- */
.studio{display:grid;grid-template-columns:1.35fr .95fr;gap:14px;height:100%}
.timeline{display:flex;flex-direction:column;gap:9px;overflow-y:auto;max-height:calc(100vh - 330px);
  padding-right:6px;min-height:180px}
.ev{border:1px solid var(--stroke);border-radius:13px;padding:10px 12px;background:rgba(12,17,32,.55);
  animation:fade .2s ease}
.ev .hd{display:flex;gap:8px;align-items:center;font-size:11px;color:var(--muted);font-weight:700;
  text-transform:uppercase;letter-spacing:.5px}
.ev .bd{margin-top:6px;font-size:12.5px;white-space:pre-wrap;word-break:break-word;font-family:var(--mono);
  color:#cfd8f7;max-height:260px;overflow:auto}
.ev.user{border-color:rgba(91,140,255,.35);background:rgba(91,140,255,.09)}
.ev.assistant{border-color:rgba(160,91,255,.3);background:rgba(160,91,255,.07)}
.ev.tool{border-color:rgba(126,156,255,.22)}
.ev.ok{border-color:rgba(57,217,138,.34)}
.ev.err{border-color:rgba(255,92,122,.38);background:rgba(255,92,122,.07)}
.ev.reason{border-style:dashed;color:var(--muted)}
.ev .args{font-family:var(--mono);font-size:11px;color:#9fb0e0;margin-top:5px;white-space:pre-wrap}
.shot img{width:100%;border-radius:12px;border:1px solid var(--stroke);margin-top:8px;display:block}
.prompt-wrap{display:flex;flex-direction:column;gap:10px}
.toolbadges{display:flex;gap:6px;flex-wrap:wrap}
.tb{font-family:var(--mono);font-size:10.5px;padding:3px 8px;border-radius:8px;border:1px solid var(--stroke);
  background:rgba(126,156,255,.08);color:var(--muted)}
.tb.on{color:#8ff0c0;border-color:rgba(57,217,138,.35);background:rgba(57,217,138,.10)}
.sidepanel{display:flex;flex-direction:column;gap:12px;overflow-y:auto;max-height:calc(100vh - 150px)}
.kv{display:flex;justify-content:space-between;gap:10px;font-size:12px;padding:5px 0;border-bottom:1px dashed rgba(126,156,255,.12)}
.kv span{color:var(--muted)}
.kv b{font-family:var(--mono);font-weight:600}
/* ---------------- cards / tables ---------------- */
.adapter{display:flex;gap:12px;align-items:flex-start;padding:12px;border-radius:14px;border:1px solid var(--stroke);
  background:rgba(12,17,32,.5);cursor:pointer;transition:.16s}
.adapter:hover{border-color:var(--stroke2);background:rgba(126,156,255,.07)}
.adapter.active{border-color:var(--acc);background:linear-gradient(120deg,rgba(91,140,255,.16),rgba(160,91,255,.10));
  box-shadow:0 0 0 1px rgba(91,140,255,.35) inset}
.adapter h4{margin:0;font-size:12.5px}
.adapter .role{font-size:11.5px;color:var(--muted);margin-top:2px}
.adapter code{font-family:var(--mono);font-size:10.5px;color:#9fb0e0;white-space:pre-wrap;word-break:break-word}
table{width:100%;border-collapse:collapse;font-size:12px}
th{text-align:left;color:var(--muted);font-size:10.5px;text-transform:uppercase;letter-spacing:.5px;
  font-weight:800;padding:7px 8px;border-bottom:1px solid var(--stroke)}
td{padding:7px 8px;border-bottom:1px solid rgba(126,156,255,.08);vertical-align:top;font-family:var(--mono);
  font-size:11.5px;color:#cfd8f7;word-break:break-word}
.scroll{max-height:290px;overflow:auto;border-radius:12px;border:1px solid var(--stroke);background:rgba(8,12,24,.4)}
/* ---------------- modal ---------------- */
.modal{position:fixed;inset:0;display:grid;place-items:center;z-index:99;background:rgba(4,6,12,.62);
  backdrop-filter:blur(8px)}
.modal.hidden{display:none}
.modal .box{width:min(620px,92vw);border-radius:20px;border:1px solid var(--stroke2);padding:20px;
  background:linear-gradient(180deg,rgba(24,31,54,.96),rgba(14,19,35,.96));
  box-shadow:0 30px 90px rgba(0,0,0,.6);animation:pop .2s ease}
@keyframes pop{from{transform:scale(.96);opacity:0}to{transform:none;opacity:1}}
.modal h3{margin:0 0 6px;font-size:15px}
.modal pre{margin:10px 0;padding:12px;border-radius:12px;border:1px solid var(--stroke);
  background:rgba(8,12,24,.75);font-family:var(--mono);font-size:11.5px;white-space:pre-wrap;
  max-height:280px;overflow:auto;color:#cfd8f7}
.modal .acts{display:flex;gap:10px;justify-content:flex-end;margin-top:12px}
.toast{position:fixed;right:18px;bottom:18px;z-index:120;display:flex;flex-direction:column;gap:8px}
.toast div{padding:10px 14px;border-radius:12px;border:1px solid var(--stroke2);background:rgba(18,24,44,.94);
  font-size:12px;max-width:380px;box-shadow:0 12px 40px rgba(0,0,0,.5);animation:fade .2s ease}
.hint{font-size:11px;color:var(--muted);line-height:1.5}
.ok-txt{color:var(--ok)} .bad-txt{color:var(--bad)} .warn-txt{color:var(--warn)}
</style>
</head>
<body>
<div id="app">
  <!-- ======================= SIDEBAR ======================= -->
  <aside class="sidebar">
    <div class="brand">
      <div class="logo">SA</div>
      <div>
        <h1>Social Agent</h1>
        <span id="verLabel">v1.0.0</span>
      </div>
    </div>
    <nav>
      <button class="nav-item active" data-view="studio"><span class="ico">◈</span> Agent Studio</button>
      <button class="nav-item" data-view="providers"><span class="ico">⬡</span> AI Providers</button>
      <button class="nav-item" data-view="tools"><span class="ico">⬢</span> Browser Tools &amp; MCP</button>
      <button class="nav-item" data-view="logs"><span class="ico">▤</span> Logs &amp; Safety</button>
    </nav>
    <div class="side-foot">
      <div class="pill" id="statusPill"><span class="dot"></span><span id="statusText">idle</span></div>
      <div class="small" id="sideProvider">provider: —</div>
      <div class="small" id="sideBackend">backend: —</div>
    </div>
  </aside>

  <!-- ======================= MAIN ======================= -->
  <main>
    <div class="topbar">
      <h2 id="viewTitle">Agent Studio</h2>
      <div class="spacer"></div>
      <div class="chip" id="chipMode">mode: <b>auto</b></div>
      <div class="chip" id="chipProvider">provider: <b>—</b></div>
      <div class="chip" id="chipSteps">step: <b>0</b></div>
      <div class="chip" id="chipRate">rate: <b>0/m · 0/h</b></div>
    </div>

    <div class="views">
      <!-- ---------------- VIEW 1: AGENT STUDIO ---------------- -->
      <section class="view active" id="view-studio">
        <div class="studio">
          <div style="display:flex;flex-direction:column;gap:12px;min-width:0">
            <div class="card prompt-wrap">
              <h3>Task prompt</h3>
              <p class="sub">Describe the social-media job. Publishing, replying and DMs always stop for your approval.</p>
              <textarea id="taskInput" rows="4" placeholder="e.g. Open x.com, read the last 10 posts from @openai, extract the themes, then draft a 280-char reply for each — do not post anything yet."></textarea>
              <div class="row">
                <button class="primary" id="runBtn">▶ Run agent</button>
                <button class="danger" id="stopBtn" disabled>■ Stop</button>
                <button class="ghost sm" id="clearBtn">Clear timeline</button>
                <div class="spacer" style="flex:1"></div>
                <div class="toolbadges" id="toolBadges"></div>
              </div>
            </div>

            <div class="card" style="flex:1;min-height:0">
              <div class="row" style="justify-content:space-between">
                <h3>Reasoning &amp; action timeline</h3>
                <span class="badge" id="tlCount">0 events</span>
              </div>
              <div class="timeline" id="timeline"></div>
            </div>
          </div>

          <div class="sidepanel">
            <div class="card">
              <h3>Live preview</h3>
              <p class="sub">Latest screenshot pushed by the active browser backend.</p>
              <div class="shot" id="shotBox"><div class="hint">No screenshot yet. Run a task that navigates or call “Quick screenshot” in Browser Tools.</div></div>
            </div>
            <div class="card">
              <h3>Run telemetry</h3>
              <div class="kv"><span>status</span><b id="tStatus">idle</b></div>
              <div class="kv"><span>active backend</span><b id="tBackend">—</b></div>
              <div class="kv"><span>provider / model</span><b id="tModel">—</b></div>
              <div class="kv"><span>protocol</span><b id="tProto">—</b></div>
              <div class="kv"><span>latency</span><b id="tLatency">—</b></div>
              <div class="kv"><span>steps used</span><b id="tSteps">0</b></div>
              <div class="kv"><span>tokens</span><b id="tTokens">—</b></div>
            </div>
            <div class="card">
              <h3>Guardrails</h3>
              <div class="kv"><span>human approval</span><b>publish · reply · DM · delete</b></div>
              <div class="kv"><span>allowlist</span><b id="tAllow">—</b></div>
              <div class="kv"><span>injection isolation</span><b>untrusted_data envelope</b></div>
              <div class="kv"><span>idempotency</span><b id="tIdem">—</b></div>
            </div>
          </div>
        </div>
      </section>

      <!-- ---------------- VIEW 2: PROVIDERS ---------------- -->
      <section class="view" id="view-providers">
        <div class="card">
          <h3>Routing mode</h3>
          <p class="sub">Auto reads API keys from environment variables, probes reachability and fails over on 429/5xx. Manual uses exactly the provider below.</p>
          <div class="row">
            <label class="switch"><input type="checkbox" id="modeAuto"><span class="track"></span><span id="modeLabel">Auto mode</span></label>
            <button class="sm" id="discoverBtn">Probe all providers</button>
            <span class="badge" id="discoverBadge">not probed</span>
          </div>
          <div class="scroll" id="discoverTable" style="margin-top:12px;display:none"></div>
        </div>

        <div class="card">
          <h3>Provider switcher</h3>
          <p class="sub">Presets ship with both an OpenAI-compatible and an Anthropic-compatible base URL.</p>
          <div class="grid3">
            <label class="f">Provider<select id="pSelect"></select></label>
            <label class="f">Protocol<select id="pProtocol">
              <option value="openai">OpenAI-compatible</option>
              <option value="anthropic">Anthropic-compatible</option>
            </select></label>
            <label class="f">Enabled<label class="switch" style="margin-top:6px"><input type="checkbox" id="pEnabled"><span class="track"></span><span class="small">use in Auto mode</span></label></label>
          </div>

          <div class="grid2" style="margin-top:12px">
            <label class="f">Base URL<input type="text" id="pBase" placeholder="https://api.deepseek.com"></label>
            <label class="f">Anthropic Base URL<input type="text" id="pAnthropicBase" placeholder="https://api.deepseek.com/anthropic"></label>
          </div>

          <div class="grid2" style="margin-top:12px">
            <label class="f">API key (masked, stored in keyring when available)<input type="password" id="pKey" placeholder="sk-..."></label>
            <label class="f">Environment variable<input type="text" id="pEnv" placeholder="DEEPSEEK_API_KEY" readonly></label>
          </div>
          <div class="row" style="margin-top:10px">
            <button class="sm primary" id="saveKeyBtn">Save key</button>
            <button class="sm" id="clearKeyBtn">Clear key</button>
            <span class="badge" id="keyStatus">no key</span>
            <span class="hint" id="keyHint"></span>
          </div>

          <div class="grid3" style="margin-top:14px">
            <label class="f">Model<select id="pModel"></select></label>
            <div style="display:flex;align-items:flex-end"><button class="sm" id="fetchModelsBtn" style="width:100%">⟳ Fetch Models</button></div>
            <div style="display:flex;align-items:flex-end"><button class="sm" id="testConnBtn" style="width:100%">⚡ Test connection</button></div>
          </div>
          <div class="row" style="margin-top:8px">
            <span class="badge" id="connBadge">not tested</span>
            <span class="hint" id="connDetail"></span>
          </div>

          <div class="grid3" style="margin-top:14px">
            <label class="f">Temperature<input type="number" id="pTemp" step="0.05" min="0" max="2"></label>
            <label class="f">Max tokens<input type="number" id="pMaxTok" step="256" min="256" max="32768"></label>
            <label class="f">Reasoning effort<select id="pEffort">
              <option value="">off</option><option value="low">low</option>
              <option value="medium">medium</option><option value="high">high</option>
            </select></label>
          </div>
          <div class="row" style="margin-top:12px">
            <label class="switch"><input type="checkbox" id="pThinking"><span class="track"></span><span>Thinking / reasoning mode</span></label>
            <span class="hint" id="pNotes"></span>
          </div>
          <div class="row" style="margin-top:14px">
            <button class="primary sm" id="saveProviderBtn">Save provider settings</button>
            <span class="hint" id="saveProviderHint"></span>
          </div>
        </div>
      </section>

      <!-- ---------------- VIEW 3: TOOLS ---------------- -->
      <section class="view" id="view-tools">
        <div class="card">
          <h3>Browser automation backends</h3>
          <p class="sub">Pick the active adapter. Unavailable adapters show the exact install / config command.</p>
          <div class="row" style="margin-bottom:12px">
            <button class="sm" id="refreshAdaptersBtn">⟳ Re-scan adapters</button>
            <button class="sm" id="startBrowserBtn">▶ Start browser</button>
            <button class="sm" id="shotBtn">◉ Quick screenshot</button>
            <button class="sm danger" id="stopBrowserBtn">■ Stop browser</button>
            <span class="badge" id="adapterBadge">—</span>
          </div>
          <div id="adapterGrid" class="grid2"></div>
        </div>

        <div class="card">
          <h3>Session profile &amp; capture</h3>
          <div class="grid2">
            <label class="f">User data dir (persistent profile)<input type="text" id="bProfile"></label>
            <label class="f">storage_state.json (reusable auth)<input type="text" id="bState"></label>
          </div>
          <div class="grid3" style="margin-top:12px">
            <label class="f">CDP endpoint<input type="text" id="bCdp" placeholder="http://127.0.0.1:9222"></label>
            <label class="f">agent-browser session<input type="text" id="bAbSession"></label>
            <label class="f">Selenium Grid URL<input type="text" id="bGrid" placeholder="http://selenium-hub:4444/wd/hub"></label>
          </div>
          <div class="row" style="margin-top:12px">
            <label class="switch"><input type="checkbox" id="bHeadless"><span class="track"></span><span>Headless</span></label>
            <label class="switch"><input type="checkbox" id="bVideo"><span class="track"></span><span>Record video</span></label>
            <label class="switch"><input type="checkbox" id="bTrace"><span class="track"></span><span>Tracing</span></label>
            <button class="sm primary" id="saveBrowserBtn">Save browser settings</button>
          </div>
        </div>

        <div class="card">
          <h3>Domain allowlist</h3>
          <p class="sub">One domain per line. Sub-domains match automatically (x.com covers mobile.x.com). Navigation outside the list is blocked.</p>
          <textarea id="allowlist" rows="6"></textarea>
          <div class="row" style="margin-top:10px">
            <button class="sm primary" id="saveAllowBtn">Save allowlist</button>
            <label class="switch"><input type="checkbox" id="bEnforce"><span class="track"></span><span>Enforce allowlist</span></label>
          </div>
        </div>

        <div class="card">
          <h3>MCP servers (stdio / SSE)</h3>
          <p class="sub">Third-party MCP servers become adapters (<code>mcp:&lt;name&gt;</code>) that the agent can call.</p>
          <div id="mcpList" class="grid2"></div>
          <div class="row" style="margin-top:10px">
            <button class="sm" id="addMcpBtn">+ Add server</button>
            <button class="sm primary" id="saveMcpBtn">Save MCP config</button>
          </div>
        </div>
      </section>

      <!-- ---------------- VIEW 4: LOGS & SAFETY ---------------- -->
      <section class="view" id="view-logs">
        <div class="grid2">
          <div class="card">
            <h3>Rate limits</h3>
            <p class="sub">Sliding-window caps applied to state-changing actions.</p>
            <div class="grid2">
              <label class="f">Per minute<input type="number" id="rlMin" min="1" max="120"></label>
              <label class="f">Per hour<input type="number" id="rlHour" min="1" max="2000"></label>
            </div>
            <div class="grid2" style="margin-top:12px">
              <label class="f">Max agent steps<input type="number" id="maxSteps" min="1" max="60"></label>
              <label class="f">Idempotency window (h)<input type="number" id="idemWin" min="1" max="720"></label>
            </div>
            <div class="row" style="margin-top:12px">
              <button class="sm primary" id="saveSafetyBtn">Save safety settings</button>
              <button class="sm" id="resetRateBtn">Reset rate counter</button>
              <span class="badge" id="rateBadge">0/m · 0/h</span>
            </div>
            <div class="row" style="margin-top:12px">
              <label class="switch"><input type="checkbox" id="blockDup"><span class="track"></span><span>Block duplicate actions</span></label>
              <label class="switch"><input type="checkbox" id="wrapUntrusted"><span class="track"></span><span>Wrap page text as untrusted</span></label>
            </div>
          </div>

          <div class="card">
            <h3>Config import / export</h3>
            <p class="sub">Exports never include API keys. Paste a JSON config to import it.</p>
            <div class="row">
              <button class="sm" id="exportBtn">⭳ Export JSON</button>
              <button class="sm" id="importBtn">⭱ Import JSON</button>
              <button class="sm ghost" id="openFolderBtn">Open config folder</button>
              <button class="sm" id="resetIdemBtn">Clear idempotency</button>
            </div>
            <textarea id="configJson" rows="9" style="margin-top:10px" placeholder="Exported / imported JSON appears here…"></textarea>
            <div class="hint" id="configPathHint"></div>
          </div>
        </div>

        <div class="card">
          <h3>Idempotency hashes <span class="badge" id="idemCount">0</span></h3>
          <p class="sub">Every approved state-changing action stores a SHA-256 hash of (action + params) for the window above — identical repeats are refused.</p>
          <div class="scroll" id="idemTable"></div>
        </div>

        <div class="card">
          <h3>Action audit log <span class="badge" id="logCount">0</span></h3>
          <div class="scroll" id="logTable"></div>
        </div>
      </section>
    </div>
  </main>
</div>

<!-- ======================= APPROVAL MODAL ======================= -->
<div class="modal hidden" id="approvalModal">
  <div class="box">
    <div class="row" style="justify-content:space-between">
      <h3 id="aprTitle">Approve action?</h3>
      <span class="badge warn" id="aprKind">approval</span>
    </div>
    <pre id="aprDetail"></pre>
    <div class="row" style="justify-content:space-between">
      <span class="hint" id="aprHint">The agent is paused until you decide.</span>
      <span class="badge" id="aprTimer">—</span>
    </div>
    <div class="acts">
      <button class="danger" id="aprReject">✕ Reject</button>
      <button class="primary" id="aprApprove">✓ Approve</button>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
/* ======================================================================= */
/*  Social Agent frontend — talks to Python via window.pywebview.api       */
/* ======================================================================= */
window.SA = (function () {
  const S = {
    cfg: null, meta: null, backends: [], logs: [], idem: [], lastSeq: 0,
    running: false, approval: null, provider: null, timer: null, unread: 0
  };
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

  function api() { return (window.pywebview && window.pywebview.api) ? window.pywebview.api : null; }
  async function call(fn) {
    const a = api();
    if (!a || typeof a[fn] !== "function") return { ok: false, error: "bridge not ready" };
    try { return await a[fn].apply(a, Array.prototype.slice.call(arguments, 1)); }
    catch (e) { return { ok: false, error: String(e) }; }
  }
  function toast(msg, ms) {
    const d = document.createElement("div");
    d.textContent = msg;
    $("toast").appendChild(d);
    setTimeout(() => d.remove(), ms || 3200);
  }
  function setStatus(text, cls) {
    $("statusText").textContent = text;
    $("statusPill").className = "pill " + (cls || "");
  }

  /* ------------------------- navigation ------------------------- */
  const TITLES = { studio: "Agent Studio", providers: "AI Providers & Endpoints",
                   tools: "Browser Tools & MCP Hub", logs: "Logs, Memory & Safety" };
  function showView(name) {
    document.querySelectorAll(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.view === name));
    document.querySelectorAll(".view").forEach(v => v.classList.toggle("active", v.id === "view-" + name));
    $("viewTitle").textContent = TITLES[name] || name;
  }
  document.querySelectorAll(".nav-item").forEach(b => b.addEventListener("click", () => showView(b.dataset.view)));

  /* ------------------------- timeline ------------------------- */
  function tlAdd(cls, head, body, extra) {
    const wrap = document.createElement("div");
    wrap.className = "ev " + (cls || "");
    let html = '<div class="hd">' + esc(head) + "</div>";
    if (body) html += '<div class="bd">' + esc(body) + "</div>";
    if (extra) html += extra;
    wrap.innerHTML = html;
    $("timeline").appendChild(wrap);
    $("timeline").scrollTop = $("timeline").scrollHeight;
    $("tlCount").textContent = ($("timeline").children.length) + " events";
    return wrap;
  }
  function showShot(dataUrl, caption) {
    if (!dataUrl) return;
    $("shotBox").innerHTML = '<img src="' + dataUrl + '" alt="screenshot">' +
      '<div class="hint" style="margin-top:6px">' + esc(caption || "") + "</div>";
  }

  /* ------------------------- event router ------------------------- */
  function onEvent(ev) {
    if (!ev || typeof ev.seq !== "number") return;
    if (ev.seq <= S.lastSeq) return;
    S.lastSeq = ev.seq;
    const p = ev.payload || {};
    switch (ev.kind) {
      case "ready":
        if (p.state) hydrate(p.state);
        break;
      case "status":
        if (p.state === "running") { setStatus("running", "run"); S.running = true; $("stopBtn").disabled = false; S.unread = 0; }
        if (p.state === "thinking") { setStatus("thinking · step " + p.step, "run"); }
        if (p.state === "idle" || p.state === "error") {
          setStatus(p.state === "error" ? "error" : "idle", p.state === "error" ? "err" : "ok");
          S.running = false; $("runBtn").disabled = false; $("stopBtn").disabled = true;
          if (p.summary) tlAdd("assistant", "final summary", p.summary);
          if (p.error) tlAdd("err", "error", p.error);
          $("tStatus").textContent = p.state;
        }
        if (p.max_steps) $("chipSteps").innerHTML = "step: <b>0/" + p.max_steps + "</b>";
        break;
      case "step":
        $("chipSteps").innerHTML = "step: <b>" + p.step + "/" + p.max_steps + "</b>";
        $("tSteps").textContent = p.step;
        break;
      case "message":
        if (!p.final) tlAdd("assistant", "assistant", p.text);
        break;
      case "reasoning":
        tlAdd("reason", "thinking", p.text);
        break;
      case "tool_call":
        tlAdd("tool", "→ " + p.name, JSON.stringify(p.args || {}));
        break;
      case "tool_result": {
        const extra = p.screenshot ? '<div class="shot"><img src="' + p.screenshot + '"></div>' : "";
        const body = (p.ok ? (p.text || "(ok)") : ("ERROR: " + (p.error || "failed") + (p.hint ? "\nHINT: " + p.hint : "")));
        tlAdd(p.ok ? "ok" : "err", (p.ok ? "✓ " : "✗ ") + p.name + " · " + p.backend + " · " + p.ms + "ms", body, extra);
        if (p.screenshot) showShot(p.screenshot, p.name + " · " + p.backend);
        break;
      }
      case "screenshot":
        showShot(p.data_url, p.caption);
        break;
      case "stats":
        $("tModel").textContent = p.provider + " / " + p.model;
        $("tProto").textContent = p.protocol;
        $("tLatency").textContent = p.latency_ms + " ms";
        $("chipProvider").innerHTML = "provider: <b>" + esc(p.provider) + "</b>";
        $("sideProvider").textContent = "provider: " + p.provider + " · " + p.model;
        if (p.usage && (p.usage.total_tokens || p.usage.input_tokens)) {
          const u = p.usage;
          $("tTokens").textContent = (u.total_tokens || ((u.input_tokens || 0) + (u.output_tokens || 0))) + " tok";
        }
        break;
      case "log":
        tlAdd(p.level === "error" ? "err" : "tool", "log · " + (p.level || "info"), p.text);
        break;
      case "rate":
        $("chipRate").innerHTML = "rate: <b>" + p.last_minute + "/m · " + p.last_hour + "/h</b>";
        $("rateBadge").textContent = p.last_minute + "/m · " + p.last_hour + "/h";
        break;
      case "idempotency":
        toast("Idempotency hash stored: " + String(p.hash).slice(0, 12) + "…");
        refreshLogs();
        break;
      case "approval_request":
        openApproval(p);
        break;
      case "approval_resolved":
        closeApproval(p.approved);
        break;
      case "config":
        if (p.config) hydrateConfig(p.config);
        break;
      case "backends":
        if (p.backends) { S.backends = p.backends; renderAdapters(); }
        break;
      case "backend_changed":
        $("sideBackend").textContent = "backend: " + p.backend;
        $("tBackend").textContent = p.backend;
        break;
      case "models":
        if (p.provider === S.provider) { fillModels(p.models || []); $("connBadge").textContent = p.ok ? (p.models.length + " models") : "fetch failed"; $("connDetail").textContent = p.detail || ""; }
        break;
      case "connection":
        if (p.provider === S.provider) {
          $("connBadge").textContent = p.ok ? "connected" : "failed";
          $("connBadge").className = "badge " + (p.ok ? "ok" : "bad");
          $("connDetail").textContent = (p.detail || "") + (p.latency_ms ? " · " + p.latency_ms + "ms" : "");
        }
        break;
    }
  }

  /* ------------------------- approval modal ------------------------- */
  function openApproval(p) {
    S.approval = p;
    $("aprTitle").textContent = p.title || "Approve action?";
    $("aprKind").textContent = (p.kind || "approval").replace("_", " ");
    $("aprDetail").textContent = p.detail || JSON.stringify(p.payload || {}, null, 2);
    $("aprHint").textContent = p.kind === "human_takeover"
      ? "Complete the CAPTCHA / 2FA in the browser window, then approve to continue."
      : "Nothing is sent until you approve.";
    $("approvalModal").classList.remove("hidden");
    let left = p.timeout_s || 300;
    $("aprTimer").textContent = left + "s";
    clearInterval(S.timer);
    S.timer = setInterval(() => {
      left -= 1; $("aprTimer").textContent = Math.max(left, 0) + "s";
      if (left <= 0) { clearInterval(S.timer); }
    }, 1000);
    tlAdd("tool", "⏸ waiting for approval", p.title + "\n" + (p.detail || ""));
  }
  function closeApproval(approved) {
    clearInterval(S.timer);
    $("approvalModal").classList.add("hidden");
    S.approval = null;
    tlAdd(approved ? "ok" : "err", approved ? "✓ approved by you" : "✕ rejected by you", "");
  }
  async function resolve(approved) {
    if (!S.approval) return;
    const id = S.approval.id;
    $("aprApprove").disabled = true; $("aprReject").disabled = true;
    await call("resolve_approval", id, !!approved);
    $("aprApprove").disabled = false; $("aprReject").disabled = false;
  }
  $("aprApprove").addEventListener("click", () => resolve(true));
  $("aprReject").addEventListener("click", () => resolve(false));

  /* ------------------------- hydrate ------------------------- */
  function hydrate(state) {
    if (!state) return;
    if (state.config) hydrateConfig(state.config);
    if (state.backends) { S.backends = state.backends; renderAdapters(); }
    if (state.logs) { S.logs = state.logs; renderLogs(); }
    if (state.idem) { S.idem = state.idem; renderIdem(); }
    if (state.rate) $("rateBadge").textContent = state.rate.last_minute + "/m · " + state.rate.last_hour + "/h";
    if (state.meta) { S.meta = state.meta; $("verLabel").textContent = "v" + state.meta.version; }
    $("active_backend") && ($("active_backend").textContent = state.active_backend);
  }
  function hydrateConfig(cfg) {
    S.cfg = cfg;
    const llm = cfg.llm || {}, b = cfg.browser || {}, s = cfg.safety || {};
    $("chipMode").innerHTML = "mode: <b>" + esc(llm.mode) + "</b>";
    $("chipProvider").innerHTML = "provider: <b>" + esc(llm.active_provider) + "</b>";
    $("sideBackend").textContent = "backend: " + (b.backend || "—");
    $("tBackend").textContent = b.backend || "—";
    $("tAllow").textContent = (b.domain_allowlist || []).length + " domains";
    $("tIdem").textContent = s.block_duplicate_actions ? "on (" + s.idempotency_window_hours + "h)" : "off";
    $("modeAuto").checked = (llm.mode !== "manual");
    $("modeLabel").textContent = (llm.mode === "manual") ? "Manual mode" : "Auto mode";
    renderProviderSelect();
    // browser fields
    $("bProfile").value = b.user_data_dir || "";
    $("bState").value = b.storage_state || "";
    $("bCdp").value = b.cdp_url || "";
    $("bAbSession").value = b.agent_browser_session || "";
    $("bGrid").value = (b.selenium || {}).grid_url || "";
    $("bHeadless").checked = !!b.headless;
    $("bVideo").checked = !!b.record_video;
    $("bTrace").checked = !!b.tracing;
    $("allowlist").value = (b.domain_allowlist || []).join("\n");
    $("bEnforce").checked = s.domain_allowlist_enforced !== false;
    renderMcp();
    // safety fields
    $("rlMin").value = (s.rate_limits || {}).per_minute || 6;
    $("rlHour").value = (s.rate_limits || {}).per_hour || 60;
    $("maxSteps").value = s.max_steps || 12;
    $("idemWin").value = s.idempotency_window_hours || 24;
    $("blockDup").checked = s.block_duplicate_actions !== false;
    $("wrapUntrusted").checked = s.wrap_untrusted_data !== false;
  }

  /* ------------------------- providers view ------------------------- */
  function renderProviderSelect() {
    const presets = (S.cfg || {}).presets || {};
    const sel = $("pSelect");
    const cur = S.provider || (S.cfg.llm || {}).active_provider || "deepseek";
    sel.innerHTML = Object.keys(presets).map(k =>
      '<option value="' + k + '"' + (k === cur ? " selected" : "") + ">" + esc(presets[k].label) + "</option>").join("");
    S.provider = cur;
    loadProvider(cur);
  }
  function loadProvider(name) {
    S.provider = name;
    const p = (((S.cfg || {}).llm || {}).providers || {})[name] || {};
    const preset = ((S.cfg || {}).presets || {})[name] || {};
    $("pProtocol").value = p.protocol || preset.protocol || "openai";
    $("pEnabled").checked = p.enabled !== false;
    $("pBase").value = p.base_url || preset.base_url || "";
    $("pAnthropicBase").value = p.anthropic_base_url || preset.anthropic_base_url || "";
    $("pEnv").value = p.api_key_env || preset.env || "";
    $("pKey").value = "";
    $("pKey").placeholder = p.api_key_set ? ("stored (" + (p.api_key_preview || "••••") + ") — type to replace") : "paste API key…";
    $("keyStatus").textContent = p.api_key_set ? ("key · " + (p.api_key_source || "set")) : "no key";
    $("keyStatus").className = "badge " + (p.api_key_set ? "ok" : "bad");
    $("keyHint").textContent = preset.key_optional ? "API key optional for this provider." : "";
    fillModels(p.models && p.models.length ? p.models : (preset.models || []), p.model || preset.default_model);
    $("pTemp").value = p.temperature != null ? p.temperature : 0.3;
    $("pMaxTok").value = p.max_tokens || 2048;
    $("pThinking").checked = !!p.thinking;
    $("pEffort").value = p.reasoning_effort || "";
    $("pNotes").textContent = preset.notes || "";
    $("connBadge").textContent = "not tested"; $("connBadge").className = "badge"; $("connDetail").textContent = "";
  }
  function fillModels(list, selected) {
    const sel = $("pModel");
    const cur = selected || sel.value || "";
    const uniq = Array.from(new Set(list || []));
    if (uniq.length === 0) uniq.push("");
    sel.innerHTML = uniq.map(m => '<option value="' + esc(m) + '"' + (m === cur ? " selected" : "") + ">" +
      (m ? esc(m) : "— pick / fetch a model —") + "</option>").join("");
    if (cur && uniq.indexOf(cur) === -1) {
      sel.insertAdjacentHTML("afterbegin", '<option value="' + esc(cur) + '" selected>' + esc(cur) + "</option>");
    }
  }
  $("pSelect").addEventListener("change", (e) => { S.provider = e.target.value; loadProvider(e.target.value); });
  $("modeAuto").addEventListener("change", async (e) => {
    const mode = e.target.checked ? "auto" : "manual";
    $("modeLabel").textContent = e.target.checked ? "Auto mode" : "Manual mode";
    const res = await call("save_config", { llm: { mode: mode, active_provider: S.provider } });
    if (res.ok) { hydrateConfig(res.config); toast("Routing mode: " + mode); }
  });
  $("saveKeyBtn").addEventListener("click", async () => {
    const key = $("pKey").value.trim();
    if (!key) return toast("Paste an API key first");
    const res = await call("set_api_key", S.provider, key);
    if (res.ok) { hydrateConfig(res.config); $("pKey").value = ""; toast("Key stored in " + res.stored_in); }
    else toast("Failed: " + res.error);
  });
  $("clearKeyBtn").addEventListener("click", async () => {
    const res = await call("set_api_key", S.provider, "");
    if (res.ok) { hydrateConfig(res.config); toast("Key cleared"); }
  });
  $("fetchModelsBtn").addEventListener("click", async () => {
    $("fetchModelsBtn").disabled = true; $("connBadge").textContent = "fetching…"; $("connBadge").className = "badge warn";
    const res = await call("fetch_models", S.provider, {
      protocol: $("pProtocol").value, base_url: $("pBase").value.trim(),
      api_key: $("pKey").value.trim() || undefined
    });
    $("fetchModelsBtn").disabled = false;
    if (res.models && res.models.length) fillModels(res.models, $("pModel").value);
    $("connBadge").textContent = res.ok ? (res.models.length + " models") : "fetch failed";
    $("connBadge").className = "badge " + (res.ok ? "ok" : "bad");
    $("connDetail").textContent = (res.detail || "") + (res.hint ? " — " + res.hint : "");
    if (res.ok) toast("Fetched " + res.models.length + " models");
  });
  $("testConnBtn").addEventListener("click", async () => {
    $("testConnBtn").disabled = true; $("connBadge").textContent = "testing…"; $("connBadge").className = "badge warn";
    const res = await call("test_connection", S.provider, {
      protocol: $("pProtocol").value, base_url: $("pBase").value.trim(),
      api_key: $("pKey").value.trim() || undefined
    });
    $("testConnBtn").disabled = false;
    $("connBadge").textContent = res.ok ? "connected" : "failed";
    $("connBadge").className = "badge " + (res.ok ? "ok" : "bad");
    $("connDetail").textContent = (res.detail || "") + (res.latency_ms ? " · " + res.latency_ms + "ms" : "");
  });
  $("discoverBtn").addEventListener("click", async () => {
    $("discoverBtn").disabled = true; $("discoverBadge").textContent = "probing…"; $("discoverBadge").className = "badge warn";
    const res = await call("discover_providers");
    $("discoverBtn").disabled = false;
    const rows = res.providers || [];
    $("discoverBadge").textContent = rows.filter(r => r.reachable).length + " reachable";
    $("discoverBadge").className = "badge " + (rows.some(r => r.reachable) ? "ok" : "warn");
    const t = $("discoverTable");
    t.style.display = "block";
    t.innerHTML = "<table><thead><tr><th>provider</th><th>key</th><th>reachable</th><th>models</th><th>detail</th></tr></thead><tbody>" +
      rows.map(r => "<tr><td>" + esc(r.label) + "</td><td>" + esc(r.key_source) + "</td><td>" +
        (r.reachable ? '<span class="badge ok">yes</span>' : '<span class="badge bad">no</span>') + "</td><td>" +
        esc(r.models) + "</td><td>" + esc(r.detail || "") + "</td></tr>").join("") + "</tbody></table>";
  });
  $("saveProviderBtn").addEventListener("click", async () => {
    const name = S.provider;
    const patch = { llm: { providers: {} } };
    patch.llm.providers[name] = {
      label: ((((S.cfg || {}).presets || {})[name] || {}).label) || name,
      enabled: $("pEnabled").checked,
      protocol: $("pProtocol").value,
      base_url: $("pBase").value.trim(),
      anthropic_base_url: $("pAnthropicBase").value.trim(),
      model: $("pModel").value,
      temperature: parseFloat($("pTemp").value || "0.3"),
      max_tokens: parseInt($("pMaxTok").value || "2048", 10),
      thinking: $("pThinking").checked,
      reasoning_effort: $("pEffort").value,
      api_key_env: $("pEnv").value.trim()
    };
    if ((S.cfg || {}).llm && S.cfg.llm.mode === "manual") patch.llm.active_provider = name;
    const res = await call("save_config", patch);
    if (res.ok) { hydrateConfig(res.config); $("saveProviderHint").textContent = "saved ✓"; toast("Provider saved"); }
    else { $("saveProviderHint").textContent = "failed"; toast("Save failed: " + res.error); }
  });

  /* ------------------------- tools view ------------------------- */
  function renderAdapters() {
    const grid = $("adapterGrid");
    if (!S.backends.length) { grid.innerHTML = '<div class="hint">No adapters reported.</div>'; return; }
    grid.innerHTML = S.backends.map(b => {
      const avail = b.available ? '<span class="badge ok">available</span>' : '<span class="badge bad">missing</span>';
      return '<div class="adapter' + (b.active ? " active" : "") + '" data-id="' + esc(b.id) + '">' +
        '<div style="flex:1;min-width:0">' +
        '<div class="row" style="justify-content:space-between"><h4>' + esc(b.label) + "</h4>" + avail + "</div>" +
        '<div class="role">' + esc(b.role) + "</div>" +
        '<div class="hint" style="margin-top:6px">' + esc(b.diag || "") + "</div>" +
        (b.available ? "" : '<code style="display:block;margin-top:6px">' + esc(b.install_hint || "") + "</code>") +
        '<div class="toolbadges" style="margin-top:8px">' + (b.actions || []).map(a => '<span class="tb">' + esc(a) + "</span>").join("") + "</div>" +
        "</div></div>";
    }).join("");
    grid.querySelectorAll(".adapter").forEach(el => el.addEventListener("click", async () => {
      const res = await call("save_config", { browser: { backend: el.dataset.id } });
      if (res.ok) { hydrateConfig(res.config); $("sideBackend").textContent = "backend: " + el.dataset.id; }
      S.backends.forEach(b => b.active = (b.id === el.dataset.id));
      renderAdapters();
      toast("Active backend: " + el.dataset.id);
    }));
    const act = S.backends.filter(b => b.active)[0];
    $("adapterBadge").textContent = act ? (act.id + (act.available ? " · ready" : " · missing")) : "—";
    $("adapterBadge").className = "badge " + (act && act.available ? "ok" : "warn");
    renderToolBadges();
  }
  function renderToolBadges() {
    const act = S.backends.filter(b => b.active)[0];
    const list = act ? (act.actions || []) : [];
    $("toolBadges").innerHTML = list.slice(0, 10).map(a => '<span class="tb on">' + esc(a) + "</span>").join("") ||
      '<span class="tb">no tools</span>';
  }
  $("refreshAdaptersBtn").addEventListener("click", async () => {
    const rows = await call("refresh_backends");
    if (Array.isArray(rows)) { S.backends = rows; renderAdapters(); toast("Adapters re-scanned"); }
  });
  $("startBrowserBtn").addEventListener("click", async () => {
    toast("Starting browser…");
    const res = await call("start_backend", "");
    toast(res.ok ? (res.text || "browser started") : ("Start failed: " + (res.error || "") + (res.hint ? " — " + res.hint : "")), 6000);
  });
  $("stopBrowserBtn").addEventListener("click", async () => { await call("stop_backends"); toast("Browser stopped"); });
  $("shotBtn").addEventListener("click", async () => {
    const res = await call("quick_screenshot");
    if (res.screenshot) showShot(res.screenshot, "quick screenshot");
    toast(res.ok ? "Screenshot captured" : ("Screenshot failed: " + (res.error || "") + (res.hint ? " — " + res.hint : "")), 6000);
  });
  $("saveBrowserBtn").addEventListener("click", async () => {
    const patch = { browser: {
      user_data_dir: $("bProfile").value.trim(), storage_state: $("bState").value.trim(),
      cdp_url: $("bCdp").value.trim(), agent_browser_session: $("bAbSession").value.trim(),
      headless: $("bHeadless").checked, record_video: $("bVideo").checked, tracing: $("bTrace").checked,
      selenium: { grid_url: $("bGrid").value.trim() }
    }};
    const res = await call("save_config", patch);
    if (res.ok) { hydrateConfig(res.config); toast("Browser settings saved"); }
  });
  $("saveAllowBtn").addEventListener("click", async () => {
    const list = $("allowlist").value.split("\n").map(s => s.trim()).filter(Boolean);
    const res = await call("save_config", { browser: { domain_allowlist: list },
                                            safety: { domain_allowlist_enforced: $("bEnforce").checked } });
    if (res.ok) { hydrateConfig(res.config); toast("Allowlist saved (" + list.length + " domains)"); }
  });
  function mcpRow(s, i) {
    return '<div class="card" style="padding:12px" data-i="' + i + '">' +
      '<div class="row"><label class="switch"><input type="checkbox" class="mcp-en" ' + (s.enabled ? "checked" : "") +
      '><span class="track"></span><span class="small">enabled</span></label>' +
      '<input type="text" class="mcp-name" placeholder="name" value="' + esc(s.name || "") + '" style="flex:1">' +
      '<select class="mcp-transport" style="width:110px"><option value="stdio"' + (s.transport !== "sse" ? " selected" : "") +
      '>stdio</option><option value="sse"' + (s.transport === "sse" ? " selected" : "") + '>sse</option></select>' +
      '<button class="sm danger mcp-del">✕</button></div>' +
      '<div class="grid2" style="margin-top:8px">' +
      '<label class="f">command<input type="text" class="mcp-cmd" value="' + esc(s.command || "") + '" placeholder="npx"></label>' +
      '<label class="f">args (space separated)<input type="text" class="mcp-args" value="' + esc((s.args || []).join(" ")) + '" placeholder="-y @playwright/mcp@latest"></label></div>' +
      '<label class="f" style="margin-top:8px">SSE url (transport=sse)<input type="text" class="mcp-url" value="' + esc(s.url || "") + '" placeholder="http://localhost:3001/sse"></label>' +
      "</div>";
  }
  function renderMcp() {
    const servers = (((S.cfg || {}).browser || {}).mcp || {}).servers || [];
    $("mcpList").innerHTML = servers.map(mcpRow).join("") || '<div class="hint">No MCP servers configured.</div>';
    $("mcpList").querySelectorAll(".mcp-del").forEach(btn => btn.addEventListener("click", () => {
      btn.closest(".card").remove();
    }));
  }
  $("addMcpBtn").addEventListener("click", () => {
    const i = $("mcpList").querySelectorAll(".card").length;
    $("mcpList").insertAdjacentHTML("beforeend", mcpRow({ name: "server" + i, enabled: true, transport: "stdio", command: "npx", args: [], url: "" }, i));
    $("mcpList").querySelectorAll(".mcp-del").forEach(btn => btn.addEventListener("click", () => btn.closest(".card").remove()));
  });
  $("saveMcpBtn").addEventListener("click", async () => {
    const servers = Array.from($("mcpList").querySelectorAll(".card")).map(c => ({
      name: c.querySelector(".mcp-name").value.trim() || "server",
      enabled: c.querySelector(".mcp-en").checked,
      transport: c.querySelector(".mcp-transport").value,
      command: c.querySelector(".mcp-cmd").value.trim(),
      args: c.querySelector(".mcp-args").value.trim().split(/\s+/).filter(Boolean),
      url: c.querySelector(".mcp-url").value.trim()
    }));
    const res = await call("save_config", { browser: { mcp: { servers: servers } } });
    if (res.ok) { hydrateConfig(res.config); const rows = await call("refresh_backends"); if (Array.isArray(rows)) { S.backends = rows; renderAdapters(); } toast("MCP config saved"); }
  });

  /* ------------------------- logs & safety view ------------------------- */
  function renderLogs() {
    const t = $("logTable");
    const rows = (S.logs || []).slice().reverse();
    $("logCount").textContent = rows.length;
    t.innerHTML = "<table><thead><tr><th>time</th><th>kind</th><th>message</th></tr></thead><tbody>" +
      rows.map(l => "<tr><td>" + esc((l.ts || "").replace("T", " ").replace("+00:00", "")) + "</td><td>" + esc(l.kind || "") +
        "</td><td>" + esc(l.message || "") + "</td></tr>").join("") + "</tbody></table>";
  }
  function renderIdem() {
    const t = $("idemTable");
    const rows = S.idem || [];
    $("idemCount").textContent = rows.length;
    t.innerHTML = "<table><thead><tr><th>hash</th><th>action</th><th>when</th><th>params</th></tr></thead><tbody>" +
      rows.map(r => "<tr><td>" + esc(String(r.hash || "").slice(0, 16)) + "…</td><td>" + esc(r.action || "") + "</td><td>" +
        esc((r.iso || "").replace("T", " ").replace("+00:00", "")) + "</td><td>" + esc(r.params || "") + "</td></tr>").join("") +
      "</tbody></table>";
  }
  async function refreshLogs() {
    const [logs, idem] = await Promise.all([call("get_logs", 300), call("get_idempotency")]);
    if (Array.isArray(logs)) { S.logs = logs; renderLogs(); }
    if (Array.isArray(idem)) { S.idem = idem; renderIdem(); }
  }
  $("saveSafetyBtn").addEventListener("click", async () => {
    const patch = { safety: {
      rate_limits: { per_minute: parseInt($("rlMin").value || "6", 10), per_hour: parseInt($("rlHour").value || "60", 10) },
      max_steps: parseInt($("maxSteps").value || "12", 10),
      idempotency_window_hours: parseFloat($("idemWin").value || "24"),
      block_duplicate_actions: $("blockDup").checked,
      wrap_untrusted_data: $("wrapUntrusted").checked,
      domain_allowlist_enforced: $("bEnforce").checked
    }};
    const res = await call("save_config", patch);
    if (res.ok) { hydrateConfig(res.config); toast("Safety settings saved"); }
  });
  $("resetRateBtn").addEventListener("click", async () => { const r = await call("reset_rate_limits"); if (r.ok) $("rateBadge").textContent = "0/m · 0/h"; toast("Rate limiter reset"); });
  $("resetIdemBtn").addEventListener("click", async () => { const r = await call("reset_idempotency"); if (r.ok) { S.idem = r.idempotency || []; renderIdem(); toast("Idempotency cleared"); } });
  $("exportBtn").addEventListener("click", async () => {
    const r = await call("export_config");
    if (r.ok) { $("configJson").value = r.json; $("configPathHint").textContent = "saved to " + r.path; toast("Config exported (no secrets)"); }
    else toast("Export failed: " + r.error);
  });
  $("importBtn").addEventListener("click", async () => {
    const txt = $("configJson").value.trim();
    if (!txt) return toast("Paste a config JSON first");
    const r = await call("import_config", txt);
    if (r.ok) { hydrateConfig(r.config); toast("Config imported"); } else toast("Import failed: " + r.error, 5000);
  });
  $("openFolderBtn").addEventListener("click", async () => { const r = await call("open_config_folder"); toast("Config folder: " + (r.path || r.error)); });

  /* ------------------------- studio controls ------------------------- */
  $("runBtn").addEventListener("click", async () => {
    const task = $("taskInput").value.trim();
    if (!task) return toast("Type a task prompt first");
    $("runBtn").disabled = true;
    tlAdd("user", "you", task);
    const res = await call("run_task", task);
    if (!res.ok) { $("runBtn").disabled = false; toast("Cannot start: " + res.error, 5000); }
  });
  $("stopBtn").addEventListener("click", async () => { await call("stop_task"); toast("Stopping…"); });
  $("clearBtn").addEventListener("click", () => { $("timeline").innerHTML = ""; $("tlCount").textContent = "0 events"; });
  $("taskInput").addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") $("runBtn").click();
  });

  /* ------------------------- polling fallback ------------------------- */
  async function requestPoll() {
    const a = api();
    if (!a || typeof a.poll_events !== "function") return;
    try {
      const evs = await a.poll_events(S.lastSeq);
      (evs || []).forEach(onEvent);
    } catch (e) { /* ignore */ }
  }

  /* ------------------------- boot ------------------------- */
  async function boot() {
    showView("studio");
    const st = await call("get_state");
    if (st && st.config) hydrate(st);
    await call("window_ready");
    setInterval(requestPoll, 500);
    setStatus("idle", "");
  }
  window.addEventListener("pywebviewready", boot);
  document.addEventListener("DOMContentLoaded", () => { if (api()) boot(); });
  return { onEvent: onEvent, requestPoll: requestPoll, toast: toast, state: S };
})();
</script>
</body>
</html>
"""
