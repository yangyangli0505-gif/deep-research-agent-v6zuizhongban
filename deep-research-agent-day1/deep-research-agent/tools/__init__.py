"""
工具注册表
==========

设计选择：用 dict 而不是装饰器注册。

为什么？
- 装饰器虽然优雅，但调试时不直观（看不到全貌）
- 显式注册 + 一个文件管理，新人 / 面试官 5 秒就能看完所有工具
- Hello-Agents 用了 ToolRegistry 类，我们这里更轻量，但思路是一样的
"""

from .web_search import web_search
from .web_fetch import web_fetch


TOOL_REGISTRY = {
    "web_search": {
        "description": (
            "Search the web for current information. "
            "Use this when you need facts, recent news, or to find authoritative sources. "
            "Returns a list of search results with title, url, and snippet."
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
                    "description": "Max number of results to return (default 5, max 10).",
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
