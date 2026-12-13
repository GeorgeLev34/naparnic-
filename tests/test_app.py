import os, tempfile, unittest, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import app as A

GOOD = {"author": "Аня", "category": "Хакатон", "description": "Python и дизайн, ищу backend-разработчика, @anya"}
H = {"X-Admin-Token": "t"}

class T(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.NamedTemporaryFile(suffix=".db", delete=False); self.f.close()
        A.DB_PATH = self.f.name; A.ADMIN_TOKEN = "t"; A.TG_TOKEN = "x"; A.TG_CHAT = "1"
        self.sent = []; A.send_telegram = lambda text: (self.sent.append(text), str(len(self.sent)))[1]
        self.c = A.app.test_client()
    def tearDown(self): os.unlink(self.f.name)

    def test_create_ok_and_telegram_once(self):
        r = self.c.post("/api/requests", json={**GOOD, "idem_key": "k1"})
        self.assertEqual(r.status_code, 201); self.assertEqual(r.json["number"], "Н-0001")
        self.assertEqual(len(self.sent), 1); self.assertIn("Н-0001", self.sent[0])

    def test_repeat_same_action_no_duplicate(self):
        self.c.post("/api/requests", json={**GOOD, "idem_key": "k1"})
        r = self.c.post("/api/requests", json={**GOOD, "idem_key": "k1"})
        self.assertTrue(r.json["duplicate"]); self.assertEqual(r.json["number"], "Н-0001")
        self.assertEqual(len(self.sent), 1)  # второе сообщение не ушло

    def test_empty_and_invalid_input(self):
        r = self.c.post("/api/requests", json={"author": "", "category": "x", "description": "коротко"})
        self.assertEqual(r.status_code, 400); self.assertEqual(set(r.json["errors"]), {"author", "category", "description"})

    def test_telegram_failure_keeps_request_and_retry_works(self):
        def boom(text): raise RuntimeError("network down")
        A.send_telegram = boom
        r = self.c.post("/api/requests", json={**GOOD, "idem_key": "k2"})
        self.assertEqual(r.status_code, 201); self.assertEqual(r.json["notification"], "failed")
        A.send_telegram = lambda text: (self.sent.append(text), "77")[1]
        r = self.c.post(f"/api/notifications/{r.json['number']}/retry", headers=H)
        self.assertEqual(r.json["status"], "sent"); self.assertEqual(len(self.sent), 1)

    def test_no_config_is_reported_honestly(self):
        A.TG_TOKEN = ""
        r = self.c.post("/api/requests", json={**GOOD, "idem_key": "k3"})
        self.assertEqual(r.json["notification"], "skipped_no_config")

    def test_access_control(self):
        for url in ("/queue", "/metrics", "/api/metrics"):
            self.assertEqual(self.c.get(url).status_code, 403)
        self.assertEqual(self.c.get("/queue?token=t").status_code, 200)
        self.assertEqual(self.c.post("/api/requests/Н-0001/status", json={"status": "done"}).status_code, 403)

    def test_metrics_exclude_demo_and_match_raw(self):
        self.c.post("/api/requests", json={**GOOD, "idem_key": "a"})
        self.c.post("/api/requests", json={**GOOD, "idem_key": "b"})
        self.c.post("/api/requests", json={**GOOD, "idem_key": "c", "is_demo": "1"})
        self.c.post("/api/requests/Н-0001/status", json={"status": "in_progress"}, headers=H)
        self.c.post("/api/requests/Н-0001/status", json={"status": "done"}, headers=H)
        m = self.c.get("/api/metrics", headers=H).json
        self.assertEqual(m["requests_total"], 2); self.assertEqual(m["demo_records_excluded"], 1)
        self.assertEqual(m["done_share_pct"], 50.0); self.assertEqual(m["notification_success_pct"], 100.0)

    def test_persistence_after_reopen(self):
        self.c.post("/api/requests", json={**GOOD, "idem_key": "p"})
        c2 = A.app.test_client()   # «повторное открытие»
        self.assertEqual(c2.get("/api/requests/Н-0001").json["status"], "new")

if __name__ == "__main__": unittest.main(verbosity=2)
