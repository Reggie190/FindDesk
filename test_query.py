"""Run with python -m unittest test_query from this directory."""
import json
import unittest
from unittest.mock import patch
import finddesk_query as q
from finddesk_live import snapshot, SAMPLE

class FindDeskTest(unittest.TestCase):
    rows=[{"object":label} for label in ("黑色包包","藍色水瓶","紅色水瓶","水瓶","紀念徽章")]

    def test_query(self):
        cases=[("請問黑色背包最後在哪", [0]),("藍色的水壺在哪裡",[1]),
               ("我的水瓶不見了",[1,2,3]), ("我在找紀念徽章",[4]),
               ("黑色水瓶",[]), ("黑色滑板",[]),("帽子",[]), ("黑色安全帽",[]),
               ("不要找水瓶",[]),("水瓶跟包包",[]),("",[])]
        for question,indexes in cases:
            with self.subTest(question=question):
                hits,_=q.lookup(question,self.rows)
                self.assertEqual(hits,[self.rows[i] for i in indexes])

    def test_gemma_proposals(self):
        candidates={"items":[{"label":"紅色水瓶","box_2d":[200,100,500,300]},
                             {"label":"藍色水瓶","box_2d":[500,200,900,400]}]}
        self.assertEqual(q.parse_items(candidates,640,480),
                         [("紅色水瓶",(64,96,192,240)),("藍色水瓶",(128,240,256,432))])
        self.assertEqual(q.parse_items({"items":[]},640,480),[])
        for bad in [[1,2,3,4],[30,300,20,900],[-1,0,500,900],[1,2,3,1010],["x",3,20,60]]:
            with self.assertRaises(ValueError):
                q.parse_items({"items":[{"label":"物品","box_2d":bad}]},640,480)

    def test_local_request(self):
        frame=snapshot(SAMPLE)
        with patch.object(q,"HTTPConnection") as client:
            reply=client.return_value.getresponse.return_value
            reply.status=200
            reply.read.return_value=json.dumps({"message":{"content":json.dumps({"items":[
                {"label":"黑色背包","box_2d":[174,451,303,580]}]})}}).encode()
            self.assertEqual(q.locate("黑色包包",frame),[("黑色背包",(260,75,334,131))])
            client.assert_called_once_with("127.0.0.1",11434,timeout=120)
            body=json.loads(client.return_value.request.call_args.kwargs["body"])
            self.assertEqual(len(body["messages"][1]["images"]),1)
            self.assertEqual(body["model"],"gemma4:latest")
            client.return_value.request.side_effect=ConnectionRefusedError
            with self.assertRaises(RuntimeError):
                q.locate("黑色包包",frame)

    def test_camera_lifecycle(self):
        import time
        from finddesk_live import Tracker,Monitor
        frame=snapshot(SAMPLE)
        def job():
            return Monitor(0,Tracker(frame,(260,75,74,56),"背包",2,.9),30)
        with patch("finddesk_live.cv.VideoCapture") as cam:
            cap=cam.return_value
            cap.isOpened.return_value=True
            def read():
                time.sleep(.01)
                return True,frame
            cap.read.side_effect=read
            for mode in ("manual","expired","limit"):
                cap.reset_mock()
                j=job()
                if mode=="limit":
                    j.limit=.16
                j.thread.start()
                time.sleep(.1)
                if mode=="manual":
                    j.stop_event.set()
                if mode=="expired":
                    j.heartbeat-=10
                self.assertTrue(j.done.wait(3))
                self.assertFalse(j.error)
                cap.release.assert_called_once()

if __name__=="__main__":
    unittest.main()
