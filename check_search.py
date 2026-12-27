"""Run end-to-end lookup, actual MCP, simulated Ollama and camera playback in a disposable DB."""
import os
import tempfile
from pathlib import Path
import time
import json
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

def run_tests():
    import database
    import finddesk_query as query
    from assistant_tools import answer
    from vision import SAMPLES
    app=AppTest.from_file(str(SAMPLES.parent/"app.py"),default_timeout=150).run()
    def verify():
        assert not app.exception, [e.message for e in app.exception]
        assert not app.error, [e.value for e in app.error]
    def click(label):
        button=next(b for b in app.button if b.label==label)
        assert not button.disabled, label
        button.click().run()
        verify()
    def search(q):
        app.text_input(key="item_question").input(q)
        click("搜尋已存紀錄")
        _,result,mode=app.session_state["found_records"]
        assert mode=="MCP · stdio",mode
        return result["matches"]
    verify()
    first=database.recent()[0]["id"]
    assert search("我的紅色背包呢？")==[]
    assert search("黑色背包最後在哪裡？")[0]["id"]==first
    click("開啟這筆紀錄並查詢")
    assert app.radio[0].value=="已存紀錄"
    result=app.session_state["response"][1]
    assert "00:09.64" in result["text"] and result["transport"]=="MCP · stdio", result["text"]
    assert not answer(first,database.load(first),"紅色水瓶在哪裡")["tools"]
    print("Saved record and MCP lookup passed",flush=True)
    app.radio[0].set_value("上傳影片").run()
    verify()
    app.file_uploader[0].set_value(("sample.mp4",(SAMPLES/"CAVIAR_Pickup.mp4").read_bytes(),"video/mp4")).run()
    app.text_input(key="item_question").input("幫我找黑色包包").run()
    with patch.object(query,"HTTPConnection") as transport:
        reply=transport.return_value.getresponse.return_value
        reply.status=200
        reply.read.return_value=json.dumps({"message":{"content":json.dumps({"items":[
            {"label":"黑色背包","box_2d":[174,451,303,580]}]})}}).encode()
        click("用 Gemma 4 在畫面找物品")
        assert any(x.value=="黑色背包" for x in app.text_input)
        assert any(x.value==(260,334) for x in app.slider)
    click("開始分析影片")
    hits=search("黑色背包最後在哪裡？")
    assert len(hits)==2, hits
    picker=next(x for x in app.selectbox if x.label.startswith("有多筆"))
    assert picker.value is None
    picker.select(first).run()
    verify()
    click("開啟這筆紀錄並查詢")
    assert app.session_state["saved_run"]==first
    print("Upload, mocked proposals, disambiguation passed",flush=True)
    app.radio[0].set_value("攝影機").run()
    verify()
    app.checkbox(key="stream_demo").set_value(True).run()
    click("擷取示範首幀")
    click("開始監控")
    time.sleep(.55)
    app.run()
    verify()
    job=app.session_state["live_job"]
    click("停止監控")
    assert job.done.wait(4)
    app.run()
    verify()
    assert app.radio[0].value=="已存紀錄"
    run=app.session_state["saved_run"]
    row=database.load(run,full=True)
    assert row["live"] and row["last"] and row["video_sha256"] is None
    assert len(search("黑色包包在哪裡？"))==3
    print("Live playback, persistence, cross-source lookup passed",flush=True)
    with patch("mcp_client.execute",side_effect=TimeoutError()):
        app.text_input(key="item_question").input("我的紅色包包呢？")
        click("搜尋已存紀錄")
        assert app.session_state["found_records"][2]=="直接讀取 SQLite"
    print("Local fallback passed",flush=True)

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FINDDESK_DATA"]=tmp
        run_tests()
