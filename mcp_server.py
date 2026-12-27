"""FindDesk MCP server. Reserve stdout for MCP messages."""
from typing import Literal, Any
from mcp.server import MCPServer
from queries import read_tool, search_objects as search_saved

server = MCPServer("FindDesk", log_level="WARNING")
Scope = Literal["whole_video", "before_alert"]


@server.tool()
def get_last_seen(run_id: str, scope: Scope = "whole_video") -> dict[str, Any]:
    """查詢指定紀錄的最後偵測時間和區域，或最近一次持續未偵測前的位置。"""
    return read_tool(run_id, "get_last_seen", scope)


@server.tool()
def get_last_image(run_id: str, scope: Scope = "whole_video") -> dict[str, Any]:
    """取得最後偵測或最近一次提醒前的 JPEG 影格、時間與區域。"""
    return read_tool(run_id, "get_last_image", scope)


@server.tool()
def get_object_history(run_id: str) -> dict[str, Any]:
    """取得本次分析的完整事件列表、狀態與參數。"""
    return read_tool(run_id, "get_object_history")


@server.tool()
def search_objects(question: str) -> dict[str, Any]:
    """依使用者描述的物品類別和顏色查詢所有已存紀錄，回傳候選摘要，不含影像。"""
    return search_saved(question)


if __name__ == "__main__":
    server.run(transport="stdio")
