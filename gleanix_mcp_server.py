# -*- coding: utf-8 -*-
"""
Gleanix - Deep Research 6.0 MCP Server
Exposes Web Search and File writing capabilities to the Agent.
"""
import os
import sys
import requests
import subprocess
from bs4 import BeautifulSoup
from mcp.server.fastmcp import FastMCP

# Redirect all print() calls to stderr globally so it doesn't break JSON-RPC
import builtins
_original_print = builtins.print
def _stderr_print(*args, **kwargs):
    kwargs.setdefault('file', sys.stderr)
    _original_print(*args, **kwargs)
builtins.print = _stderr_print

# Load config
from config import BRAVE_SEARCH_API_KEY

mcp = FastMCP("Gleanix Local Server")

@mcp.tool()
def search_web_for_info(query: str, max_results: int = 5) -> str:
    """
    Search the web for real-time information.
    Returns formatted text snippets containing the title, URL, and snippet.
    """
    if not BRAVE_SEARCH_API_KEY:
        return "[ERROR] BRAVE_SEARCH_API_KEY is not set in .env"
        
    try:
        headers = {
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": BRAVE_SEARCH_API_KEY
        }
        resp = requests.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers=headers,
            params={"q": query, "count": max_results},
            timeout=10
        )
        resp.raise_for_status()
        data = resp.json()
        
        results = data.get("web", {}).get("results", [])
        if not results:
            return f"No results found for query: {query}"
            
        output = []
        for r in results:
            output.append(f"Title: {r.get('title')}\nURL: {r.get('url')}\nSnippet: {r.get('description')}\n")
        return "\n---\n".join(output)
    except Exception as e:
        return f"Error performing web search: {str(e)}"

@mcp.tool()
def browse_page_with_cdp(url: str) -> str:
    """
    Extract text content from a web page URL.
    """
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        
        soup = BeautifulSoup(resp.text, "html.parser")
        # Remove script and style elements
        for script in soup(["script", "style", "nav", "footer", "header"]):
            script.decompose()
            
        text = soup.get_text(separator="\n", strip=True)
        # Limit to 10000 chars to avoid blowing up context window
        return text[:10000]
    except Exception as e:
        return f"Error browsing page {url}: {e}"

@mcp.tool()
def write_knowledge_note(topic: str, content: str) -> str:
    """
    Write a markdown note to the local knowledge base directory.
    """
    import re
    safe_name = re.sub(r'[^a-zA-Z0-9_\u4e00-\u9fa5]', '_', topic) + ".md"
    kb_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge_base")
    os.makedirs(kb_dir, exist_ok=True)
    
    file_path = os.path.join(kb_dir, safe_name)
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Successfully saved knowledge note to {file_path}"
    except Exception as e:
        return f"Failed to save note: {e}"

@mcp.tool()
def query_nansen(command: str) -> str:
    """
    Query on-chain crypto analytics using Nansen CLI.
    Example commands:
    - 'research token screener --chain solana'
    - 'research smart-money netflow --chain solana'
    - 'trade quote --chain solana --from SOL --to USDC --amount 1000'
    """
    try:
        full_cmd = f"npx.cmd -y nansen-cli {command}" if sys.platform == 'win32' else f"npx -y nansen-cli {command}"
        result = subprocess.run(full_cmd, shell=True, capture_output=True, text=True)
        if result.returncode != 0:
            return f"[Nansen Error] {result.stderr}"
        return result.stdout[:15000]
    except Exception as e:
        return f"[Error executing Nansen] {str(e)}"

if __name__ == "__main__":
    mcp.run()
