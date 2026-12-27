"""Run against the real clips, isolated DB and real stdio. No model needed."""
import csv
import io
import os
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

def test():
    from vision import CASES, SAMPLES, analyze_sample, archive
    import database
    from assistant_tools import answer
    from mcp_client import execute
    expected = {"CAVIAR_Pickup.mp4":(500,9.64,[11.68]),"CAVIAR_Chair.mp4":(550,15.08,[17.12]),
                "CAVIAR_Box.mp4":(200,7.96,[])}
    assert set(expected)=={p.name for p in SAMPLES.glob("*.mp4")}
    records,rows=[],[]
    for case,(file,label,roi) in CASES.items():
        data = analyze_sample(case)
        video = (SAMPLES/file).read_bytes()
        run = database.save(data,file,video)
        assert run == database.save(data,file,video)
        records.append(run)
        restored = database.load(run,full=True)
        assert restored["pictures"]==data["pictures"] and restored["events"]==data["events"]
        with zipfile.ZipFile(io.BytesIO(archive(restored))) as z:
            assert z.testzip() is None
        r = answer(run,restored,"產生事件調查報告")
        assert r["transport"]=="MCP · stdio" and not r["warning"],r["warning"]
        assert len(r["tools"])==3 and r["jpeg"]==data["pictures"]["before_001.jpg" if data["alerts"] else "last.jpg"]
        times = [e["time"] for e in restored["events"] if e["event"]=="持續未偵測"]
        assert (data["count"],data["last"]["time"],times)==expected[file]
        assert file in r["report"] and (("開始未偵測" in r["report"]) == bool(times))
        assert not answer(run,data,"是誰拿走的")["tools"]
        rows.append([file,label,data["count"],len(times),data["last"]["time"],times[0] if times else "",r["transport"]])
        print(rows[-1],flush=True)
    assert len(database.recent()) == 3
    assert not execute(run,[("get_last_image","before_alert")])[0]["found"]
    data = database.load(records[0])
    r=answer(records[0],data,"給我消失前的畫面")
    assert "00:09.64" in r["text"] and r["transport"]=="MCP · stdio"
    with patch("assistant_tools.ollama_choice",side_effect=OSError()), patch("mcp_client.execute",side_effect=TimeoutError()):
        r=answer(records[0],data,"包包最後在哪裡？",True)
        assert r["warning"] and "00:09.64" in r["text"] and r["transport"]=="直接讀取 SQLite"
    with (SAMPLES.parent/"check_results.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["sample","object","frames","alerts","last_seen_seconds","alert_seconds","transport"])
        w.writerows(rows)
    print("SQLite, evidence, reports, stdio MCP, fallback and export passed.")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FINDDESK_DATA"]=tmp
        test()
