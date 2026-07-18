# -*- coding: utf-8 -*-
"""
Gleanix Doctor — first-run self-check.

Runs REAL connectivity tests (not just "is the key set") and prints an exact
fix for every failure. Run this before your first investigation:

    python doctor.py
"""
import sys
import time

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

import requests

import config

PASS, FAIL, WARN = "[PASS]", "[FAIL]", "[WARN]"
_failures = 0
_warnings = 0


def report(status: str, name: str, detail: str = "", fix: str = ""):
    global _failures, _warnings
    print(f"  {status} {name}" + (f" — {detail}" if detail else ""))
    if fix:
        print(f"         fix: {fix}")
    if status == FAIL:
        _failures += 1
    elif status == WARN:
        _warnings += 1


def check_env_file():
    p = config.PROJECT_ROOT / ".env"
    if p.exists():
        report(PASS, ".env 文件存在")
    else:
        report(FAIL, ".env 文件不存在",
               fix="cp .env.example .env 然后填入 LLM_API_KEY 和 BRAVE_SEARCH_API_KEY")


def check_llm(model: str, label: str, required: bool = True):
    if not config.LLM_API_KEY:
        report(FAIL, f"LLM 连通 ({label})", "LLM_API_KEY 未设置",
               fix="在 .env 中设置 LLM_API_KEY(OpenRouter 或兼容网关的 key)")
        return
    try:
        t0 = time.time()
        resp = requests.post(
            f"{config.LLM_API_BASE.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {config.LLM_API_KEY}",
                     "Content-Type": "application/json"},
            json={"model": model, "max_tokens": 5,
                  "messages": [{"role": "user", "content": "ping"}]},
            timeout=45,
        )
        ms = int((time.time() - t0) * 1000)
        if resp.status_code == 200:
            report(PASS, f"LLM 连通 ({label}: {model})", f"{ms}ms")
        elif resp.status_code == 401:
            report(FAIL, f"LLM 连通 ({label})", "401 鉴权失败",
                   fix="检查 .env 的 LLM_API_KEY 是否正确、是否有余额")
        elif resp.status_code == 404 or resp.status_code == 400:
            body = resp.text[:150]
            report(FAIL if required else WARN, f"LLM 连通 ({label})",
                   f"HTTP {resp.status_code}: {body}",
                   fix=f"模型名 '{model}' 可能不存在于 {config.LLM_API_BASE},检查 .env 中的模型配置")
        else:
            report(FAIL if required else WARN, f"LLM 连通 ({label})",
                   f"HTTP {resp.status_code}: {resp.text[:150]}")
    except Exception as e:
        report(FAIL if required else WARN, f"LLM 连通 ({label})", f"{type(e).__name__}: {e}",
               fix="检查网络/代理;如走代理需设置 HTTPS_PROXY 环境变量")


def _probe_anysearch():
    """Live AnySearch probe (anonymous works; key raises limits). Returns
    (status, detail, fix)."""
    headers = {"Content-Type": "application/json",
               "X-Anysearch-Client": config.ANYSEARCH_CLIENT_HEADER}
    if config.ANYSEARCH_API_KEY:
        headers["Authorization"] = f"Bearer {config.ANYSEARCH_API_KEY}"
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "search",
                          "arguments": {"query": "gleanix doctor selftest", "max_results": 1}}}
    try:
        resp = requests.post(config.ANYSEARCH_ENDPOINT, json=payload,
                             headers=headers, timeout=config.ANYSEARCH_TIMEOUT)
    except Exception as e:
        return WARN, f"{type(e).__name__}: {e}", "检查网络/代理"
    mode = "带 key" if config.ANYSEARCH_API_KEY else "匿名"
    if resp.status_code == 200 and "error" not in resp.json():
        return PASS, f"连通({mode})", ""
    if resp.status_code in (401, 403):
        return WARN, f"HTTP {resp.status_code} 鉴权失败", "检查 ANYSEARCH_API_KEY(或留空用匿名)"
    if resp.status_code == 429:
        return WARN, "429 限流(配额已满)", "填 ANYSEARCH_API_KEY 提升限额"
    return WARN, f"HTTP {resp.status_code}: {resp.text[:120]}", ""


def _probe_brave():
    """Live Brave probe. Returns (status, detail, fix) or None if no key set."""
    if not config.BRAVE_SEARCH_API_KEY:
        return None
    try:
        resp = requests.get(
            config.BRAVE_SEARCH_ENDPOINT,
            headers={"Accept": "application/json",
                     "X-Subscription-Token": config.BRAVE_SEARCH_API_KEY},
            params={"q": "gleanix doctor selftest", "count": 1}, timeout=15,
        )
    except Exception as e:
        return WARN, f"{type(e).__name__}: {e}", "检查网络/代理"
    if resp.status_code == 200:
        return PASS, "连通", ""
    if resp.status_code in (401, 403):
        return WARN, f"HTTP {resp.status_code} 鉴权失败", "检查 BRAVE_SEARCH_API_KEY"
    if resp.status_code == 429:
        return WARN, "429 限流(key 有效,配额已满)", ""
    return WARN, f"HTTP {resp.status_code}: {resp.text[:120]}", ""


def check_search():
    """Search is a provider chain (AnySearch primary → Brave fallback). It only FAILS if NO
    provider is reachable — any one working means search works. AnySearch is
    anonymous-capable, so search normally works with zero search keys."""
    order = getattr(config, "SEARCH_PROVIDER_ORDER", ["anysearch", "brave"])
    probes = {"anysearch": _probe_anysearch, "brave": _probe_brave}
    any_pass = False
    reported = False
    for name in order:
        probe = probes.get(name)
        if not probe:
            continue
        res = probe()
        if res is None:  # provider not configured (e.g. no Brave key) — skip quietly
            continue
        status, detail, fix = res
        report(status, f"搜索源 {name}", detail, fix)
        reported = True
        if status == PASS:
            any_pass = True
    if not any_pass:
        if not reported:
            report(FAIL, "搜索源", "没有可用的搜索 provider",
                   fix="AnySearch 匿名即可用(检查网络),或填 ANYSEARCH_API_KEY / BRAVE_SEARCH_API_KEY")
        else:
            report(FAIL, "搜索源", "配置的 provider 均不可用 — 见上方各项",
                   fix="修复其中任一即可(AnySearch 匿名可用)")


def check_chromium():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        report(WARN, "Playwright 未安装", "JS 页面将无法一手渲染",
               fix="pip install playwright && playwright install chromium")
        return
    try:
        with sync_playwright() as p:
            exe = p.chromium.executable_path
            import os
            if exe and os.path.exists(exe):
                report(PASS, "Chromium 内核就绪", exe)
            else:
                report(WARN, "Playwright 已装但 Chromium 未下载",
                       fix="playwright install chromium")
    except Exception as e:
        report(WARN, "Chromium 检查异常", str(e), fix="playwright install chromium")


def check_optional_deps():
    for mod, why, fix in [
        ("fitz", "PDF 论文/财报解析", "pip install PyMuPDF"),
        ("docx", "本地 DOCX 读取", "pip install python-docx"),
        ("markdown", "查账档案 Dossier 渲染", "pip install markdown"),
    ]:
        try:
            __import__(mod)
            report(PASS, f"可选依赖 {mod}", why)
        except ImportError:
            report(WARN, f"可选依赖 {mod} 未安装", why, fix=fix)
    if config.MCP_SERVERS_FILE.exists():
        try:
            __import__("mcp")
            report(PASS, "MCP 客户端可用", f"将加载 {config.MCP_SERVERS_FILE.name}")
        except ImportError:
            report(FAIL, "mcp_servers.json 存在但 mcp 包未安装", fix="pip install mcp")
    else:
        report(PASS, "MCP 未配置(可选)", "如需接入,cp mcp_servers.example.json mcp_servers.json")


def check_storage():
    try:
        from agent.store import Store
        s = Store(config.DB_PATH)
        s.audit(None, "DOCTOR", "selfcheck")
        s.close()
        report(PASS, "SQLite 账本可写", str(config.DB_PATH))
    except Exception as e:
        report(FAIL, "SQLite 账本", str(e), fix=f"检查 {config.DATA_DIR} 目录权限")
    try:
        t = config.WORKSPACES_DIR / ".doctor_touch"
        t.write_text("ok", encoding="utf-8")
        t.unlink()
        report(PASS, "workspaces 目录可写", str(config.WORKSPACES_DIR))
    except Exception as e:
        report(FAIL, "workspaces 目录", str(e))


def check_model_capabilities():
    """Cross-model contract probe: the engine drives ANY OpenAI-compatible
    endpoint (config.LLM_API_BASE), but the Director loop has hard requirements.
    Verify the CONFIGURED model actually meets them with real calls, so swapping
    models surfaces gaps here instead of mid-investigation.

      - TOOL CALLING (REQUIRED): the loop is driven by tool_calls. No support = FAIL.
      - JSON output (recommended): structured calls; the parser is defensive, so
        a miss is a WARN, not a FAIL.
      - usage reporting (recommended): budget guardrails use it; llm.py estimates
        when absent, so a miss is a WARN.
    """
    if not config.LLM_API_KEY:
        report(WARN, "模型能力探测", "LLM_API_KEY 未设置,跳过")
        return
    model = config.LLM_MODEL
    url = f"{config.LLM_API_BASE.rstrip('/')}/chat/completions"
    hdr = {"Authorization": f"Bearer {config.LLM_API_KEY}", "Content-Type": "application/json"}

    # --- 1) tool calling (REQUIRED) ---
    tool = [{"type": "function", "function": {
        "name": "record", "description": "record a number",
        "parameters": {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}}}]
    try:
        r = requests.post(url, headers=hdr, timeout=45, json={
            "model": model, "temperature": 0,
            "messages": [{"role": "user", "content": "Call the record tool with n=7. Use the tool, do not answer in text."}],
            "tools": tool})
        ok = False
        usage_present = False
        if r.status_code == 200:
            d = r.json()
            usage_present = bool((d.get("usage") or {}).get("total_tokens"))
            msg = (d.get("choices") or [{}])[0].get("message", {})
            ok = bool(msg.get("tool_calls"))
        if ok:
            report(PASS, "工具调用 (tool_calls) — 引擎循环的硬性要求", model)
        elif r.status_code == 200:
            report(FAIL, "工具调用 (tool_calls)", f"模型 {model} 未返回 tool_calls",
                   fix="Director 循环依赖工具调用。改用支持 OpenAI function-calling 的模型(见 README「模型契约」)")
        else:
            report(FAIL, "工具调用 (tool_calls)", f"HTTP {r.status_code}: {r.text[:120]}",
                   fix="确认该端点支持 tools 参数;或更换模型")
    except Exception as e:
        report(FAIL, "工具调用 (tool_calls)", f"{type(e).__name__}: {e}")
        usage_present = False

    # --- 2) JSON mode (recommended) ---
    try:
        r = requests.post(url, headers=hdr, timeout=45, json={
            "model": model, "temperature": 0,
            "messages": [{"role": "user", "content": 'Reply with ONLY this JSON: {"ok": true}'}],
            "response_format": {"type": "json_object"}})
        if r.status_code == 200:
            report(PASS, "JSON 模式 (response_format)", "端点接受 response_format")
            if not (r.json().get("usage") or {}).get("total_tokens"):
                usage_present = usage_present  # unchanged; usage judged below
        elif r.status_code == 400 and "response_format" in r.text.lower():
            report(WARN, "JSON 模式 (response_format)", "端点拒绝该参数",
                   fix="无需处理:llm.py 会自动去掉该参数重试,解析器可容错解析纯文本 JSON")
        else:
            report(WARN, "JSON 模式 (response_format)", f"HTTP {r.status_code}(非阻断)")
    except Exception as e:
        report(WARN, "JSON 模式 (response_format)", f"{type(e).__name__}: {e}(非阻断)")

    # --- 3) usage reporting (recommended) ---
    if usage_present:
        report(PASS, "用量上报 (usage.total_tokens)", "预算护栏使用真实用量")
    else:
        report(WARN, "用量上报 (usage.total_tokens)", "该端点未返回 usage",
               fix="无需处理:llm.py 会用字符估算推进预算,护栏仍然生效(仅精度下降)")


def main():
    print("=" * 60)
    print("  Gleanix Doctor — 首跑自检")
    print("=" * 60)
    print("\n-- 配置与密钥 --")
    check_env_file()
    print("\n-- LLM 连通(会产生极小费用)--")
    check_llm(config.LLM_MODEL, "主模型", required=True)
    check_llm(config.LLM_RESEARCH_MODEL, "研究模型", required=True)
    check_llm(config.VISION_MODEL, "视觉模型", required=False)
    print("\n-- 模型能力契约(跨模型通用性,会产生极小费用)--")
    check_model_capabilities()
    print("\n-- 搜索与浏览器 --")
    check_search()
    check_chromium()
    print("\n-- 依赖与存储 --")
    check_optional_deps()
    check_storage()

    print("\n" + "=" * 60)
    if _failures:
        print(f"  结果: {_failures} 项失败, {_warnings} 项警告 — 按上面的 fix 逐项修复后重跑 python doctor.py")
        sys.exit(1)
    print(f"  结果: 全部通过 ({_warnings} 项警告)。可以开跑:")
    print('  python main.py                    # 调查前探讨')
    print('  python main.py --objective "..."  # 直接执行')
    sys.exit(0)


if __name__ == "__main__":
    main()
