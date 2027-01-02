import http.client
import json
import socket
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import monitor


def report(variant="before", run="1", events=(), ram=204800):
    return {"variant": variant, "run": run, "ramKb": ram, "events": list(events)}


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "x" / "board.json"
        self.board = monitor.Board(self.path, clock=lambda: self.now)

    def test_switching_apps_keeps_the_other_ones_numbers(self):
        self.board.report(report(events=[{"id": "1-0", "part": "ocr", "wallMs": 7000}]))
        self.now += 10
        self.board.report(report("after", "2"))
        apps = self.board.state()["apps"]
        self.assertFalse(apps["before"]["live"])
        self.assertTrue(apps["after"]["live"])
        self.assertEqual(apps["before"]["events"]["ocr"][0]["wallMs"], 7000)
        again = monitor.Board(self.path)
        self.assertEqual(again.apps["before"]["events"]["ocr"][0]["wallMs"], 7000)

    def test_resent_event_counts_once_and_new_run_clears_the_chart(self):
        event = {"id": "1-0", "part": "voice"}
        self.board.report(report(events=[event]))
        self.board.report(report(events=[event]))
        app = self.board.apps["before"]
        self.assertEqual((len(app["events"]["voice"]), len(app["ram"])), (1, 2))
        self.board.report(report(run="2"))
        self.assertEqual((len(app["events"]["voice"]), len(app["ram"])), (1, 1))
        self.board.reset()
        self.assertEqual(self.board.apps["before"]["events"]["voice"], [])

    def test_trace_numbers_survive_eviction_and_restart(self):
        for i in range(monitor.KEEP + 1):
            self.board.report(report(events=[{"id": i, "part": "ocr", "wallMs": i}]))
        board = monitor.Board(self.path)
        board.report(report(events=[{"id": "v", "part": "voice"}]))
        events = board.apps["before"]["events"]
        self.assertEqual([e["number"] for e in events["ocr"]], list(range(2, monitor.KEEP + 2)))
        self.assertEqual(events["voice"][0]["number"], 1)
        board.reset()
        board.report(report(events=[{"id": "new", "part": "ocr"}]))
        self.assertEqual(board.apps["before"]["events"]["ocr"][0]["number"], 1)

    def test_ram_peak_outlives_the_chart_and_restarts_with_the_app(self):
        self.board.report(report(events=[{"id": "1-0", "part": "ocr", "peakRamKb": 500000}]))
        for _ in range(monitor.RAM_POINTS + 5):
            self.board.report(report(ram=100000))
        app = self.board.state()["apps"]["before"]
        self.assertEqual(max(kb for _, kb in app["ram"]), 100000)
        self.assertEqual(app["ram_peak"], 500000)
        self.board.report(report(run="2", ram=90000))
        self.assertEqual(self.board.apps["before"]["ram_peak"], 90000)

    def test_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), monitor.handler(self.board))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def call(method, path, body=None, kind="application/json"):
            c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            c.request(method, path, body, {"Content-Type": kind})
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, data
        good = json.dumps(report())
        self.assertEqual(call("POST", "/report", good)[0], 200)
        # The phone app (Dart HttpClient) sends the body in chunks, without a length.
        self.assertEqual(call("POST", "/report", iter([good[:20].encode(), good[20:].encode()]))[0], 200)
        with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as s:
            s.sendall(b"POST /report HTTP/1.1\r\nContent-Type: application/json\r\n"
                      b"Transfer-Encoding: chunked\r\n\r\n" + f"{monitor.MAX_BODY + 1:x}\r\n".encode())
            self.assertIn(b" 400 ", s.recv(100))
        self.assertEqual(call("POST", "/report", good, "text/plain")[0], 400)
        for bad in ("{", "[]", '{"variant":"x"}', '{"variant":"after","events":[{"part":"zzz","id":1}]}'):
            self.assertEqual(call("POST", "/report", bad)[0], 400, bad)
        self.assertEqual(json.loads(call("GET", "/state")[1])["apps"]["before"]["ram"][0][1], 204800)
        self.assertIn("Trước tối ưu", call("GET", "/")[1].decode())
        self.assertEqual(call("GET", "/font/400")[0], 200)
        self.assertEqual(call("GET", "/../monitor.py")[0], 404)


if __name__ == "__main__":
    unittest.main()
