"""Gemma or the offline router chooses a skill. Each tool receives only the current run ID."""
import base64
import json
import urllib.error
import urllib.request
from skill_loader import (load_skills, rule_choice, workflow, IMAGE_WORDS, BEFORE_WORDS,
                          LOCATION, EVENT, REPORT)
from queries import BEFORE, LATEST, read_tool
import mcp_client
import reporting

MODEL = "gemma4:latest"
MODEL_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError)


def ollama_choice(skills, question, label):
    tools = []
    for key, skill in skills.items():
        properties = {}
        if key != REPORT:
            properties["scope"] = {"type":"string", "enum":[LATEST,BEFORE]}
        if key == EVENT:
            properties["include_image"] = {"type":"boolean"}
        tools.append({"type":"function","function":{
            "name":key, "description":skill["description"] + skill["instructions"],
            "parameters":{"type":"object","properties":properties,"required":list(properties)}}})
    msg = (f"本段影片的目標物品為{label}。只呼叫一個最適合的技能。"
           "調查或製作報告選 investigation_report。要求照片、歷史或消失時間選 event_retrieval。"
           "單問最後位置選 object_location。不要自行回答或推測人物。")
    payload = {"model":MODEL,"stream":False,"think":False,"tools":tools,
               "options":{"temperature":0,"num_predict":300},
               "messages":[{"role":"system","content":msg},{"role":"user","content":question}]}
    request = urllib.request.Request("http://127.0.0.1:11434/api/chat",
        data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=120) as res:
        calls = json.load(res)["message"].get("tool_calls")
    if not isinstance(calls,list) or len(calls) != 1:
        raise ValueError("預期一個技能呼叫。")
    fn = calls[0]["function"]
    key = fn["name"]
    if key not in skills:
        raise ValueError("未知技能。")
    args = fn.get("arguments") or {}
    if isinstance(args,str):
        args = json.loads(args)
    if not isinstance(args,dict) or set(args)-{"scope","include_image"}:
        raise ValueError("未知的參數。")
    scope = args.get("scope",LATEST)
    image = args.get("include_image",False)
    if scope not in (LATEST,BEFORE) or not isinstance(image,bool):
        raise ValueError("無效的查詢參數。")
    if any(w in question for w in BEFORE_WORDS):
        scope = BEFORE
    return key, scope, image or any(w in question for w in IMAGE_WORDS)

def model_error(err):
    if isinstance(err, urllib.error.HTTPError):
        if err.code == 404:
            return f"請執行 ollama list 確認有 {MODEL}，並檢查 Ollama 服務。"
        return f"Ollama 回傳 HTTP {err.code}。請檢查模型是否能載入及支援工具呼叫。"
    if isinstance(err, TimeoutError):
        return "Ollama 等待逾時，首次載入模型可能較慢，請稍後再試。"
    if isinstance(err, OSError):
        return "連不上本機 Ollama，請開啟 Ollama 並確認服務使用 11434 連接埠。"
    return f"{MODEL} 未回傳可用的工具呼叫，請檢查 Ollama 版本或換個問法。"


def test_model():
    try:
        key,scope,_ = ollama_choice(load_skills(), "包包最後在哪裡？請選 object_location。","包包")
    except MODEL_ERRORS as err:
        return False, model_error(err)
    if (key,scope) != (LOCATION,LATEST):
        return False, f"{MODEL} 已回應，但未選到預期的物品位置技能。"
    return True, f"{MODEL} 已選擇物品位置查詢技能。"


def answer(run, data, q, agent=False):
    out = dict(mode="規則查詢", warning="", tools=[], history=[], image=None,
               report=None, skill="", transport="", text="", jpeg=None)
    if any(w in q for w in ("是誰","誰拿","偷走","小偷","誰把","被誰","為什麼")):
        out.update(mode="範圍限制", text="只能查詢物品的偵測紀錄，無法判定身分、去向或原因。")
        return out
    from finddesk_query import attributes, search_label
    asked_groups, asked_colors=attributes(q)
    groups,colors=attributes(search_label(data))
    if (asked_groups and not asked_groups.issubset(groups)) or not asked_colors.issubset(colors):
        out.update(mode="物品核對",text="這筆紀錄的物品名稱或顏色與問題不符，請用上方「搜尋已存紀錄」尋找其他物品。")
        return out
    skills = load_skills()
    rule = rule_choice(skills,q)
    if rule[0] is None and (asked_groups or data["object"] in q):
        rule=(LOCATION,LATEST,False)
    choice = rule
    if agent:
        try:
            choice = ollama_choice(skills,q,data["object"])
            if (rule[0] == REPORT and choice[0] != REPORT) or (rule[2] and choice[0] == LOCATION):
                raise ValueError("查詢需求不符")
            out["mode"] = f"Ollama · {MODEL}"
        except MODEL_ERRORS as err:
            out["warning"] = model_error(err) + " 這次已改用規則查詢。"
            choice = rule
    key, scope, image = choice
    if not key:
        out["text"] = "請詢問最後位置、消失前畫面、事件歷史或調查報告。"
        return out
    out["skill"] = skills[key]["title"]
    plan = workflow(skills,key,scope,image,data["alerts"]>0)
    try:
        values = mcp_client.execute(run,plan)
        out["transport"] = "MCP · stdio"
    except Exception as err:
        out["transport"] = "直接讀取 SQLite"
        out["warning"] += f" MCP 連線或執行失敗（{type(err).__name__}），改用本機查詢。請測試 MCP 連線。"
        values = [read_tool(run, name, s) for name,s in plan]
    results = {}
    for (name,s),value in zip(plan,values,strict=True):
        results[name] = value
        out["tools"].append(f"{name}({s if name!='get_object_history' else ''})")
    h = results.get("get_object_history")
    if h is not None:
        out["history"] = reporting.history(h)
        out["text"] = f"共 {len(h['events'])} 筆事件，持續未偵測提醒 {h['alerts']} 次。"
    if "get_last_seen" in results:
        out["text"] = reporting.position(results["get_last_seen"])
    if "get_last_image" in results:
        picture = results["get_last_image"]
        out["text"] = reporting.position(picture)
        if picture["found"]:
            out["image"] = picture["image"]
            out["jpeg"] = base64.b64decode(picture["jpeg"],validate=True)
    if key == REPORT:
        out["report"] = reporting.report(results)
        out["history"] = []
        out["text"] = ""
    return out
