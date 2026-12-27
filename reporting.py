"""Generate factual Traditional Chinese reports from tool results."""
from vision import clock


def position(result):
    if not result["found"]:
        if result["scope"] == "before_alert":
            return "未觸發持續未偵測提醒，沒有對應的提醒前影格。"
        return "這段影片沒有匹配到目標。"
    when = "最近一次提醒前" if result["scope"] == "before_alert" else "整段影片中"
    return f"{when}，最後一次偵測到{result['object']}是在 {clock(result['time'])}，位置在畫面{result['zone']}。"


def history(result):
    return [f"{clock(e['time'])}  {e['event']}" + (" · "+e["zone"] if e["zone"]!="—" else "")
            for e in result["events"]]


def report(results):
    h = results["get_object_history"]
    last, image = results["get_last_seen"], results["get_last_image"]
    lines = ["FindDesk 物品事件調查報告", "", f"影片　{h['source']}", f"紀錄　{h['run']}",
             f"目標　{h['object']}　／　{h['method']}　／　{h['fps']:g} FPS",
             f"門檻　{h['threshold']:.2f}　／　持續 {h['wait']:g} 秒未偵測後提醒",
             f"片尾狀態　{h['status']}　／　提醒 {h['alerts']} 次", "", position(last)]
    events = h["events"]
    indices = [i for i,e in enumerate(events) if e["event"] == "持續未偵測"]
    if indices:
        idx = indices[-1]
        alert = events[idx]
        start = next(e["time"] for e in reversed(events[:idx]) if e["event"] == "開始未偵測")
        end = min(h.get("duration") or h["count"]/h["fps"], alert["time"]+3)
        returned = next((e["time"] for e in events[idx+1:] if e["event"]=="重新出現"), None)
        lines += ["", "最近一次提醒", position(image),
                  f"開始未偵測　{clock(start)}", f"發出提醒　{clock(alert['time'])}",
                  f"其後重新偵測　{clock(returned) if returned is not None else '片段內無紀錄'}",
                  ("本次攝影機監控只保留關鍵影格，未錄製整段影片。" if h.get("live") else
                   f"建議回看　{clock(max(0,start-3))} 至 {clock(end)}")]
    elif last["found"]:
        lines.append("本段未觸發持續未偵測提醒。")
    else:
        lines.append("全片未偵測到目標，無法推定物品是否消失。")
    lines.extend(["", "事件時間軸", *(history(h) or ["無事件"]), "",
                  "時間從本片起點計算。未偵測也可能源於遮擋、光線或外觀變化，請對照原始影像確認。"])
    if h["source"].startswith("CAVIAR_"):
        lines += ["EC Funded CAVIAR project/IST 2001 37540 · CC BY-SA · 影片經剪輯及放大",
                  "https://homepages.inf.ed.ac.uk/rbf/CAVIARDATA1/"]
    return "\n".join(lines)
