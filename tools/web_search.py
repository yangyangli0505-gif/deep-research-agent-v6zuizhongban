"""
Web Search Tool v2 - 带 Cache 和 Dedup
====================================

v2 改动（基于 v3.2 测试发现的死循环 bug）:

实测发现 agent 在压缩死循环里反复搜 'GPT-5 release date' 7 次。
原因：压缩后 agent 看不到自己搜过什么，重复搜索浪费 token + 加剧压缩死循环。

修复策略：query-level dedup with cache + warning

关键设计决策:

1. Normalize 不只是字符串匹配
   - "GPT-5 release date" 和 "gpt-5 release date 2025" 大概率是同一意图
   - 简单做法：小写 + 去标点 + 排序词后比较
   - 命中率适中，不会让 agent 改一个标点就绕过

2. Soft warning 而不是 hard reject
   - 不直接拒绝（agent 可能没好替代）
   - 返回 cached 结果（节省 API 调用）+ 明确警告"已搜过"+ 建议换角度
   - 让 LLM 自己看到"哦我搜过了"，可以基于这个事实做决策

3. Cache 是 instance-level 不是 global
   - 每个 ResearcherAgent 实例独立 cache
   - 跨 agent 不共享（因为每个 agent 研究的子问题不同，可能合理重叠）
   - 单 agent run 期间 cache 持续

4. 与 compression 互补不冲突
   - compression 管 messages 大小（agent 看到的）
   - dedup 管搜索历史（agent 看不到的，存在 client 层）
   - 即使压缩后 agent "忘了"，dedup 还记得，会拦它

为什么 normalize 没用 embedding 相似度？
- 多一次 API 调用，慢且贵
- embedding 阈值难调（0.85? 0.90?）
- normalize 简单可解释，对 demo 项目够用
- 真要做产品化，再升级到 embedding-based dedup
"""

import os
import re
import httpx
from typing import Optional


TAVILY_API_URL = "https://api.tavily.com/search"


# Module-level cache (per Python process)
# 注意：这是简化设计，多 agent 并发会共享 cache。
# 真正生产应该用 instance-level cache 传入 web_search。
# 这里用 module-level 是为了演示 dedup 机制，简化 demo。
_search_cache: dict[str, list[dict]] = {}
_search_count: dict[str, int] = {}  # 记录每个 query 被搜过几次


def _normalize_query(query: str) -> str:
    """归一化 query，用于 dedup 匹配。

    操作：
    1. 小写
    2. 去标点
    3. 拆词后排序（让 'A vs B' 和 'B vs A' 视为相同）
    4. 去停用词（"the", "a", "of" 等）

    示例：
    - "GPT-5 release date" → "date gpt5 release"
    - "GPT-5 Release Date 2025" → "2025 date gpt5 release"  ← 不算重复（多了 2025）
    - "Release date of GPT-5" → "date gpt5 release"  ← 算重复 ✓
    """
    # 小写
    text = query.lower()
    # 去标点（保留字母数字和空格）
    text = re.sub(r"[^a-z0-9\s]", "", text)
    # 拆词
    words = text.split()
    # 去停用词
    stopwords = {"the", "a", "an", "of", "in", "for", "to", "and", "or", "with", "on", "at"}
    words = [w for w in words if w not in stopwords]
    # 排序后拼接
    return " ".join(sorted(words))


def web_search(query: str, max_results: int = 5) -> dict:
    """搜索网页，含 dedup 检查。

    Returns:
        dict (注意 v2 返回 dict 不是 list，因为要包含 dedup 元信息):
            {
                "results": [...],
                "cached": bool,         # 是否从 cache 拿
                "search_count": int,    # 这个 query 被搜过几次
                "warning": str | None,  # dedup 警告（如果有）
            }
    """
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return {
            "results": [{"error": "TAVILY_API_KEY not set"}],
            "cached": False,
            "search_count": 0,
            "warning": None,
        }

    max_results = max(1, min(10, max_results))

    # ===== Dedup 检查 =====
    normalized = _normalize_query(query)
    _search_count[normalized] = _search_count.get(normalized, 0) + 1
    count = _search_count[normalized]

    if normalized in _search_cache:
        # 命中 cache → 返回缓存结果 + 强警告
        cached_results = _search_cache[normalized]
        warning = (
            f"⚠️  DEDUP: You have already searched this query "
            f"(or a semantically equivalent one) {count} times. "
            f"Returning cached results. To make progress, try: "
            f"(1) different keywords from a new angle, "
            f"(2) web_fetch a specific URL from previous results, "
            f"(3) or call submit_finding if you have enough information."
        )
        return {
            "results": cached_results,
            "cached": True,
            "search_count": count,
            "warning": warning,
        }

    # ===== 真实 API 调用 =====
    try:
        response = httpx.post(
            TAVILY_API_URL,
            json={
                "api_key": api_key,
                "query": query,
                "max_results": max_results,
                "search_depth": "basic",
                "include_answer": False,
            },
            timeout=30.0,
        )
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as e:
        return {
            "results": [{"error": f"HTTP {e.response.status_code}: {e.response.text[:200]}"}],
            "cached": False,
            "search_count": count,
            "warning": None,
        }
    except httpx.TimeoutException:
        return {
            "results": [{"error": "Tavily timed out (30s)"}],
            "cached": False,
            "search_count": count,
            "warning": None,
        }
    except Exception as e:
        return {
            "results": [{"error": f"Tavily failed: {type(e).__name__}: {str(e)}"}],
            "cached": False,
            "search_count": count,
            "warning": None,
        }

    raw_results = data.get("results", [])
    simplified = [
        {
            "title": r.get("title", "")[:200],
            "url": r.get("url", ""),
            "snippet": r.get("content", "")[:500],
        }
        for r in raw_results
    ]

    # 存入 cache
    _search_cache[normalized] = simplified

    return {
        "results": simplified,
        "cached": False,
        "search_count": count,
        "warning": None,
    }


def reset_search_cache():
    """清空 cache。每次 run 之间手动调用，避免跨 run 污染。"""
    global _search_cache, _search_count
    _search_cache = {}
    _search_count = {}


def get_search_stats() -> dict:
    """获取搜索统计，用于评估和日志。"""
    return {
        "unique_queries": len(_search_cache),
        "total_searches": sum(_search_count.values()),
        "duplicate_attempts": sum(c - 1 for c in _search_count.values() if c > 1),
        "queries_with_dups": sum(1 for c in _search_count.values() if c > 1),
    }
