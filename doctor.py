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


def check_brave():
    if not config.BRAVE_SEARCH_API_KEY:
        report(FAIL, "Brave 搜索", "BRAVE_SEARCH_API_KEY 未设置",
               fix="到 https://api.search.brave.com 申请 key,填入 .env")
        return
    try:
        resp = requests.get(
            config.BRAVE_SEARCH_ENDPOINT,
            headers={"Accept": "application/json",
                     "X-Subscription-Token": config.BRAVE_SEARCH_API_KEY},
            params={"q": "gleanix doctor selftest", "count": 1}, timeout=15,
        )
        if resp.status_code == 200:
            report(PASS, "Brave 搜索连通")
        elif resp.status_code in (401, 403):
            report(FAIL, "Brave 搜索", f"HTTP {resp.status_code} 鉴权失败",
                   fix="检查 BRAVE_SEARCH_API_KEY 是否有效")
        elif resp.status_code == 429:
            report(WARN, "Brave 搜索", "429 限流(key 有效,当前配额已满)")
        else:
            report(FAIL, "Brave 搜索", f"HTTP {resp.status_code}: {resp.text[:120]}")
    except Exception as e:
        report(FAIL, "Brave 搜索", f"{type(e).__name__}: {e}", fix="检查网络/代理")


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
    print("\n-- 搜索与浏览器 --")
    check_brave()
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
