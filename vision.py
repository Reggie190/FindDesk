"""一次讀一幀，保存事件、座標與關鍵影格。時間使用影片的固定 FPS。"""
import csv
import io
import json
import math
import zipfile
from pathlib import Path

import cv2 as cv
import numpy as np

SAMPLES = Path(__file__).resolve().parent / "samples"
# 取自 CAVIAR 實拍片段。ROI 使用 (左, 上, 寬, 高)，時間相對於裁切後的影片。
SAMPLE_WAIT = 2.0
SAMPLE_THRESHOLD = 0.90
CASES = {
    "01　牆邊包包被取走": ("CAVIAR_Pickup.mp4", "包包", (260, 75, 74, 56)),
    "02　椅旁包包被取走": ("CAVIAR_Chair.mp4", "包包", (198, 193, 42, 38)),
    "03　紙箱留在原地": ("CAVIAR_Box.mp4", "紙箱", (260, 157, 71, 76)),
}


def analyze_sample(case, wait=SAMPLE_WAIT, threshold=SAMPLE_THRESHOLD):
    filename, label, roi = CASES[case]
    result = analyze(SAMPLES / filename, roi, wait, threshold)
    result.update(object=label, sample=filename, dataset="CAVIAR")
    return result


def clock(t):
    if t is None:
        return "—"
    mins, rem = divmod(round(t * 100), 6000)
    return f"{mins:02d}:{rem//100:02d}.{rem%100:02d}"


def jpeg(frame, box=None):
    if box:
        x, y, w, h = box
        frame = frame.copy()
        cv.rectangle(frame, (x, y), (x+w-1, y+h-1), (50, 210, 255), max(2, frame.shape[1]//300))
    ok, encoded = cv.imencode(".jpg", frame)
    if not ok:
        raise ValueError("無法儲存關鍵影格")
    return encoded.tobytes()


def first_frame(path):
    cap = cv.VideoCapture(str(path))
    try:
        ok, frame = cap.read()
        if not ok:
            raise ValueError("找不到可讀取的首幀，請改用 H.264 MP4 影片。")
        return frame
    finally:
        cap.release()


def bottle_detector():
    # 僅使用官方預訓練權重，沒有載入使用者上傳之模型的功能。
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("請先依 README 安裝選配的 YOLO 套件，或改用首幀框選。") from exc
    model = YOLO("yolov8n.pt")
    def detect(frame):
        res = model.predict(frame, classes=[39], conf=0.10, imgsz=480, device="cpu", verbose=False)[0]
        if len(res.boxes) == 0:
            return 0.0, None
        idx = int(res.boxes.conf.argmax())
        x, y, r, b = map(int, res.boxes.xyxy[idx].tolist())
        return float(res.boxes.conf[idx]), (x, y, r-x, b-y)
    return detect


def analyze(path, roi, wait=5.0, threshold=0.75, progress=None, detector=None):
    if not 0 < wait <= 3600 or not 0 < threshold <= 1:
        raise ValueError("請檢查時間與分數門檻。")
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"找不到影片 {path}，請確認已完整解壓縮。")
    if not path.stat().st_size:
        raise ValueError(f"空白影片檔案 {path.name}，請重新取得影片。")
    cap = cv.VideoCapture(str(path))
    frames, events, pictures = [], [], {}
    last = gap = last_pixels = None
    alerts = 0
    flagged = False

    def log(kind, pos="—", image=""):
        events.append({"event":kind, "time":t, "zone":pos, "last_time":last["time"] if last else None,
                       "last_zone":last["zone"] if last else "—", "image":image})

    try:
        if not cap.isOpened():
            raise ValueError(f"OpenCV 無法開啟 {path.name}，請確認檔案完整且可解碼。")
        fps = cap.get(cv.CAP_PROP_FPS)
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("影片無法解碼或缺少幀率，請改用固定幀率的 MP4。")
        total = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        n_wait = math.ceil(fps*wait - 1e-8)
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            i = len(frames)
            t = round(i / fps, 5)
            h, w = frame.shape[:2]
            if detector:
                score, box = detector(frame)
            else:
                gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
                if not i:
                    x,y,bw,bh = map(int, roi)
                    if min(x,y)<0 or min(bw,bh)<5 or x+bw>w or y+bh>h:
                        raise ValueError("請在首幀內選取完整的物品。")
                    patch = gray[y:y+bh,x:x+bw].copy()
                    if patch.std()<2:
                        raise ValueError("範圍內幾乎沒有紋理，請選入物品邊緣或標籤。")
                _, score, _, (x,y) = cv.minMaxLoc(cv.matchTemplate(gray,patch,cv.TM_CCOEFF_NORMED))
                box = (x,y,bw,bh)
            found = box is not None and score >= threshold
            if found:
                x, y, bw, bh = box
                zone = ("左側","中間","右側")[min(2,int(3*(x+bw/2)/w))]
                prev = last
                last = {"time":t,"zone":zone,"frame":i+1,"box":box}
                last_pixels = frame.copy()
                if not prev:
                    log("首次出現",zone)
                elif gap is not None:
                    log("重新出現" if flagged else "短暫中斷結束",zone)
                elif zone != prev["zone"]:
                    log("跨區移動",zone)
                gap, flagged = None, False
            elif last is not None:
                if gap is None:
                    gap = i
                    log("開始未偵測")
                if not flagged and i-gap >= n_wait:
                    alerts += 1
                    flagged = True
                    filename = f"before_{alerts:03d}.jpg"
                    pictures[filename] = jpeg(last_pixels, last["box"])
                    log("持續未偵測",image=filename)
            frames.append({"frame":i+1,"seconds":t,"score":round(score,5),"found":int(found),
                           "zone":zone if found else "", "x":x if found else "", "y":y if found else "",
                           "width":bw if found else "", "height":bh if found else ""})
            if progress and (i % 12 == 0):
                progress(min(0.99,(i+1)/max(total,1)))
    finally:
        cap.release()
    if not frames:
        raise ValueError("沒有可讀影格。")
    if last:
        pictures["last.jpg"] = jpeg(last_pixels, last["box"])
    status = ("未曾偵測" if not last else "持續未偵測" if flagged else
              "暫時未偵測" if gap is not None else "畫面中可見")
    if progress:
        progress(1.0)
    return {"fps":fps,"count":len(frames),"threshold":threshold,"wait":wait,
            "roi":roi,"method":"YOLOv8n" if detector else "OpenCV","status":status,
            "alerts":alerts,"last":last,"events":events,"pictures":pictures,"frames":frames}


def csv_bytes(rows, columns):
    fp = io.StringIO(newline="")
    writer = csv.DictWriter(fp,fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    return fp.getvalue().encode("utf-8-sig")


def archive(data):
    buff = io.BytesIO()
    with zipfile.ZipFile(buff,"w",zipfile.ZIP_DEFLATED) as z:
        summary = {k:v for k,v in data.items() if k not in ("pictures","frames","events")}
        z.writestr("summary.json",json.dumps(summary,ensure_ascii=False,indent=2))
        z.writestr("events.csv",csv_bytes(data["events"],["event","time","zone","last_time","last_zone","image"]))
        z.writestr("frames.csv",csv_bytes(data["frames"],list(data["frames"][0])))
        for file, image in data["pictures"].items():
            z.writestr(file,image)
    return buff.getvalue()
