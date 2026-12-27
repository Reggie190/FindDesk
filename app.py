"""在專案資料夾執行 python -m streamlit run app.py。"""
import hashlib
import tempfile
from pathlib import Path

import streamlit as st
import database
import ui_camera
from ui_search import search_records, choose_target
import mcp_client
from queries import lookup, BEFORE, TOOLS
from skill_loader import load_skills
from assistant_tools import answer, MODEL, test_model
from vision import SAMPLE_WAIT, SAMPLE_THRESHOLD, analyze_sample, SAMPLES, CASES, first_frame, clock, analyze, archive, bottle_detector

st.set_page_config(page_title="智慧尋物室",page_icon="🔎",layout="wide")
st.markdown("""<style>
.block-container{max-width:1260px;padding-top:3.5rem;padding-bottom:3rem}
h1,h2,h3{letter-spacing:.01em!important}
[data-testid=stMetricValue]{font-weight:600;color:#10675b;font-size:1.5rem}
[data-testid=stImage] img,video{border-radius:11px}
.strap{font-size:.78rem;letter-spacing:.18em;font-weight:700;color:#077264}
</style>""",unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def sample_data(case, wait, threshold, file_version):
    # 檔案異動後重新分析，避免沿用舊的關鍵影格。
    return analyze_sample(case, wait, threshold)


ui_camera.before_sidebar()
with st.sidebar:
    st.header("影像與紀錄")
    choice = st.radio("來源",["內建範例","上傳影片","攝影機","已存紀錄"],horizontal=True,key="source_choice")
    camera=choice=="攝影機"
    reselect=False
    yolo=False
    saved = choice=="已存紀錄"
    custom = choice=="上傳影片"
    if saved:
        options = {r["id"]:f"{r['created'][:19].replace('T',' ')} · {r['source']} · {r['object']} · {r['id'][:6]}"
                   for r in database.recent()}
        if not options:
            st.info("尚無紀錄，請先選擇內建範例或上傳影片。")
            st.stop()
        run = st.selectbox("選擇分析紀錄", list(options), format_func=options.get,key="saved_run")
    elif custom:
        st.caption("按下分析後會在本機保留檔名、偵測紀錄和關鍵影格。原始上傳影片只暫存於工作階段。")
        upload = st.file_uploader("選擇一段短片",type=["mp4","mov","avi"])
        method = st.selectbox("偵測方式",["首幀框選","YOLO 水瓶（選配）"])
        yolo = method.startswith("YOLO")
        label="水瓶" if yolo else ""
    elif camera:
        st.caption("固定鏡頭追蹤一件物品，完成後可到已存紀錄查詢。")
    else:
        yolo=False
        case=st.selectbox("選擇情境",list(CASES))
        filename,label,roi=CASES[case]
        st.caption(f"CAVIAR 真人實拍 · 已框選{label}。切換情境即可重新分析。")
        st.caption("建議使用相似度 0.90、等待 2 秒。")
        reselect=st.checkbox("重新指定範例中的物品")
    if not saved:
        wait=st.slider("持續未偵測多久才提醒（秒）",0.5,10.0,5.0 if custom else SAMPLE_WAIT,0.5)
        threshold=st.slider("信心門檻" if yolo else "樣板相似度門檻",0.10,0.99,
                        (0.35 if yolo else 0.75) if custom or (camera and not st.session_state.get("stream_demo")) else SAMPLE_THRESHOLD,0.01)
    st.divider()
    st.header("查詢設定")
    use_agent=st.toggle("使用本機 AI Agent",value=False)
    if use_agent:
        st.caption(f"本機 Ollama · {MODEL}，查詢只傳問題、名稱與技能。影像定位須另按找物品。")
        if st.button("測試 Gemma 工具呼叫"):
            with st.spinner("正在測試模型，首次載入可能需要一些時間…"):
                ok, message = test_model()
            if ok:
                st.success(message)
            else:
                st.warning(message)
    else:
        st.caption(f"目前使用規則查詢。開啟後使用本機 Ollama 的 {MODEL}。")
    with st.expander("已載入的 Skills"):
        for skill in load_skills().values():
            st.markdown("**"+skill["title"]+"**")
            st.caption(skill["description"])
    st.caption("未偵測可能源於遮擋、光線或辨識失敗，無法單憑結果判定遺失。")

st.markdown('<div class="strap">FINDDESK　 /　 物品回溯　＋　MCP</div>',unsafe_allow_html=True)
st.title("智慧尋物室")
question=search_records()
if st.session_state.get("found_records"):
    st.markdown('<div class="strap">目前工作區　／　'+choice+'</div>',unsafe_allow_html=True)
if camera:
    ui_camera.configure(question,wait,threshold)
    st.stop()
if saved:
    try:
        data = database.load(run, full=True)
    except (OSError, LookupError, ValueError) as ex:
        st.error(f"無法開啟這筆紀錄。請確認 database 和 evidence 資料夾完整。{ex}")
        st.stop()
    label = data["object"]
    config = ("saved",run)
    video = None
    if data.get("sample") in {c[0] for c in CASES.values()}:
        file = SAMPLES / data["sample"]
        if file.is_file():
            raw = file.read_bytes()
            if hashlib.sha256(raw).hexdigest()==data["video_sha256"]:
                video=raw
    st.caption(f"已存紀錄 · {data['source']} · 等待 {data['wait']:g} 秒 · 門檻 {data['threshold']:.2f}")
elif custom:
    if upload is None:
        st.info("請從側欄上傳影片。建議使用 10–60 秒、固定幀率的 H.264 MP4。")
        st.stop()
    raw=upload.getvalue()
    digest=hashlib.sha256(raw).hexdigest()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/("input"+Path(upload.name).suffix.lower())
        path.write_bytes(raw)
        try:
            first=first_frame(path)
        except Exception as ex:
            st.error(str(ex))
            st.stop()
        h,w=first.shape[:2]
        if min(w,h)<20:
            st.error("影片尺寸過小。")
            st.stop()
        if yolo:
            roi=None
            st.info("選用 YOLOv8n。在每幀保留分數最高的一個瓶子，請使用只有一個瓶子的影片。首次使用須連網下載模型。")
        else:
            with st.expander("框選首幀中的物品",expanded=digest!=st.session_state.get("done")):
                label,roi=choose_target(first,"upload_"+digest,question)
        config=(digest,roi,wait,threshold,method,label)
        if st.button("開始分析影片",type="primary"):
            if not yolo and (not label or min(roi[2:])<8):
                st.error("請先確認物品名稱及黃色框範圍。")
                st.stop()
            bar=st.progress(0,text="逐幀分析中")
            try:
                result=analyze(path,roi,wait,threshold,bar.progress,bottle_detector() if yolo else None)
                result["object"]=label
                st.session_state.update(digest_config=config,analysis=result,done=digest,response=None)
            except Exception as ex:
                st.error(f"分析未完成。{ex}")
                st.stop()
            finally:
                bar.empty()
        if st.session_state.get("digest_config")!=config:
            st.info("確認設定後按「開始分析影片」。")
            st.stop()
        data=st.session_state.analysis
    video=raw
else:
    path = SAMPLES / filename
    if reselect:
        try:
            first=first_frame(path)
        except Exception as exc:
            st.error(str(exc))
            st.stop()
        label,roi=choose_target(first,"sample_"+filename,question,label,roi)
        config=("manual_sample",filename,roi,label,wait,threshold)
        if st.button("分析指定物品",type="primary"):
            if not yolo and (not label or min(roi[2:])<8):
                st.error("請先確認物品名稱及黃色框範圍。")
                st.stop()
            try:
                with st.spinner("重新分析指定物品…"):
                    selected=analyze(path,roi,wait,threshold)
                    selected.update(object=label,sample=filename,dataset="CAVIAR",manual_roi=True)
                    st.session_state.reselected=(config,selected)
            except Exception as exc:
                st.error(str(exc))
                st.stop()
        if st.session_state.get("reselected",(None,))[0]!=config:
            st.info("請核對黃色框和名稱，再按「分析指定物品」。")
            st.stop()
        data=st.session_state.reselected[1]
    try:
        info = path.stat()
        if not reselect:
            config = (case, wait, threshold, (info.st_size, info.st_mtime_ns, roi))
            with st.spinner(f"正在分析 {filename}…"):
                data = sample_data(*config)
        video = path.read_bytes()
    except (OSError, ValueError, RuntimeError) as exc:
        st.error(f"無法讀取 CAVIAR 範例 {filename}。請完整解壓縮專案，確認 samples 和 app.py 在同一層。")
        st.caption(str(exc))
        st.stop()
    st.caption(f"[CAVIAR 實拍資料集](https://homepages.inf.ed.ac.uk/rbf/CAVIARDATA1/) · {filename} · CC BY-SA · 已裁切及放大，時間從片段起點計算。")

if not saved:
    source = upload.name if custom else filename
    snapshot = (config,source)
    if st.session_state.get("snapshot") != snapshot:
        try:
            st.session_state.run_id = database.save(data, source, video)
        except Exception as ex:
            st.error(f"無法儲存分析結果。請確認專案資料夾可以寫入。{ex}")
            st.stop()
        st.session_state.snapshot = snapshot
    run = st.session_state.run_id

with st.sidebar:
    st.divider()
    st.caption(f"SQLite 已儲存 · 紀錄 {run[:10]}")
    if st.button("測試 MCP 連線",width="stretch"):
        try:
            with st.spinner("正在啟動本機 MCP 服務…"):
                probe = mcp_client.execute(run, [("get_last_seen","whole_video")])
            st.success(f"stdio 已連線，發現 {len(TOOLS)} 個工具。已查詢{probe[0]['object']}位置。")
            st.code("\n".join(TOOLS), language=None)
        except Exception as ex:
            st.error(f"MCP 無法連線。請重新安裝 requirements.txt 並確認 mcp_server.py 存在。{ex}")

context=(config,run,use_agent)
if st.session_state.get("context")!=context:
    st.session_state.update(context=context,response=None)
last=data["last"]
rate_kind="取樣速率" if data.get("live") else "來源影片"
st.caption(f"{label}　／　{data['method']}　／　{data['count']} 幀　／　{data['fps']:.2f} FPS（{rate_kind}）")
stats=st.columns(4)
for col,name,val in zip(stats,["片尾狀態","整段最後可見","最後位置","持續未偵測提醒"],
    [data["status"],clock(last["time"] if last else None),last["zone"] if last else "—",f"{data['alerts']} 次"]):
    col.metric(name,val)

left,right=st.columns([1.1,1],gap="large")
with left:
    st.subheader("攝影機關鍵影格" if data.get("live") else "影片回放")
    if video is not None:
        st.video(video,muted=True)
    else:
        st.info("攝影機僅保存關鍵影格及時間軸。" if data.get("live") else "此紀錄保留關鍵影格及時間軸。若要重新播放，請開啟原影片。")
    st.caption("時間採影片時間軸，位置依畫面寬度分為左、中、右三區。")
    if data["alerts"]:
        t,zone,img=lookup(data,BEFORE)
        st.markdown(f"**最近一次消失前**　{clock(t)}　·　{zone}")
        st.image(data["pictures"][img],width="stretch")
    elif last:
        st.markdown("**最後可見畫面**")
        st.image(data["pictures"]["last.jpg"],width="stretch")
with right:
    st.subheader("查詢這筆紀錄")
    st.text("目前物品　"+label)
    st.caption("Gemma 4 選擇技能 · MCP 查詢" if use_agent else "規則選擇技能 · MCP 查詢")
    clicked=None
    for question in [f"{label}最後在哪裡？","給我消失前的畫面","列出完整移動紀錄","產生事件調查報告"]:
        if st.button(question,width="stretch"):
            clicked=question
    with st.form("ask",border=False):
        typed=st.text_input("或輸入問題",max_chars=220,placeholder="例如：物品消失前最後在哪裡？")
        submitted=st.form_submit_button("查詢",type="primary")
    if submitted and not typed.strip():
        st.info("請輸入問題。")
    q=clicked or (typed.strip() if submitted else "")
    pending=st.session_state.pop("pending_question",None)
    if not q and pending and pending[0]==run and pending[1]:
        q=pending[1]
    if q:
        st.session_state.response = None
        with st.spinner("正在選擇技能並查詢本機紀錄…"):
            try:
                st.session_state.response=(q,answer(run,data,q,use_agent))
            except Exception as ex:
                st.error(f"查詢失敗，請檢查紀錄與影格是否完整。{ex}")
    if st.session_state.response:
        asked,res=st.session_state.response
        with st.container(border=True):
            st.caption(" · ".join(filter(None,[res["mode"],res["skill"],res["transport"]])))
            st.text(asked)
            if res["warning"]:
                st.warning(res["warning"])
            if res["text"]:
                st.text(res["text"])
            if res["report"]:
                st.text(res["report"])
                st.download_button("下載調查報告",res["report"].encode("utf-8-sig"),
                                   file_name=f"FindDesk-{run[:10]}.txt",mime="text/plain")
            if res["history"]:
                st.text("\n".join(res["history"][:40]))
                if len(res["history"])>40:
                    st.caption("此處僅呈現前 40 筆，完整內容請下載 CSV。")
            if res["image"]:
                st.image(res["jpeg"],width="stretch")
            if res["tools"]:
                st.caption("實際調用的工具")
                st.code("\n".join(res["tools"]),language=None)
    elif not custom:
        if data["alerts"]:
            st.info("按「給我消失前的畫面」，再對照下方事件時間軸，查看最後偵測與發出提醒的時間差。")
        else:
            st.info("這段影片沒有觸發提醒。按「列出完整移動紀錄」檢查是否有短暫中斷。")

st.divider()
st.subheader("事件時間軸")
if data["events"]:
    st.dataframe([{"影片時間":clock(e["time"]),"事件":e["event"],"所在區域":e["zone"],
                   "截至當時最後可見":clock(e["last_time"]),"可見位置":e["last_zone"]} for e in data["events"]],
                 hide_index=True,width="stretch")
else:
    st.info("沒有找到目標，請確認影片內容或調整門檻。")
st.download_button("下載事件表、逐幀資料與關鍵影格",archive(data),file_name="FindDesk-results.zip",mime="application/zip")
st.caption("本機保存分析紀錄與關鍵影格，重新開啟後可選「已存紀錄」。調查報告可在查詢區單獨下載。")
