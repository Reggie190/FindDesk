"""Test the model API contract using mock responses; does not start Ollama."""
import io
import json
from unittest.mock import patch
from urllib.error import HTTPError
from assistant_tools import test_model, ollama_choice, MODEL_ERRORS, model_error
from skill_loader import load_skills, LOCATION, EVENT, REPORT, BEFORE, LATEST


def mock_chat(req, timeout):
    assert req.full_url == "http://127.0.0.1:11434/api/chat"
    data = json.loads(req.data)
    assert data["model"] == "gemma4:latest" and data["stream"] is False
    assert all("images" not in m for m in data["messages"])
    q = data["messages"][-1]["content"]
    name = REPORT if "報告" in q else (EVENT if "畫面" in q else LOCATION)
    assert {t["function"]["name"] for t in data["tools"]} == {REPORT,EVENT,LOCATION}
    args = {"scope":LATEST} if name==LOCATION else {}
    if name==EVENT:
        args = {"scope":BEFORE, "include_image":True}
    fn = {"name":name, "arguments":args}
    return io.BytesIO(json.dumps({"message":{"tool_calls":[{"function":fn}]}}).encode())


if __name__ == "__main__":
    skills = load_skills()
    with patch("urllib.request.build_opener") as opener:
        transport = opener.return_value.open
        transport.side_effect = mock_chat
        assert test_model()[0]
        assert ollama_choice(skills,"給我消失前的畫面","包包") == (EVENT,BEFORE,True)
        assert ollama_choice(skills,"產生調查報告","包包")[0] == REPORT
        for e in (ConnectionRefusedError(), HTTPError("",404,"",{},None), TimeoutError(), ValueError()):
            transport.side_effect=e
            assert not test_model()[0]
        transport.side_effect = lambda *args, **kwargs: io.BytesIO(b'{"message":{"content":"No tool"}}')
        assert not test_model()[0]
    print("Gemma skill routing and error handling passed with simulated model responses.")
