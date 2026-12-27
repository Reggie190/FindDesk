"""Camera lifecycle. Only the UI thread uses Streamlit or persists an analysis."""
from datetime import datetime
import time
import streamlit as st
import database
from finddesk_live import Monitor, SAMPLE, Tracker, snapshot
from ui_search import choose_target, open_record
from vision import archive


def configure(question,wait,threshold):
    s=st.session_state
    demo=st.sidebar.checkbox("以 CAVIAR 模擬鏡頭",key="stream_demo")
    source=SAMPLE if demo else st.sidebar.selectbox("攝影機編號",range(6))
    limit=30 if demo else st.sidebar.selectbox("單次監控上限（秒）",[30,60,120,300],index=1)
    st.subheader("攝影機監控")
    st.caption("使用執行 Python 的電腦鏡頭。按擷取時拍攝一張參考圖，按開始監控後才會持續讀取。停止後自動儲存物品名稱、事件及關鍵影格，不錄音、不保存整段影片。")
    if s.get("capture_source")!=str(source):
        s.capture_source=str(source)
        s.capture_frame=None
    if st.button("擷取示範首幀" if demo else "擷取攝影機畫面"):
        s.capture_frame=None
        try:
            with st.spinner("正在擷取參考畫面…"):
                s.capture_frame=snapshot(source)
                s.capture_version=s.get("capture_version",0)+1
        except Exception as exc:
            st.error(str(exc))
    if s.get("capture_frame") is None:
        st.info("沒有實體鏡頭時，可勾選側欄的「以 CAVIAR 模擬鏡頭」。")
        return
    frame=s.capture_frame
    label,roi=choose_target(frame,"live_"+str(s.capture_version),question,
                           "黑色包包" if demo else "",(260,75,74,56) if demo else None)
    if st.button("開始監控",type="primary",disabled=not label or min(roi[2:])<8):
        try:
            tracker=Tracker(frame,roi,label,wait,threshold)
            name="CAVIAR_Pickup 模擬串流" if demo else f"攝影機 {source}"
            s.stream_name=name+" · "+datetime.now().strftime("%Y-%m-%d %H-%M-%S")
            s.live_job=Monitor(source,tracker,limit)
            s.live_job.thread.start()
            s.pop("capture_frame",None)
            st.rerun()
        except Exception as exc:
            s.live_job=None
            st.error(str(exc))


@st.fragment(run_every=0.25)
def monitor():
    s=st.session_state
    job=s.get("live_job")
    if not job:
        return
    job.heartbeat=time.monotonic()
    if job.done.is_set():
        s.live_job=None
        s.live_result=job.result
        s.live_notice=job.error or job.reason or "已停止監控。"
        st.rerun(scope="app")
    a,b=st.columns([2,1])
    if b.button("停止監控",type="primary",width="stretch"):
        job.stop_event.set()
    if job.stop_event.is_set():
        b.caption("正在釋放鏡頭…")
    status=job.view
    if not status:
        a.info("正在啟動影像來源…")
        return
    img,phase,alerts,row,last,events=status
    a.image(img,width="stretch")
    a.caption(f"{s.stream_name} · {job.tracker.label} · {row['seconds']:.1f} / {job.limit} 秒")
    if phase=="持續未偵測":
        b.error("持續未偵測，請確認物品或遮擋情況。")
    elif phase=="畫面中可見":
        b.success(f"偵測到目標 · {row['zone']}")
    else:
        b.warning(phase)
    b.metric("提醒次數",str(alerts))
    b.caption(f"相似度 {row['score']:.2f}　／　門檻 {job.tracker.threshold:.2f}")
    if last:
        b.caption(f"最後比對成功　{last['time']:.2f} 秒，畫面{last['zone']}")
    if events:
        b.dataframe([{"秒數":e["time"],"事件":e["event"]} for e in events],hide_index=True,width="stretch")


def before_sidebar():
    s=st.session_state
    if s.get("live_job") is not None:
        st.title("即時監控")
        st.caption("請保持本頁開啟，完成後按停止監控。遮擋也可能觸發提醒。")
        monitor()
        st.stop()
    if s.get("live_result"):
        try:
            run=database.save(s.live_result,s.stream_name,None)
        except Exception as exc:
            st.error(f"無法儲存攝影機紀錄，請先下載備份。{exc}")
            st.download_button("下載備份",archive(s.live_result),"FindDesk-live.zip")
            if st.button("重試儲存"):
                st.rerun()
            if st.button("放棄本段紀錄"):
                s.live_result=None
                st.rerun()
            st.stop()
        s.live_result=None
        open_record(run)
    notice=s.pop("live_notice",None)
    if notice:
        st.info(notice)
    if "pending_open" in s:
        run,question=s.pop("pending_open")
        s.source_choice="已存紀錄"
        s.saved_run=run
        s.pending_question=(run,question)
