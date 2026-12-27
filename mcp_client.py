"""Use a short-lived local stdio session for one query, grouping all its tools."""
import asyncio
import json
import os
from pathlib import Path
import sys

from queries import TOOLS
from database import ROOT

SERVER = Path(__file__).with_name("mcp_server.py").resolve()


async def exchange(run, plan):
    from mcp import Client, StdioServerParameters
    params = StdioServerParameters(command=sys.executable, args=["-X", "utf8", str(SERVER)],
                                   cwd=SERVER.parent, env={"FINDDESK_DATA":str(ROOT),"PYTHONUTF8":"1"})
    async with Client(params, read_timeout_seconds=30) as session:
        names = {tool.name for tool in (await session.list_tools()).tools}
        if names != set(TOOLS):
            raise ValueError("MCP 工具清單與專案版本不符。")
        results = []
        for name, scope in plan:
            if name not in TOOLS:
                raise ValueError("未知工具。")
            if name == "search_objects":
                if run is not None:
                    raise ValueError("搜尋工具不可帶入預選紀錄。")
                args = {"question":scope}
            else:
                args = {"run_id":run}
                if name != "get_object_history":
                    args["scope"] = scope
            reply = await session.call_tool(name,args)
            if reply.is_error:
                raise RuntimeError(f"{name} 讀取分析紀錄失敗。")
            payload = reply.structured_content
            if payload is None and len(reply.content) == 1 and reply.content[0].type == "text":
                payload = json.loads(reply.content[0].text)
            if name=="search_objects":
                if not isinstance(payload,dict) or not isinstance(payload.get("matches"),list):
                    raise ValueError("MCP 未回傳搜尋結果。")
            elif not isinstance(payload,dict) or payload.get("run") != run:
                raise ValueError("MCP 回覆不屬於目前的紀錄。")
            results.append(payload)
        return results


def execute(run, plan):
    # Streamlit uses a script thread. On Windows select a subprocess-capable loop.
    factory = asyncio.ProactorEventLoop if os.name == "nt" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        return runner.run(asyncio.wait_for(exchange(run,plan),timeout=60))
