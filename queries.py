"""Read-only functions shared by the MCP server and explicit offline fallback."""
import base64
import database

LATEST = "whole_video"
BEFORE = "before_alert"
RECORD_TOOLS = ("get_last_seen", "get_last_image", "get_object_history")
TOOLS = RECORD_TOOLS + ("search_objects",)

def search_objects(question):
    """Search only saved metadata. No file names supplied by the user are opened."""
    from finddesk_query import lookup
    if not isinstance(question, str) or len(question)>220:
        raise ValueError("請把問題縮短到 220 個字以內。")
    rows=list(database.catalog())
    matches,note=lookup(question,rows)
    return {"matches":matches,"note":note}


def lookup(data, scope):
    if scope == BEFORE:
        for e in reversed(data["events"]):
            if e["event"] == "持續未偵測":
                return e["last_time"], e["last_zone"], e["image"]
    elif scope == LATEST:
        if data["last"]:
            return data["last"]["time"], data["last"]["zone"], "last.jpg"
    else:
        raise ValueError("無效的查詢範圍。")
    return None


def read_tool(run, name, scope=LATEST):
    if name not in RECORD_TOOLS:
        raise ValueError("不支援的工具。")
    data = database.load(run)
    result = {"object":data["object"], "run":run}
    if name == "get_object_history":
        result.update(events=data["events"], alerts=data["alerts"], status=data["status"],
                      wait=data["wait"], threshold=data["threshold"], source=data["source"],
                      count=data["count"], fps=data["fps"], method=data["method"],
                      live=data.get("live",False), duration=data.get("duration"))
    else:
        found = lookup(data,scope)
        result.update(scope=scope, found=bool(found))
        if found:
            t, zone, file = found
            result.update(time=t, zone=zone)
            if name == "get_last_image":
                raw = database.image_path(run,file).read_bytes()
                result.update(image=file, jpeg=base64.b64encode(raw).decode("ascii"))
    return result
