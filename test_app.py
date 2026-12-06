import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import make_server

class AppTests(unittest.TestCase):
    def setUp(self):
        self.server,self.console=make_server(port=0)
        self.worker=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.03},daemon=True)
        self.worker.start()
        self.base=f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.worker.join()
        self.server.server_close()
        self.console.db.close()

    def get(self,path):
        with urlopen(self.base+path,timeout=3) as response:
            return response.read()

    def post(self,action):
        req=Request(self.base+"/api/batches",data=json.dumps({"action":action}).encode(),
                    headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=3) as response:
            return json.load(response)

    def test_frontend_and_assets(self):
        self.assertIn(b"Pipeline overview",self.get("/"))
        self.assertIn(b"/api/dashboard",self.get("/dashboard.js"))
        self.assertIn(b"@media",self.get("/style.css"))
        self.assertEqual(json.loads(self.get("/api/health")),{"status":"ok"})

    def test_replay_is_idempotent_through_http(self):
        before=json.loads(self.get("/api/dashboard"))
        after=self.post("replay")
        self.assertEqual(before["metrics"],after["metrics"])
        self.assertEqual(after["runs"][0]["inserted"],0)
        self.assertGreater(after["runs"][0]["duplicate"],0)
        self.assertEqual(after["metrics"]["events"],7)
        self.assertEqual(after["metrics"]["quarantined_distinct"],3)

    def test_reset_then_incremental_load(self):
        self.assertEqual(self.post("reset")["metrics"]["events"],0)
        first=self.post("seed")
        second=self.post("increment")
        self.assertGreater(second["metrics"]["events"],first["metrics"]["events"])
        self.assertEqual(second["runs"][0]["late"],1)
        self.assertEqual(second["metrics"]["events"],7)

    def test_filter_export_and_errors(self):
        snapshot=json.loads(self.get("/api/dashboard?stage=won"))
        self.assertTrue(snapshot["deals"])
        self.assertTrue(all(d["stage"]=="won" for d in snapshot["deals"]))
        self.assertIn(b",won,",self.get("/api/export?stage=won"))
        with self.assertRaises(HTTPError) as ctx:
            self.get("/api/dashboard?stage=invented")
        self.assertEqual(ctx.exception.code,400)
        with self.assertRaises(HTTPError) as ctx:
            self.post("unknown")
        self.assertEqual(ctx.exception.code,400)

if __name__=="__main__":
    unittest.main()
