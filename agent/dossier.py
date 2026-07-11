# -*- coding: utf-8 -*-
"""
Audit Dossier — "不要信我们,来查账。"

Generates ONE self-contained HTML file per investigation containing
everything needed to independently audit the conclusions:

  - the deliverable itself
  - the full evidence ledger: claim → verbatim quote → verification verdict → source link
  - the hypothesis ledger with final confidences
  - every calculation that was actually executed (real code, expandable)
  - blanks handed to humans, and the budget/time footprint

No CDN, no external assets — the file works offline forever and can be
mailed to anyone. Auto-generated at the end of every run.
"""
import html
from datetime import datetime
from pathlib import Path

from agent.store import Store
from agent.verifier import stats_summary_zh

_BADGE_COLORS = {
    "supported": "#15803d", "unverified": "#9ca3af", "not_found": "#d97706",
    "contradicted": "#b91c1c", "unreachable": "#6b7280", "time_sensitive": "#0891b2",
}
_KIND_COLORS = {"observed": "#0f766e", "inferred": "#7c3aed"}
_STATUS_COLORS = {"open": "#2563eb", "supported": "#15803d",
                  "refuted": "#b91c1c", "blank": "#7c3aed"}

_CSS = """
:root { color-scheme: light; }
body { margin:0 auto; max-width:960px; padding:32px 24px 80px;
  font-family: ui-sans-serif, system-ui, "Segoe UI", "Microsoft YaHei", sans-serif;
  color:#1a1d23; background:#fbfbfc; line-height:1.65; }
h1,h2,h3 { line-height:1.3; } h1{font-size:26px}
.meta { color:#6b7280; font-size:13px; margin-bottom:24px; }
.kernel { border:2px solid #101828; border-radius:12px; padding:4px 20px 16px; margin:36px 0;
  background:#fff; }
.kernel > h2 { letter-spacing:1px; }
.kernel-note { font-size:12.5px; color:#6b7280; }
.badge { display:inline-block; font-size:11px; padding:1px 8px; border-radius:9px;
  color:#fff; margin-right:8px; vertical-align:middle; }
table { border-collapse:collapse; width:100%; font-size:13.5px; }
td,th { border-bottom:1px solid #e7e9ec; padding:7px 8px; text-align:left; vertical-align:top; }
th { color:#5c6470; font-size:12px; text-transform:uppercase; letter-spacing:.5px; }
a { color:#2563eb; }
details { margin:8px 0; }
summary { cursor:pointer; font-weight:600; font-size:13.5px; }
pre { background:#0f172a; color:#e2e8f0; padding:14px; border-radius:8px;
  overflow-x:auto; font-size:12.5px; }
.deliverable { background:#fff; border:1px solid #e7e9ec; border-radius:12px; padding:8px 28px 20px; }
.deliverable pre { background:#f1f5f9; color:#1a1d23; }
.quote { color:#6b7280; font-size:12.5px; font-style:italic; }
.counts span { margin-right:14px; }
footer { margin-top:48px; color:#9aa2ad; font-size:12px; border-top:1px solid #e7e9ec; padding-top:14px; }
"""


def _esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def _render_markdown(md: str) -> str:
    try:
        import markdown as mdlib
        return mdlib.markdown(md, extensions=["tables", "fenced_code"])
    except ImportError:
        return f"<pre style='white-space:pre-wrap;background:#fff;color:#1a1d23'>{_esc(md)}</pre>"


def _badge(label: str, color: str) -> str:
    return f'<span class="badge" style="background:{color}">{_esc(label)}</span>'


def generate_dossier(store: Store, run_id: str, deliverable_md: str, workspace: Path) -> Path:
    run = store.get_run(run_id) or {}
    evidence = store.list_evidence(run_id)
    hyps = store.list_hypotheses(run_id)
    tasks = store.list_tasks(run_id)
    stats = store.verification_stats(run_id)

    # --- evidence ledger rows ---
    ev_rows = []
    for r in evidence:
        quote = f'<div class="quote">“{_esc(r["quote"])}”</div>' if r.get("quote") else ""
        note = f'<div class="quote">审计注: {_esc(r["note"])}</div>' if r.get("note") else ""
        ev_rows.append(
            f"<tr><td>{_badge(r['verification'], _BADGE_COLORS.get(r['verification'], '#6b7280'))}</td>"
            f"<td>{_esc(r['claim'])}{quote}{note}</td>"
            f"<td><a href='{_esc(r['source_url'])}' target='_blank' rel='noopener'>来源↗</a></td></tr>")

    # --- hypothesis / reasoning ledger rows ---
    hyp_rows = []
    for h in hyps:
        if h["status"] == "blank":
            continue
        conf = f"{h['confidence']:.2f}" if h["confidence"] is not None else "—"
        kind = "observed" if h.get("kind") == "observed" else "inferred"
        kind_badge = _badge("观察" if kind == "observed" else "推理", _KIND_COLORS[kind])
        premises = (f'<div class="quote">推理依据: {_esc(h["premises"])}</div>'
                    if kind == "inferred" and (h.get("premises") or "").strip() else "")
        hyp_rows.append(
            f"<tr><td>#{h['id']}</td>"
            f"<td>{_badge(h['status'], _STATUS_COLORS.get(h['status'], '#6b7280'))}"
            f"{_badge(h['axis'], '#374151')}{kind_badge}</td>"
            f"<td>{_esc(h['statement'])}"
            f"<div class='quote'>{_esc(h['rationale'] or '')}</div>{premises}</td>"
            f"<td style='font-variant-numeric:tabular-nums'>{conf}</td></tr>")

    blanks = [h for h in hyps if h["status"] == "blank"]
    blank_html = "".join(
        f"<li>{_esc(b['statement'])}<div class='quote'>{_esc(b['rationale'] or '')}</div></li>"
        for b in blanks) or "<li>无。所有关键问题均已在预算内解决或在正文中标注。</li>"

    # --- executed calculations (real code from the audit trail) ---
    calc_html = ""
    calc_dir = workspace / "calculations"
    if calc_dir.exists():
        for f in sorted(calc_dir.glob("*.py")):
            try:
                code = f.read_text(encoding="utf-8")
            except Exception:
                continue
            first = code.splitlines()[0] if code else ""
            purpose = first.replace("# purpose:", "").strip() or f.name
            calc_html += (f"<details><summary>{_esc(purpose)} <span class='quote'>({f.name})</span>"
                          f"</summary><pre>{_esc(code)}</pre></details>")
    if not calc_html:
        calc_html = "<p class='quote'>本次调查未执行任何 Python 计算。若正文含承重数字,应视为可疑。</p>"

    task_rows = "".join(
        f"<tr><td>#{t['id']}</td><td>{_esc(t['status'])}</td><td>{_esc(t['question'])}</td></tr>"
        for t in tasks)

    # --- mid-run human steering (transparency: a steered run must say so) ---
    try:
        steering = store.list_steering(run_id)
    except Exception:
        steering = []
    steering_html = ""
    if steering:
        items = "".join(
            f"<li>[{_esc(s['created_at'])}] {_esc(s['message'])}"
            + ("" if s.get("consumed_at") else " <span class='quote'>(未被读取)</span>")
            + "</li>"
            for s in steering)
        steering_html = (f"<h3>运行中人工干预({len(steering)} 条)</h3>"
                         f"<p class='kernel-note'>调查主人在运行途中注入的指示,Director 在其后续"
                         f"回合中读取并整合。此记录不可省略:被引导过的调查必须留痕。</p><ul>{items}</ul>")

    counts_html = "".join(
        f"<span>{_badge(k, _BADGE_COLORS.get(k, '#6b7280'))}{v}</span>"
        for k, v in stats.items() if k != "total")

    # --- north star: final best answer (targeted) or working map (exploratory) ---
    ns_ans = (run.get("current_answer") or "").strip()
    if ns_ans:
        ns_mode = (run.get("mode") or "targeted").lower()
        ns_conf = run.get("answer_confidence")
        ns_conf_s = f"{ns_conf:.2f}" if isinstance(ns_conf, (int, float)) else "—"
        ns_gaps = (run.get("answer_gaps") or "").strip()
        if ns_mode == "exploratory":
            ns_title = f"探索工作地图 · 最终收敛(引擎自评置信度 {ns_conf_s})"
            ns_gaps_label = "有前景/未探索线索"
        else:
            ns_title = f"中心问题 · 最终最佳答案(引擎自评置信度 {ns_conf_s})"
            ns_gaps_label = "仍待解决"
        north_star_html = (
            f"<h3>{ns_title}</h3><p>{_esc(ns_ans)}</p>"
            + (f"<p class='quote'>{ns_gaps_label}: {_esc(ns_gaps)}</p>" if ns_gaps else ""))
    else:
        north_star_html = ""

    doc = f"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8">
<title>Gleanix 查账档案 — {_esc(run_id)}</title>
<style>{_CSS}</style></head><body>
<h1>查账档案 <span style="font-weight:400;color:#6b7280">Audit Dossier</span></h1>
<div class="meta">
  run: <b>{_esc(run_id)}</b> · 状态: {_esc(run.get('status'))} ·
  tokens: {run.get('tokens_used') or 0:,} · 生成于 {datetime.now().strftime('%Y-%m-%d %H:%M')}<br>
  调查目标: {_esc(run.get('objective'))}
</div>

<div class="deliverable">
<h2>交付物</h2>
{_render_markdown(deliverable_md)}
</div>

<div class="kernel">
<h2>审计区 — 不要信我们,来查账</h2>
<p class="kernel-note">以下全部由引擎从 SQLite 账本自动生成,模型无法篡改。每条断言可循原文引言与来源链接独立复核;每个承重数字应有对应的已执行计算。</p>

{north_star_html}

<h3>证据核验总览</h3>
<p>{_esc(stats_summary_zh(stats))}</p>
<p class="counts">{counts_html}</p>

<h3>证据账本({len(evidence)} 条)</h3>
<table><tr><th>判定</th><th>断言与原文引言</th><th>来源</th></tr>{''.join(ev_rows)}</table>

<h3>假设与推理账本(终态 · 观察=来源直述, 推理=引擎推断,附推理依据)</h3>
<table><tr><th>#</th><th>状态/轴/类型</th><th>假设 · 理由 · 推理依据</th><th>置信度</th></tr>{''.join(hyp_rows)}</table>

<h3>实际执行的计算({'有' if calc_dir.exists() and any(calc_dir.glob('*.py')) else '无'})</h3>
{calc_html}

<h3>留白待人工</h3>
<ul>{blank_html}</ul>

{steering_html}

<h3>调查任务({len(tasks)} 个)</h3>
<table><tr><th>#</th><th>状态</th><th>问题</th></tr>{task_rows}</table>
</div>

<footer>Generated by Gleanix Investigation Loop Engine · 单文件离线可用 · 转发即审计</footer>
</body></html>"""

    out = workspace / "dossier.html"
    out.write_text(doc, encoding="utf-8")
    return out
