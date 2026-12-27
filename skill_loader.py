"""Read local skill descriptions and validated, declarative MCP workflows."""
from pathlib import Path
import yaml
from queries import LATEST, BEFORE, RECORD_TOOLS as TOOLS

BASE = Path(__file__).resolve().parent / "skills"
LOCATION, EVENT, REPORT = "object_location", "event_retrieval", "investigation_report"
IMAGE_WORDS = ("照片","畫面","影像","圖片","截圖","相片","影格","擷取")
BEFORE_WORDS = ("消失前","消失之前","離開前","移走前","提醒前","不見前","拿走前","拿走之前")


def load_skills():
    result = {}
    for key in (LOCATION, EVENT, REPORT):
        name = key.replace("_","-")
        path = BASE / name / "SKILL.md"
        raw = path.read_text(encoding="utf-8-sig")
        _, header, body = raw.split("---", 2)
        doc = yaml.safe_load(header)
        meta = doc["metadata"]
        tools = [t.strip() for t in meta["tools"].split(",")]
        if doc["name"] != name or not body.strip() or not tools or any(t not in TOOLS for t in tools):
            raise ValueError(f"無效的技能設定 {name}")
        result[key] = dict(title=meta["title"], tools=tools, description=doc["description"],
                           keywords=meta["keywords"].split(","), instructions=body.strip())
    return result


def rule_choice(skills, question):
    scope = BEFORE if any(w in question for w in BEFORE_WORDS) else LATEST
    image = any(w in question for w in IMAGE_WORDS)
    for key in (REPORT, EVENT, LOCATION):
        if any(w in question for w in skills[key]["keywords"]):
            if key == EVENT and scope == BEFORE and not image and "紀錄" not in question:
                return LOCATION, BEFORE, False
            return key, scope, image
    return None, scope, False


def workflow(skills, key, scope, image, has_alert):
    """Expand a selected skill into a bounded tool sequence. Model never supplies a run ID."""
    plan = []
    for tool in skills[key]["tools"]:
        if tool == "get_last_image" and key == EVENT and not image:
            continue
        target = scope
        if key == REPORT:
            target = BEFORE if tool == "get_last_image" and has_alert else LATEST
        if tool == "get_object_history":
            target = LATEST
        plan.append((tool,target))
    return plan
