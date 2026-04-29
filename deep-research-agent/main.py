"""
入口文件
========

跑一个示例 query 来验证 Agent 工作正常。

Windows 用户：
- 在 PowerShell 或 cmd 里跑都行
- 如果中文输出乱码，先执行: chcp 65001
"""

import sys
from agent import Agent
from tools import TOOL_REGISTRY


SYSTEM_PROMPT = """You are a research assistant. Your job is to answer the user's question \
by searching the web and reading relevant pages.

Guidelines:
- Start with web_search to find relevant sources (use 3-5 keywords, not full sentences)
- For important sources, use web_fetch to read the full content
- Cross-check facts from at least 2 sources before stating them as conclusions
- Cite your sources by URL in the final answer
- If information is conflicting or unclear, say so explicitly
- Keep the final answer concise (under 500 words) but well-structured

Stop searching once you have enough information to answer confidently. \
Do not over-search."""


def main():
    # 默认 query，也可以从命令行传
    if len(sys.argv) > 1:
        user_query = " ".join(sys.argv[1:])
    else:
        user_query = "What is Anthropic's Claude Code? When was it released and what's it for?"

    agent = Agent(
        system_prompt=SYSTEM_PROMPT,
        tools=TOOL_REGISTRY,
        max_iterations=8,
        verbose=True,
    )

    final_answer = agent.run(user_query)

    print("\n" + "=" * 60)
    print("DONE")
    print("=" * 60)
    print(f"Total messages in history: {len(agent.messages)}")


if __name__ == "__main__":
    # Windows 控制台中文支持
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
