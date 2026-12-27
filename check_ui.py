"""Real Streamlit + SQLite + MCP integration, simulated Ollama."""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

def test():
    from check_gemma import mock_chat
    from vision import SAMPLES, CASES
    a = AppTest.from_file(str(SAMPLES.parent / "app.py"), default_timeout=180).run()
    def click(label):
        next(b for b in a.button if b.label == label).click().run()
        assert not a.exception and not a.error, (a.exception,a.error)
    assert not a.exception and not a.error and a.metric[1].value=="00:09.64"
    assert [s.value for s in a.slider]==[2.0,0.90]
    click("測試 MCP 連線")
    assert a.success
    for q,tool in [("包包最後在哪裡？","get_last_seen"),("給我消失前的畫面","get_last_image"),
                   ("列出完整移動紀錄","get_object_history"),("產生事件調查報告","get_object_history")]:
        click(q)
        r = a.session_state["response"][1]
        assert any(t.startswith(tool) for t in r["tools"]) and r["transport"]=="MCP · stdio"
    assert "00:11.68" in r["report"] and r["jpeg"] and len(a.get("download_button"))==2
    print("MCP buttons, skill routing and report passed",flush=True)
    a.toggle[0].set_value(True).run()
    with patch("urllib.request.build_opener") as o:
        o.return_value.open.side_effect=mock_chat
        click("測試 Gemma 工具呼叫")
        assert a.success
        click("產生事件調查報告")
        r = a.session_state["response"][1]
        assert r["mode"]=="Ollama · gemma4:latest" and r["transport"]=="MCP · stdio" and not r["warning"]
    a.toggle[0].set_value(False).run()
    for name, last, alerts in zip(list(CASES)[1:], ["00:15.08","00:07.96"], ["1 次","0 次"]):
        a.selectbox[0].select(name).run()
        assert not a.exception and not a.error and a.session_state["response"] is None
        assert a.metric[1].value == last and a.metric[3].value == alerts
        print(name, [m.value for m in a.metric],flush=True)
    a.radio[0].set_value("已存紀錄").run()
    assert not a.exception and len(a.selectbox[0].options)==3
    click("給我消失前的畫面")
    assert not a.session_state["response"][1]["image"]
    a.radio[0].set_value("上傳影片").run()
    f=SAMPLES/"CAVIAR_Pickup.mp4"
    a.file_uploader[0].set_value(("test.mp4", f.read_bytes(), "video/mp4")).run()
    assert not a.exception
    next(i for i in a.text_input if i.label=="物品名稱").input("包包")
    for slider in a.slider:
        if "水平" in slider.label:
            slider.set_value((260,334))
        elif "垂直" in slider.label:
            slider.set_value((75,131))
        elif "相似度" in slider.label:
            slider.set_value(0.9)
        elif "提醒" in slider.label:
            slider.set_value(2.0)
    click("開始分析影片")
    assert a.metric[1].value=="00:09.64"
    a.radio[0].set_value("已存紀錄").run()
    click("給我消失前的畫面")
    assert a.session_state["response"][1]["image"]=="before_001.jpg"
    print("Interface tests passed")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FINDDESK_DATA"]=tmp
        test()
