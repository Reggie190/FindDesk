"""Local, silent camera capture for FindDesk. No camera is opened at import."""
from pathlib import Path
from threading import Event, Thread
import math
import os
import time
import cv2 as cv

SAMPLE = Path(__file__).resolve().parent/"samples"/"CAVIAR_Pickup.mp4"
CAMERA_ERROR = "無法讀取攝影機。請關閉相機、Teams 或其他占用程式，確認 Windows 允許桌面應用程式存取相機，或改用其他編號。"


def prepare(frame):
    if frame is None or not frame.size:
        raise RuntimeError(CAMERA_ERROR)
    h,w=frame.shape[:2]
    ratio=min(640/w,480/h,1)
    return cv.resize(frame,(round(w*ratio),round(h*ratio)),interpolation=cv.INTER_AREA) if ratio<1 else frame


def open_source(source):
    if isinstance(source,Path):
        if source != SAMPLE or not source.is_file():
            raise ValueError("找不到示範影片。")
        cap=cv.VideoCapture(str(source))
        ok,frame=cap.read()
        if ok:
            return cap,frame
        cap.release()
        raise RuntimeError("示範影片無法解碼。")
    if not isinstance(source,int) or source not in range(6):
        raise ValueError("請選擇本機鏡頭編號 0 到 5。")
    for backend in ([cv.CAP_DSHOW,cv.CAP_ANY] if os.name=="nt" else [cv.CAP_ANY]):
        cap=cv.VideoCapture(source,backend)
        try:
            if cap.isOpened():
                cap.set(cv.CAP_PROP_FRAME_WIDTH,640)
                cap.set(cv.CAP_PROP_FRAME_HEIGHT,480)
                for _ in range(10):
                    ok,frame=cap.read()
                    if ok and frame is not None and frame.size:
                        return cap,frame
        except cv.error:
            pass
        cap.release()
    raise RuntimeError(CAMERA_ERROR)


def snapshot(source):
    cap,frame=open_source(source)
    try:
        if isinstance(source,int):
            for _ in range(7):
                ok,next_frame=cap.read()
                if ok:
                    frame=next_frame
        return prepare(frame)
    finally:
        cap.release()


def jpeg(frame,box=None):
    if box:
        frame=frame.copy()
        x,y,w,h=box
        cv.rectangle(frame,(x,y),(x+w-1,y+h-1),(20,212,255),2)
    ok,buf=cv.imencode(".jpg",frame,[cv.IMWRITE_JPEG_QUALITY,88])
    if not ok:
        raise RuntimeError("無法編碼預覽影像。")
    return buf.tobytes()


class Tracker:
    def __init__(self,reference,roi,label,wait,threshold):
        x,y,w,h=roi
        self.shape=reference.shape[:2]
        if min(x,y)<0 or min(w,h)<8 or y+h>self.shape[0] or x+w>self.shape[1]:
            raise ValueError("請在畫面內選擇至少 8 × 8 像素的目標。")
        self.template=cv.cvtColor(reference[y:y+h,x:x+w],cv.COLOR_BGR2GRAY)
        if self.template.std()<3:
            raise ValueError("選取範圍太單調，請加入物品輪廓、標誌或紋理。")
        self.label=label
        self.roi=roi
        self.wait=wait
        self.threshold=threshold
        self.last=None
        self.gap=None
        self.flagged=False
        self.alerts=0
        self.events=[]
        self.frames=[]
        self.pictures={}
        self.last_pixels=None
        self.status="未曾偵測"

    def log(self,t,event,zone="—",image=""):
        self.events.append(dict(time=t,event=event,zone=zone,image=image,
            last_time=self.last["time"] if self.last else None,last_zone=self.last["zone"] if self.last else "—"))

    def step(self,frame,seconds):
        if frame.shape[:2]!=self.shape:
            raise ValueError("鏡頭解析度改變，請重新擷取參考畫面。")
        t=round(seconds,4)
        if self.frames and t-self.frames[-1]["seconds"]>1.5:
            self.log(t,"影像中斷，重新計時")
            if not self.flagged:
                self.gap=None
        gray=cv.cvtColor(frame,cv.COLOR_BGR2GRAY)
        _,score,_,(x,y)=cv.minMaxLoc(cv.matchTemplate(gray,self.template,cv.TM_CCOEFF_NORMED))
        h,w=self.template.shape
        found=score>=self.threshold
        zone=""
        if found:
            zone=("左側","中間","右側")[min(2,int(3*(x+w/2)/self.shape[1]))]
            prev=self.last
            self.last=dict(time=t,zone=zone,frame=len(self.frames)+1,box=(x,y,w,h))
            self.last_pixels=frame.copy()
            if not prev:
                self.log(t,"首次出現",zone)
            elif self.gap is not None:
                self.log(t,"重新出現" if self.flagged else "短暫中斷結束",zone)
            elif prev["zone"]!=zone:
                self.log(t,"跨區移動",zone)
            self.gap=None
            self.flagged=False
            self.status="畫面中可見"
        elif self.last is not None:
            if self.gap is None:
                self.gap=t
                self.log(t,"開始未偵測")
            if not self.flagged and t-self.gap+1e-8>=self.wait:
                self.flagged=True
                self.alerts+=1
                key=f"before_{self.alerts:03d}.jpg"
                self.pictures[key]=jpeg(self.last_pixels,self.last["box"])
                self.log(t,"持續未偵測",image=key)
            self.status="持續未偵測" if self.flagged else "暫時未偵測"
        self.frames.append(dict(frame=len(self.frames)+1,seconds=t,score=round(score,5),found=int(found),
            zone=zone,x=x if found else "",y=y if found else "",width=w if found else "",height=h if found else ""))
        return jpeg(frame,(x,y,w,h) if found else None)

    def finish(self):
        if not self.frames:
            return None
        if self.last:
            self.pictures["last.jpg"]=jpeg(self.last_pixels,self.last["box"])
        duration=self.frames[-1]["seconds"]
        rate=(len(self.frames)-1)/duration if duration else 1.0
        return dict(object=self.label,wait=self.wait,threshold=self.threshold,method="OpenCV Live", live=True,
            fps=round(rate,4),count=len(self.frames),roi=self.roi,frames=self.frames,events=self.events,
            pictures=self.pictures,last=self.last,status=self.status,alerts=self.alerts,duration=duration)


class Monitor:
    """Capture only while the Streamlit page sends heartbeats. Never call Streamlit in this thread."""
    def __init__(self,source,tracker,limit):
        self.source,self.tracker,self.limit=source,tracker,limit
        self.stop_event=Event()
        self.done=Event()
        self.heartbeat=time.monotonic()
        self.view=None
        self.result=None
        self.error=""
        self.reason=""
        self.thread=Thread(target=self.run,daemon=True)

    def run(self):
        cap=None
        try:
            cap,frame=open_source(self.source)
            is_file=isinstance(self.source,Path)
            fps=cap.get(cv.CAP_PROP_FPS) if is_file else 0
            if is_file and (not math.isfinite(fps) or fps<=0):
                raise RuntimeError("示範影片幀率無效。")
            start=time.monotonic()
            next_frame=0.0
            i=0
            while not self.stop_event.is_set():
                now=time.monotonic()
                if now-self.heartbeat>5:
                    self.reason="網頁停止更新，已關閉監控。"
                    break
                if now-start>=self.limit:
                    self.reason="已達設定的監控時限。"
                    break
                seconds=i/fps if is_file else now-start
                if seconds>=next_frame:
                    tr=self.tracker
                    preview=tr.step(prepare(frame),seconds)
                    self.view=(preview,tr.status,tr.alerts,tr.frames[-1],tr.last,tuple(tr.events[-5:]))
                    next_frame=seconds+0.095
                i+=1
                if is_file and self.stop_event.wait(max(0,start+i/fps-time.monotonic())):
                    break
                ok,frame=cap.read()
                if not ok:
                    if is_file:
                        self.reason="示範片段已播放完畢。"
                        break
                    raise RuntimeError("鏡頭訊號中斷，已停止監控。請確認連線。")
        except Exception as err:
            self.error=str(err)
        finally:
            try:
                if cap is not None:
                    cap.release()
                self.result=self.tracker.finish()
            except Exception as err:
                self.error=str(err)
            finally:
                self.done.set()


