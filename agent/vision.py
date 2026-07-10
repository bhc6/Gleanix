# -*- coding: utf-8 -*-
"""
Vision capability: extract data from images (charts, tokenomics diagrams,
architecture figures, screenshots) via a vision-capable model.

Design constraints:
  - Goes through the shared LLMClient: honors LLM_API_BASE, counts against
    the token budget, inherits retries/fallback.
  - Accepts http(s) URLs ONLY. No local file paths — a prompt-injected
    researcher must not gain a channel to read files off the host machine.
  - Read-only: it looks at pixels and returns text.
"""
import config
from agent.llm import LLMClient
from agent.tools import ToolRegistry

_VISION_SYSTEM = (
    "You are a precise visual data extractor for a research engine. Read the image and "
    "answer the query with concrete data: numbers, axis labels, legend entries, trends, "
    "entity names, dates. Transcribe visible text exactly. If the image is unreadable or "
    "does not contain the requested information, say so plainly — never guess values."
)


def register_vision_tool(registry: ToolRegistry, llm: LLMClient):
    async def analyze_image(image_url: str, query: str) -> str:
        if not str(image_url).lower().startswith(("http://", "https://")):
            return "[ERROR] Only http(s) image URLs are supported (no local paths)."
        try:
            msg = await llm.chat(
                [
                    {"role": "system", "content": _VISION_SYSTEM},
                    {"role": "user", "content": [
                        {"type": "text", "text": query},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ]},
                ],
                model=config.VISION_MODEL,
                temperature=0.1,
                max_tokens=config.VISION_MAX_TOKENS,
            )
            content = msg.get("content") or ""
            return f"[VISION ANALYSIS of {image_url}]\n{content}" if content \
                else "[ERROR] Vision model returned empty content."
        except Exception as e:
            return f"[ERROR] Vision analysis failed: {e}"

    registry.register("analyze_image", {
        "type": "function",
        "function": {
            "name": "analyze_image",
            "description": (
                "Extract data from an image URL using a vision model: charts, tokenomics "
                "graphs, architecture diagrams, infographics, screenshots. Use when key "
                "data exists only as an image on a page. Ask a specific question — e.g. "
                "'read the funding amounts per round from this bar chart'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "image_url": {"type": "string", "description": "http(s) URL of the image."},
                    "query": {"type": "string", "description": "What specific data to extract."},
                },
                "required": ["image_url", "query"],
            },
        },
    }, analyze_image)
