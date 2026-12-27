"""舊版啟動指令相容入口。請保留同資料夾的 app.py、程式模組與 samples。"""
from pathlib import Path
from runpy import run_path

if __name__ == "__main__":
    run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")
