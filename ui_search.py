"""Shared controls for searching saved runs and picking a target on a reference frame."""
import base64
import streamlit as st
import mcp_client
import queries
import finddesk_query
from skill_loader import BEFORE_WORDS
from vision import clock, jpeg


def open_record(run, question=""):
    # Applied before constructing sidebar widgets on the next full rerun.
    st.session_state.pending_open=(run,question)
    st.session_state.pop("found_records",None)


def search_records():
    s=st.session_state
    with st.container(border=True):
        c1,c2=st.columns([3.3,1],vertical_alignment="bottom")
        question=c1.text_input("想找什麼物品？",key="item_question",max_chars=160,
            placeholder="例如「黑色背包最後在哪裡？」或「幫我找藍色水瓶」")
        submit=c2.button("搜尋已存紀錄",width="stretch",type="primary")
        st.caption("查詢所有已分析的物品名稱、別稱與顏色。找新目標時，選擇上傳影片、攝影機或勾選「重新指定範例中的物品」，再按下方的 Gemma 4 按鈕。")
        if s.get("found_records") and s.found_records[0]!=question:
            s.pop("found_records",None)
        if submit:
            if not question.strip():
                st.info("請先輸入物品名稱或描述。")
            else:
                with st.spinner("搜尋已存的影片與攝影機紀錄…"):
                    try:
                        result=mcp_client.execute(None,[("search_objects",question)])[0]
                        mode="MCP · stdio"
                    except Exception:
                        result=queries.search_objects(question)
                        mode="直接讀取 SQLite"
                s.found_records=(question,result,mode)
                s.query_revision=s.get("query_revision",0)+1
        if s.get("found_records"):
            q,result,mode=s.found_records
            if mode!="MCP · stdio":
                st.warning("MCP 未能完成搜尋，已改用本機 SQLite。可在側欄測試連線。")
            matches=result["matches"]
            st.caption(f"{mode}　·　search_objects　·　{len(matches)} 筆候選紀錄")
            if not matches:
                st.info(result["note"])
            else:
                selected=matches[0] if len(matches)==1 else None
                if len(matches)>1:
                    options={r["id"]:r for r in matches}
                    def describe(key):
                        r=options[key]
                        return f"{r['search_label']}　·　{r['source']}　·　{r['created'][:19].replace('T',' ')}　·　{key[:6]}"
                    key=st.selectbox("有多筆符合的紀錄，請選擇一筆",list(options),index=None,
                                     format_func=describe,placeholder="依來源和分析日期選擇",
                                     key="chosen_match_"+str(s.query_revision))
                    if key:
                        selected=options[key]
                if selected:
                    preview(selected,q)
            st.button("收起搜尋結果",on_click=lambda:s.pop("found_records",None))
    return question


def preview(row,question):
    """Show recording-specific evidence only after selection. Never let the model choose the ID."""
    run=row["id"]
    scope=queries.BEFORE if any(w in question for w in BEFORE_WORDS) else queries.LATEST
    # Read only a single image locally for preview. The full record uses normal skill + MCP routing.
    try:
        result=queries.read_tool(run,"get_last_image",scope)
    except (OSError,ValueError,LookupError):
        st.warning("找不到這筆紀錄的關鍵影格。請確認 evidence 資料夾完整。")
        return
    a,b=st.columns([1,1.6],vertical_alignment="center")
    if result["found"]:
        a.image(base64.b64decode(result["jpeg"]),width="stretch")
        when="提醒前最後一次" if scope==queries.BEFORE else "最後一次"
        b.text(f"{when}比對到「{row['search_label']}」是在 {clock(result['time'])}，位於畫面{result['zone']}。")
    else:
        b.info("沒有對應的提醒前影格。" if scope==queries.BEFORE else "曾設定此目標，但該段沒有成功比對的影格。")
    b.text(f"{row['source']}  ·  {row['created'][:19].replace('T',' ')}")
    b.caption("時間由這段影像開始計算。請核對候選物品，無法依此推斷現在位置或持有人。")
    b.button("開啟這筆紀錄並查詢",on_click=open_record,args=(run,question),width="stretch")


def choose_target(frame,token,question,initial="",default_roi=None):
    """Return the user-confirmable label and pixel ROI for the exact image being displayed."""
    s=st.session_state
    h,w=frame.shape[:2]
    st.caption("按下找物品才會將上方描述與這張參考圖送到本機 Ollama。也可以直接手動框選。")
    if st.button("用 Gemma 4 在畫面找物品",disabled=not question.strip(),key="locate_"+token):
        s.proposal_revision=s.get("proposal_revision",0)+1
        s.proposals=None
        try:
            with st.spinner("Gemma 4 尋找候選物品中…"):
                items=finddesk_query.locate(question,frame)
            if items:
                s.proposals=(token,question,items)
            else:
                st.warning("沒有符合描述的候選框。可調整描述或直接手動框選。")
        except Exception as exc:
            st.warning(str(exc))
    suggested=s.get("proposals")
    box=default_roi or (w//4,h//4,w//4,h//2)
    x0,y0,bw,bh=box
    right,bottom=x0+bw,y0+bh
    key=token+"_manual"
    if suggested and suggested[:2]==(token,question):
        items=suggested[2]
        idx=st.selectbox("選擇候選物品",list(range(len(items)))+[-1],index=0 if len(items)==1 else None,
                placeholder="請核對候選框，或改為手動框選",
                format_func=lambda i:"手動框選" if i<0 else f"{i+1} · {items[i][0]}",
                key="candidate_"+str(s.proposal_revision))
        if idx is None:
            st.image(jpeg(frame),width="stretch")
            st.stop()
        if idx>=0:
            initial,(x0,y0,right,bottom)=items[idx]
            key=token+"_"+str(s.proposal_revision)+"_"+str(idx)
            st.info("以下是模型建議的名稱與位置。開始前請核對並修正。")
    a,b=st.columns([1.4,1])
    with b:
        label=st.text_input("物品名稱",initial,max_chars=30,key="name_"+key,placeholder="例如：藍色水瓶").strip()
        x,r=st.slider("水平範圍（像素）",0,w,(x0,right),key="x"+key)
        y,z=st.slider("垂直範圍（像素）",0,h,(y0,bottom),key="y"+key)
        roi=(x,y,r-x,z-y)
        st.caption("黃框請貼近物品輪廓。名稱建議包含顏色，日後可用它搜尋。")
    a.image(jpeg(frame,roi),width="stretch")
    if not label or min(r-x,z-y)<8:
        st.info("請填寫物品名稱，並選取至少 8 × 8 像素的物品範圍。")
    return label,roi
