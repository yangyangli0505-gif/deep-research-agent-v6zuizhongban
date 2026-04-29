"""
工具注册表 v2 - 更新 web_search 描述
==================================

v2 改动：
- web_search 描述里明确告知 LLM "重复 query 会返回 cached 结果 + dedup 警告"
- 这是 prompt-as-API-doc 的体现：让 LLM 理解工具行为，自己决定重复时怎么办
"""

from .web_search import web_search, reset_search_cache, get_search_stats
from .web_fetch import web_fetch


TOOL_REGISTRY = {
    "web_search": {
        "description": (
            "Search the web for current information. "
            "Returns search results with title, url, and snippet. "
            "\n\n"
            "IMPORTANT: This tool has built-in deduplication. "
            "If you search the same query (or a semantically similar one) "
            "multiple times, subsequent calls return cached results with a "
            "WARNING message asking you to try different keywords. "
            "This prevents wasting tokens on repeated searches. "
            "When you see a DEDUP warning, do NOT retry with minor variations — "
            "instead, try a fundamentally different angle, fetch a URL from "
            "previous results, or finalize your finding."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query. Keep it concise (3-8 words).",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Max results (default 5, max 10).",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
        "handler": web_search,
    },
    "web_fetch": {
        "description": (
            "Fetch the full text content of a specific URL. "
            "Use this AFTER web_search when you need to read a particular page in detail. "
            "Returns the cleaned text content of the page (truncated if too long)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The full URL to fetch (must include https://).",
                },
            },
            "required": ["url"],
        },
        "handler": web_fetch,
    },
}


__all__ = ["TOOL_REGISTRY", "reset_search_cache", "get_search_stats"]
