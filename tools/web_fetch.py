"""
Web Fetch Tool
==============

抓取指定 URL 的正文内容。

为什么和 web_search 分开？
- search 给的是摘要（500 字），适合广泛探索
- fetch 给的是全文，适合深入某一篇
- 让 Agent 自己决定"先广搜还是深读"，这就是 ReAct 的"reasoning + acting"

设计决策：
- 用 trafilatura 提取正文（去掉导航、广告、页脚等噪声）
- 截断到 8000 字符，避免单个工具调用就把 context 撑爆
- 失败时返回错误字符串，不抛异常
"""

import httpx


# 标准浏览器 UA，避免被反爬
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

MAX_CONTENT_LENGTH = 8000  # 字符数上限


def web_fetch(url: str) -> str:
    """抓取 URL 的正文文本。

    Returns:
        正文字符串（已截断），或 "Error: ..." 字符串
    """
    if not url.startswith(("http://", "https://")):
        return f"Error: invalid URL (must start with http:// or https://): {url}"

    try:
        response = httpx.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=20.0,
            follow_redirects=True,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as e:
        return f"Error: HTTP {e.response.status_code} for {url}"
    except httpx.TimeoutException:
        return f"Error: timeout fetching {url}"
    except Exception as e:
        return f"Error: {type(e).__name__}: {str(e)}"

    html = response.text

    # 用 trafilatura 提取正文
    try:
        import trafilatura
        text = trafilatura.extract(html, include_comments=False, include_tables=True)
        if text:
            return _truncate(text)
    except ImportError:
        pass  # trafilatura 没装就 fallback

    # Fallback: 用 BeautifulSoup 简单清洗
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        # 删掉脚本、样式、导航
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
        return _truncate(text)
    except ImportError:
        return _truncate(html)  # 实在不行返回原始 HTML（不推荐但保底）


def _truncate(text: str) -> str:
    """截断到 MAX_CONTENT_LENGTH 字符，并加一个明确的标记。"""
    if len(text) <= MAX_CONTENT_LENGTH:
        return text
    return text[:MAX_CONTENT_LENGTH] + f"\n\n[... truncated, original length: {len(text)} chars ...]"
