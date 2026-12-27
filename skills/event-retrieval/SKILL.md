---
name: event-retrieval
description: 取得關鍵影格或事件歷史，包含消失、重新出現、移動、截圖與警報時間。
metadata:
  title: 事件影像回溯
  tools: get_object_history,get_last_image
  keywords: 事件,歷史,移動,紀錄,記錄,時間軸,放回,回來,重新,幾次,消失,警報,遮擋,提醒,照片,畫面,影像,圖片,截圖,相片,回溯,影格,擷取,何時不見,什麼時候不見
---
先讀事件，再依需要調取影格。要求畫面時 include_image 設為 true。問到消失前的影格時使用 before_alert，其他情況使用 whole_video。
