# -*- coding: utf-8 -*-
"""
Live Investigation Board — local, dependency-free, long-term usable.

A stdlib HTTP server (no FastAPI/uvicorn/CDN) serving one embedded page that
polls /api/state every 2s. You watch, in real time:

  - hypothesis confidence trajectories (inline SVG sparklines)
  - evidence flowing in and verification labels flipping colors
  - the director's action feed and the challenge round
  - budget burn and run status

Also works AFTER a run: `python board.py` browses every historical run in
the SQLite ledger. Read-only by design, with ONE optional write path: the
steering box (config.STEERING_ENABLED) queues human messages that the
director reads at the start of its next turn.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import config
from agent.store import Store

_PAGE = """<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>Gleanix — Investigation Board</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: ui-sans-serif, system-ui, "Segoe UI", "Microsoft YaHei", sans-serif;
         background:#f5f6f8; color:#1a1d23; }
  header { background:#101828; color:#fff; padding:14px 22px; display:flex; gap:16px; align-items:baseline; flex-wrap:wrap; }
  header h1 { font-size:16px; margin:0; letter-spacing:.5px; }
  header .obj { font-size:13px; color:#cdd5e0; max-width:900px; }
  .status-chip { font-size:12px; padding:2px 10px; border-radius:10px; background:#2b3a55; }
  .status-done { background:#1f7a3d; } .status-failed { background:#a03030; } .status-directing { background:#8a6d1a; }
  .status-interrupted { background:#b45309; }
  main { padding:18px 22px; display:grid; grid-template-columns: 1.2fr 1fr; gap:16px; }
  @media (max-width: 1100px) { main { grid-template-columns: 1fr; } }
  section { background:#fff; border:1px solid #e3e6ea; border-radius:10px; padding:14px 16px; }
  section h2 { margin:0 0 10px; font-size:13px; text-transform:uppercase; letter-spacing:1px; color:#5c6470; }
  .budget-wrap { grid-column: 1 / -1; }
  .bar { height:10px; background:#e8eaee; border-radius:5px; overflow:hidden; }
  .bar > div { height:100%; background:linear-gradient(90deg,#3b82f6,#8b5cf6); transition:width .6s; }
  .hyp { border-top:1px solid #eef0f3; padding:9px 0; display:flex; gap:12px; align-items:center; }
  .hyp:first-of-type { border-top:none; }
  .hyp .txt { flex:1; font-size:13px; }
  .hyp .meta { font-size:11px; color:#8a93a0; }
  .conf { font-variant-numeric: tabular-nums; font-weight:600; width:44px; text-align:right; }
  svg.spark { flex:0 0 110px; }
  .tag { font-size:10px; padding:1px 7px; border-radius:8px; color:#fff; }
  .tag.quant{background:#2563eb}.tag.human{background:#d97706}.tag.structural{background:#6b7280}
  .tag.observed{background:#0f766e}.tag.inferred{background:#7c3aed}
  .st-open{color:#2563eb}.st-supported{color:#15803d}.st-refuted{color:#b91c1c}.st-blank{color:#7c3aed}
  .ev { font-size:12.5px; border-top:1px solid #eef0f3; padding:7px 0; }
  .ev a { color:#4b5563; text-decoration:none; font-size:11px; }
  .badge { display:inline-block; font-size:10px; padding:1px 7px; border-radius:8px; color:#fff; margin-right:6px; }
  .b-supported{background:#15803d}.b-unverified{background:#9ca3af}.b-not_found{background:#d97706}
  .b-contradicted{background:#b91c1c}.b-unreachable{background:#6b7280}.b-time_sensitive{background:#0891b2}
  .northstar { grid-column:1 / -1; border-left:4px solid #8a6d1a; }
  .northstar .ans { font-size:14px; font-weight:600; color:#1a1d23; }
  .northstar .gaps { font-size:12px; color:#8a6d1a; margin-top:4px; }
  .steer { grid-column:1 / -1; border-left:4px solid #7c3aed; }
  .steer .row { display:flex; gap:8px; }
  .steer input { flex:1; padding:7px 10px; border:1px solid #cbd2da; border-radius:6px; font-size:13px; }
  .steer button { padding:7px 16px; border:none; border-radius:6px; background:#7c3aed; color:#fff;
                  font-size:13px; cursor:pointer; }
  .steer button:hover { background:#6d28d9; }
  .steer .ack { font-size:12px; color:#7c3aed; margin-top:6px; min-height:16px; }
  .feed { font-family: ui-monospace, Consolas, monospace; font-size:11.5px; max-height:340px; overflow-y:auto; }
  .feed div { padding:2px 0; border-top:1px dashed #eef0f3; white-space:pre-wrap; word-break:break-all; }
  .k { color:#7c3aed; font-weight:600; }
  .task { font-size:12.5px; border-top:1px solid #eef0f3; padding:6px 0; }
  .counts { display:flex; gap:14px; font-size:12px; color:#5c6470; margin-bottom:8px; flex-wrap:wrap; }
  select { font-size:13px; padding:3px 6px; border-radius:6px; border:1px solid #cbd2da; }
  .empty { color:#9aa2ad; font-size:12.5px; padding:8px 0; }
</style>
</head>
<body>
<header>
  <h1>GLEANIX · 调查直播板</h1>
  <select id="runSel" onchange="switchRun()"></select>
  <span class="status-chip" id="status">…</span>
  <span class="obj" id="objective"></span>
</header>
<main>
  <section class="northstar" id="northStarSec" style="display:none">
    <h2><span id="nsHeadTxt">★ 北极星</span> <span id="nsConf" style="text-transform:none;letter-spacing:0;color:#8a6d1a"></span></h2>
    <div class="ans" id="nsAnswer"></div>
    <div class="gaps" id="nsGaps"></div>
  </section>
  <section class="steer" id="steerSec" style="display:none">
    <h2>运行中干预（可选 · 写给 Director,下一轮生效）</h2>
    <div class="row">
      <input id="steerMsg" type="text" maxlength="4000"
             placeholder="纠偏 / 追加线索 / 新约束 / 例如:'重点查资产负债表' 或 '够了,尽快交付'"
             onkeydown="if(event.key==='Enter')sendSteer()">
      <button onclick="sendSteer()">发送</button>
    </div>
    <div class="ack" id="steerAck"></div>
  </section>
  <section class="budget-wrap">
    <h2>预算燃烧 <span id="budgetTxt" style="text-transform:none;letter-spacing:0"></span></h2>
    <div class="bar"><div id="budgetBar" style="width:0%"></div></div>
  </section>
  <section>
    <h2>假设账本 — 置信度轨迹</h2>
    <div id="hyps"><div class="empty">等待 Director 记录第一个假设…</div></div>
  </section>
  <section>
    <h2>证据账本</h2>
    <div class="counts" id="evCounts"></div>
    <div id="evidence" style="max-height:420px;overflow-y:auto"><div class="empty">尚无证据</div></div>
  </section>
  <section>
    <h2>调查任务</h2>
    <div id="tasks"><div class="empty">尚无任务</div></div>
  </section>
  <section>
    <h2>Director 行动流</h2>
    <div class="feed" id="feed"></div>
  </section>
</main>
<script>
let RUN = new URLSearchParams(location.search).get('run') || '';
function esc(s){const d=document.createElement('div');d.textContent=s==null?'':String(s);return d.innerHTML;}
function spark(points){
  if(!points.length) return '';
  const w=110,h=26,n=points.length;
  const xs=i=> n<2 ? w/2 : 4+(w-8)*i/(n-1);
  const ys=c=> c==null ? h-3 : h-3-(h-6)*Math.max(0,Math.min(1,c));
  let d='M'+xs(0)+','+ys(points[0]);
  for(let i=1;i<n;i++) d+=' L'+xs(i)+','+ys(points[i]);
  const last=points[n-1];
  return `<svg class="spark" width="${w}" height="${h}"><path d="${d}" fill="none" stroke="#3b82f6" stroke-width="1.6"/><circle cx="${xs(n-1)}" cy="${ys(last)}" r="2.5" fill="#3b82f6"/></svg>`;
}
async function loadRuns(){
  const rs = await (await fetch('/api/runs')).json();
  const sel=document.getElementById('runSel');
  sel.innerHTML = rs.map(r=>`<option value="${esc(r.id)}" ${r.id===RUN?'selected':''}>${esc(r.id)} · ${esc(r.status)}</option>`).join('');
  if(!RUN && rs.length){ RUN = rs[0].id; }
}
function switchRun(){ RUN=document.getElementById('runSel').value; history.replaceState(null,'','?run='+RUN); refresh(); }
async function refresh(){
  if(!RUN) return;
  let s;
  try{ s = await (await fetch('/api/state?run='+encodeURIComponent(RUN))).json(); }catch(e){ return; }
  if(s.error) return;
  document.getElementById('objective').textContent = s.run.objective;
  const st=document.getElementById('status');
  st.textContent = s.run.status;
  st.className = 'status-chip status-'+s.run.status;
  const used=s.run.tokens_used||0, lim=s.budget_limit||0;
  if(lim>0){
    document.getElementById('budgetBar').style.width = Math.min(100, 100*used/lim)+'%';
    document.getElementById('budgetTxt').textContent = ` — ${used.toLocaleString()} / ${lim.toLocaleString()} tokens`;
  } else {
    document.getElementById('budgetBar').style.width = '0%';
    document.getElementById('budgetTxt').textContent = ` — ${used.toLocaleString()} tokens (无上限)`;
  }
  // north star — current best answer to the central question
  const ns=document.getElementById('northStarSec');
  const nsMode=(s.run.mode||'targeted');
  const nsAns=(s.run.current_answer||'').trim();
  if(nsAns){ ns.style.display='';
    document.getElementById('nsHeadTxt').textContent = (nsMode==='exploratory')
      ? '★ 北极星 — 探索工作地图' : '★ 北极星 — 中心问题的当前最佳答案';
    document.getElementById('nsAnswer').textContent = nsAns;
    const c=s.run.answer_confidence;
    document.getElementById('nsConf').textContent = (c==null?'':' · 置信度 '+Number(c).toFixed(2));
    const g=(s.run.answer_gaps||'').trim();
    document.getElementById('nsGaps').textContent = g
      ? ((nsMode==='exploratory'?'有前景/未探索线索: ':'仍待解决: ')+g) : '';
  } else { ns.style.display='none'; }
  // steering box: only for runs still in flight, and only when enabled
  const steer=document.getElementById('steerSec');
  steer.style.display = (s.steering_enabled && s.run.status==='directing') ? '' : 'none';
  // hypotheses
  const traj={};
  for(const e of s.events){ (traj[e.hypothesis_id] ||= []).push(e.confidence); }
  const hy=document.getElementById('hyps');
  hy.innerHTML = s.hypotheses.length ? s.hypotheses.map(h=>{
    const conf = h.confidence==null?'—':Number(h.confidence).toFixed(2);
    const kind = h.kind==='observed'?'observed':'inferred';
    const kindLabel = kind==='observed'?'观察':'推理';
    const prem = (kind==='inferred' && h.premises && String(h.premises).trim())
      ? `<div class="meta" style="color:#7c6aa8">↳依据: ${esc(h.premises)}</div>` : '';
    return `<div class="hyp">${spark(traj[h.id]||[])}
      <div class="txt">${esc(h.statement)}
        <div class="meta"><span class="tag ${esc(h.axis)}">${esc(h.axis)}</span>
        <span class="tag ${kind}">${kindLabel}</span>
        <span class="st-${esc(h.status)}">● ${esc(h.status)}</span> #${h.id}</div>${prem}</div>
      <div class="conf">${conf}</div></div>`;
  }).join('') : '<div class="empty">等待 Director 记录第一个假设…</div>';
  // evidence
  const counts={};
  for(const e of s.evidence){ counts[e.verification]=(counts[e.verification]||0)+1; }
  document.getElementById('evCounts').innerHTML =
    Object.entries(counts).map(([k,v])=>`<span><span class="badge b-${esc(k)}">${esc(k)}</span>${v}</span>`).join('') || '';
  document.getElementById('evidence').innerHTML = s.evidence.length ? s.evidence.slice().reverse().map(e=>
    `<div class="ev"><span class="badge b-${esc(e.verification)}">${esc(e.verification)}</span>${esc(e.claim)}
     <br><a href="${esc(e.source_url)}" target="_blank">${esc(e.source_url)}</a></div>`).join('')
    : '<div class="empty">尚无证据</div>';
  // tasks
  document.getElementById('tasks').innerHTML = s.tasks.length ? s.tasks.map(t=>
    `<div class="task">[#${t.id}·${esc(t.status)}] ${esc(t.question)}</div>`).join('') : '<div class="empty">尚无任务</div>';
  // feed
  const feed=document.getElementById('feed');
  const atBottom = feed.scrollTop+feed.clientHeight >= feed.scrollHeight-30;
  feed.innerHTML = s.audit.map(a=>
    `<div>[${esc(a.ts)}] <span class="k">${esc(a.kind)}</span> ${esc(a.detail)}</div>`).join('');
  if(atBottom) feed.scrollTop = feed.scrollHeight;
}
async function sendSteer(){
  const inp=document.getElementById('steerMsg'), ack=document.getElementById('steerAck');
  const m=inp.value.trim(); if(!m||!RUN) return;
  try{
    const r=await fetch('/api/steer',{method:'POST',headers:{'Content-Type':'application/json'},
                                      body:JSON.stringify({run:RUN,message:m})});
    const j=await r.json();
    if(j.ok){ ack.textContent='✓ 已提交 — Director 将在下一轮读取并整合。'; inp.value=''; }
    else{ ack.textContent='提交失败: '+(j.error||r.status); }
  }catch(e){ ack.textContent='提交失败: '+e; }
  setTimeout(()=>{ack.textContent='';}, 6000);
}
loadRuns().then(refresh);
setInterval(refresh, 2000);
setInterval(loadRuns, 10000);
</script>
</body>
</html>"""


def _snapshot(store: Store, run_id: str) -> dict:
    run = store.get_run(run_id)
    if not run:
        return {"error": f"no such run: {run_id}"}
    return {
        "run": run,
        "budget_limit": config.TOKEN_BUDGET,
        "steering_enabled": bool(config.STEERING_ENABLED),
        "hypotheses": store.list_hypotheses(run_id),
        "events": store.list_hypothesis_events(run_id),
        "evidence": store.list_evidence(run_id),
        "tasks": store.list_tasks(run_id),
        "audit": store.list_audit(run_id, limit=120),
    }


class _Handler(BaseHTTPRequestHandler):
    store: Store = None  # set by start_board

    def log_message(self, *args):  # silence request logging
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            parsed = urlparse(self.path)
            if parsed.path == "/":
                self._send(200, _PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif parsed.path == "/api/runs":
                body = json.dumps(self.store.list_runs(), ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            elif parsed.path == "/api/state":
                run_id = (parse_qs(parsed.query).get("run") or [""])[0]
                body = json.dumps(_snapshot(self.store, run_id),
                                  ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            else:
                self._send(404, b"not found", "text/plain")
        except Exception as e:  # never let the board kill anything
            try:
                self._send(500, str(e).encode("utf-8"), "text/plain")
            except Exception:
                pass

    def do_POST(self):
        def jsend(code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")
        try:
            parsed = urlparse(self.path)
            if parsed.path != "/api/steer":
                jsend(404, {"ok": False, "error": "not found"})
                return
            if not config.STEERING_ENABLED:
                jsend(403, {"ok": False, "error": "steering disabled (config.STEERING_ENABLED)"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 100_000:
                jsend(413, {"ok": False, "error": "bad payload size"})
                return
            data = json.loads(self.rfile.read(length) or b"{}")
            run_id = str(data.get("run") or "").strip()
            message = str(data.get("message") or "").strip()
            if not run_id or not message:
                jsend(400, {"ok": False, "error": "run and message required"})
                return
            if not self.store.get_run(run_id):
                jsend(404, {"ok": False, "error": f"no such run: {run_id}"})
                return
            sid = self.store.add_steering(run_id, message[:4000])
            self.store.audit(run_id, "STEERING_QUEUED", message[:500])
            jsend(200, {"ok": True, "id": sid})
        except Exception as e:  # never let the board kill anything
            try:
                jsend(500, {"ok": False, "error": str(e)})
            except Exception:
                pass


def start_board(db_path=None, port: int = None, daemon: bool = True) -> str:
    """Start the board server; returns its URL. Tries ports upward on conflict."""
    handler = type("BoundHandler", (_Handler,), {"store": Store(db_path or config.DB_PATH)})
    base_port = port or config.BOARD_PORT
    last_err = None
    for p in range(base_port, base_port + 10):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", p), handler)
        except OSError as e:
            last_err = e
            continue
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        url = f"http://127.0.0.1:{p}"
        if not daemon:
            print(f"Gleanix board: {url}  (Ctrl+C to stop)")
            try:
                t.join()
            except KeyboardInterrupt:
                server.shutdown()
        return url
    raise OSError(f"No free port in {base_port}..{base_port + 9}: {last_err}")
