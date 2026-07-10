# -*- coding: utf-8 -*-
"""
Smoke test for the anti-bot fetch pipeline (agent/net.py + tools.fetch_page).

Run INSIDE the venv from the project root:
    venv\\Scripts\\python.exe smoke_test_fetch.py       (Windows)
    ./venv/bin/python smoke_test_fetch.py               (Linux/macOS)

What it does:
  1. Fetches one URL from each target category and reports WHICH TIER served it
     (1 plain-HTTP / 2 Chromium / 3 unblocker), so you can see the escalation.
  2. Runs a per-provider unblocker probe (ScraperAPI vs ZenRows independently)
     on the hardest targets, so you can see the failover behavior directly.

Edit TARGETS below to point at whatever sites matter to you.
"""
import asyncio

import config
from agent import net
from agent.tools import fetch_page

try:
    from agent.browser import shutdown_browser
except Exception:  # pragma: no cover
    async def shutdown_browser():
        return


# (label, url) — covers the four categories you care about.
TARGETS = [
    ("baseline  ", "https://example.com/"),
    ("EDGAR     ", "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany"
                   "&CIK=0000320193&type=10-K&count=5"),
    ("Google    ", "https://www.google.com/search?q=anthropic+claude"),
    ("Cloudflare", "https://nowsecure.nl/"),
]


def tier_of(result: str) -> str:
    if result.startswith("[VIA UNBLOCKER]"):
        return "3 · unblocker"
    if result.startswith("[RENDERED VIA CHROMIUM]"):
        return "2 · chromium"
    if net.is_block_marker(result):
        return "FAILED"
    return "1 · plain-http"


async def main():
    chain = [m for m, _ in net.unblocker_chain()]
    print("=" * 72)
    print("Gleanix fetch-pipeline smoke test")
    print(f"  proxy          : {'ON' if config.PROXY_URL else 'off (direct)'}")
    print(f"  unblocker chain: {' -> '.join(chain) if chain else 'none configured'}")
    print(f"  EDGAR UA       : {config.EDGAR_USER_AGENT}")
    print("=" * 72)

    for label, url in TARGETS:
        try:
            res = await fetch_page(url)
        except Exception as e:
            res = f"[ERROR] {e}"
        ok = not net.is_block_marker(res)
        body = res.split("\n", 1)[-1] if ok and "\n" in res else res
        preview = " ".join(body[:180].split())
        print(f"\n[{label}] {url}")
        print(f"   tier    : {tier_of(res)}")
        print(f"   result  : {'OK' if ok else 'FAIL'}   ({len(res)} chars)")
        print(f"   preview : {preview}")

    print("\n" + "=" * 72)
    print("Per-provider unblocker probe (each provider tried independently)")
    print("=" * 72)
    if net.unblocker_configured():
        for label, url in [("Google", TARGETS[2][1]), ("Cloudflare", TARGETS[3][1])]:
            print(f"\n{label}: {url}")
            # Blocking calls — fine for a one-off diagnostic; run off the loop.
            results = await asyncio.to_thread(net.probe_unblocker, url)
            for mode, ok, note in results:
                mark = "OK " if ok else "x  "
                print(f"   {mode:12} {mark} {note}")
    else:
        print("  no unblocker configured — set GLEANIX_UNBLOCKER_API_KEY "
              "and/or ZENROWS_API_KEY in .env")

    await shutdown_browser()
    print("\nDone.")


if __name__ == "__main__":
    asyncio.run(main())
