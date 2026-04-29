"""
Web Search Tool - Tavily API
============================

为什么选 Tavily：
- 专为 LLM Agent 设计，返回结构清晰（title + url + content）
- 自带 snippet 提取，省去自己抓页面再解析的麻烦
- 免费额度每月 1000 次，够个人项目用很久

API 文档：https://docs.tavily.com/
"""

import os
import httpx


TAVILY_API_URL = "https://api.tavily.com/search"


def web_search(query: str, max_results: int = 5) -> list[dict]:
    """调用 Tavily API 搜索网页。

    Args:
        query: 搜索关键词
        max_results: 最多返回几条（1-10）

    Returns:
        list of {"title": str, "url": str, "snippet": str}

    设计决策：
    - 不抛异常，失败时返回带 error 字段的 list，让 Agent 看到错误自己决定怎么办
    - 截断 snippet 长度（每条 ~500 字），避免 token 爆炸
    - max_results clamp 到 [1, 10]，防止模型瞎填
    """
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return [{"error": "TAVILY_API_KEY not set in environment"}]

    max_results = max(1, min(10, max_results))

    try:
        response = httpx.post(
            TAVILY_API_URL,
            json={
                "api_key": api_key,
                "query": query,
                "max_results": max_results,
                "search_depth": "basic",  # "advanced" 更准但慢且贵，开发期用 basic
                "include_answer": False,  # 我们自己用 LLM 总结，不要 Tavily 的 answer
            },
            timeout=30.0,
        )
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as e:
        return [{"error": f"Tavily HTTP error: {e.response.status_code} - {e.response.text[:200]}"}]
    except httpx.TimeoutException:
        return [{"error": "Tavily request timed out (30s)"}]
    except Exception as e:
        return [{"error": f"Tavily request failed: {type(e).__name__}: {str(e)}"}]

    results = data.get("results", [])
    # 简化输出格式 + 截断 snippet
    return [
        {
            "title": r.get("title", "")[:200],
            "url": r.get("url", ""),
            "snippet": r.get("content", "")[:500],
        }
        for r in results
    ]
