"""Run with: python3 -m unittest discover -s tests"""

import importlib.machinery
import importlib.util
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

BIN = pathlib.Path(__file__).resolve().parent.parent / "bin"
sys.dont_write_bytecode = True


def load(name):
    path = str(BIN / name)
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


broker = load("omarchy-protonmail-broker")
recent = load("omarchy-protonmail-recent")

MARKUP = '<img src="https://example.invalid/t.png"><b>Mallory</b>'


class ProtonUrl(unittest.TestCase):
    def test_exact_hosts_and_subdomains(self):
        for url in ("https://mail.proton.me/u/0/inbox", "https://account.proton.me/login",
                    "https://PROTON.ME/", "https://mail.protonmail.com/"):
            self.assertTrue(broker.is_proton_url(url), url)

    def test_lookalikes_are_external(self):
        for url in ("https://evil-proton.me/", "https://proton.me.example.org/",
                    "https://example.org/?next=https://mail.proton.me",
                    "https://mail.proton.me@example.org/", "not a url", ""):
            self.assertFalse(broker.is_proton_url(url), url)


class FakeCdp:
    """Stands in for CdpPipe: a target list, and a record of what was asked."""

    def __init__(self, targets=()):
        self.targets = list(targets)
        self.closed = []
        self.close_fails = False
        self.on_event = None
        self.calls = []

    def call(self, method, params=None, **_):
        self.calls.append(method)
        if method == "Target.getTargets":
            return {"targetInfos": self.targets}
        if method == "Target.closeTarget":
            if self.close_fails:
                raise broker.CdpError("close failed")
            self.closed.append(params["targetId"])
        return {}

    def attach(self, target_id, deadline=None):
        return "session-" + target_id

    def detach(self, session_id):
        pass

    def click(self, opener, url, gesture=True):
        self.on_event({"method": "Page.windowOpen", "sessionId": "session-" + opener,
                       "params": {"url": url, "userGesture": gesture}})


def page(target_id, url, opener=None):
    target = {"type": "page", "targetId": target_id, "url": url}
    if opener:
        target["openerId"] = opener
    return target


MAIL = page("mail", "https://mail.proton.me/u/0/inbox")
LINK = "https://example.org/article"


class Forwarding(unittest.TestCase):
    """A link reaches the default browser only on a click the browser reports."""

    def setUp(self):
        self.now = 100.0
        self.opened = []
        self.cdp = FakeCdp([MAIL])
        self.forwarder = broker.Forwarder(self.cdp, opener=self.opened.append,
                                          clock=lambda: self.now)
        self.forwarder.sweep()  # the mail window is now watched
        self.log, broker.log = broker.log, lambda message: None

    def tearDown(self):
        broker.log = self.log

    def sweep(self, seconds=broker.SWEEP_INTERVAL):
        self.now += seconds
        self.forwarder.sweep()

    def test_a_clicked_link_is_opened_once_and_its_tab_closed(self):
        self.cdp.click("mail", LINK)
        self.cdp.targets.append(page("tab", "https://example.org/redirected", "mail"))
        self.sweep()
        self.sweep()
        self.assertEqual(self.opened, [LINK])
        self.assertEqual(self.cdp.closed, ["tab"])

    def test_the_click_event_may_arrive_after_the_tab(self):
        self.cdp.targets.append(page("tab", "", "mail"))
        self.sweep()
        self.assertEqual(self.opened, [])
        self.cdp.click("mail", LINK)
        self.sweep()
        self.assertEqual(self.opened, [LINK])

    def test_a_tab_without_a_click_is_left_alone(self):
        self.cdp.targets += [page("script", LINK, "mail"), page("extension", "https://example.net/")]
        self.cdp.click("mail", LINK, gesture=False)
        for _ in range(10):
            self.sweep()
        self.cdp.click("mail", LINK)  # a later click belongs to a later tab
        self.sweep()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.closed, [])

    def test_a_tab_that_will_not_close_is_never_opened_twice(self):
        self.cdp.close_fails = True
        self.cdp.click("mail", LINK)
        self.cdp.targets.append(page("tab", LINK, "mail"))
        for _ in range(20):
            self.sweep()
        self.assertEqual(self.opened, [LINK])
        self.assertEqual(self.cdp.calls.count("Target.closeTarget"), broker.CLOSE_ATTEMPTS)

    def test_launches_are_rate_limited(self):
        for n in range(broker.LAUNCH_LIMIT + 3):
            self.cdp.click("mail", "https://example.org/%d" % n)
            self.cdp.targets.append(page("tab%d" % n, "", "mail"))
        self.sweep()
        self.assertEqual(len(self.opened), broker.LAUNCH_LIMIT)
        self.assertEqual(len(self.cdp.closed), broker.LAUNCH_LIMIT)
        self.sweep(broker.LAUNCH_WINDOW + 1)
        self.assertEqual(len(self.opened), broker.LAUNCH_LIMIT)  # judged once

    def test_a_click_expires(self):
        self.cdp.click("mail", LINK)
        self.now += broker.GESTURE_TTL + 1
        self.cdp.targets.append(page("tab", LINK, "mail"))
        self.sweep()
        self.assertEqual(self.opened, [])

    def test_the_opener_must_be_on_a_proton_host(self):
        self.cdp.click("mail", LINK)
        self.cdp.targets[0] = page("mail", "https://sso.example.org/login")
        self.cdp.targets.append(page("tab", LINK, "mail"))
        self.sweep()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.closed, [])  # nor is the sign-in window touched

    def test_only_web_links_outside_proton_are_forwarded(self):
        for url in ("https://account.proton.me/", "file:///etc/passwd", "javascript:alert(1)",
                    "about:blank", "https:///nohost", "https://example.org/" + "a" * 5000, None, 7):
            self.cdp.click("mail", url)
        self.assertEqual(len(self.forwarder.grants), 0)

    def test_a_click_from_an_unwatched_session_is_ignored(self):
        self.cdp.on_event({"method": "Page.windowOpen", "sessionId": "someone-else",
                           "params": {"url": LINK, "userGesture": True}})
        self.cdp.on_event({"method": "Page.windowOpen", "params": "junk"})
        self.assertEqual(len(self.forwarder.grants), 0)


class Pipe(unittest.TestCase):
    """A browser that stops reading its pipe cannot hold the broker."""

    def setUp(self):
        self.cmd_r, self.cmd_w = os.pipe()
        self.rsp_r, self.rsp_w = os.pipe()
        self.cdp = broker.CdpPipe(self.cmd_w, self.rsp_r)
        self.filler = 0
        try:
            while True:
                self.filler += os.write(self.cmd_w, b"x" * 4096)
        except BlockingIOError:
            pass

    def tearDown(self):
        for fd in (self.cmd_r, self.cmd_w, self.rsp_r, self.rsp_w):
            os.close(fd)

    def read_messages(self):
        """Everything the 'browser' would read after the filler, by frame."""
        os.set_blocking(self.cmd_r, False)
        data = b""
        try:
            while True:
                data += os.read(self.cmd_r, 65536)
        except BlockingIOError:
            pass
        os.set_blocking(self.cmd_r, True)
        return data

    def test_a_full_pipe_times_out_instead_of_blocking(self):
        started = time.monotonic()
        with self.assertRaises(broker.CdpError):
            self.cdp.call("Target.getTargets", timeout=0.2)
        self.assertLess(time.monotonic() - started, 2)
        with self.assertRaises(broker.CdpError):
            self.cdp.call("Target.getTargets", deadline=time.monotonic() - 1)

    def test_a_message_cut_by_the_deadline_keeps_the_stream_framed(self):
        big = {"expression": "y" * 20000}
        with self.assertRaises(broker.CdpError):       # nothing fits: dropped whole
            self.cdp.call("first", big, timeout=0.1)
        self.assertEqual(self.cdp.tail, b"")
        os.read(self.cmd_r, 8192)                      # room for part of a message
        with self.assertRaises(broker.CdpError):
            self.cdp.call("second", big, timeout=0.1)
        self.assertNotEqual(self.cdp.tail, b"")
        stream = self.read_messages()                  # the browser catches up
        with self.assertRaises(broker.CdpError):       # sent, but nobody answers
            self.cdp.call("third", timeout=0.1)
        stream += self.read_messages()
        frames = stream[self.filler - 8192:].split(b"\0")
        self.assertEqual(frames.pop(), b"")
        self.assertEqual([json.loads(frame)["method"] for frame in frames], ["second", "third"])

    def test_events_reach_the_handler_and_stale_answers_are_skipped(self):
        self.read_messages()
        events = []
        self.cdp.on_event = events.append
        for message in ({"id": 99, "result": {"stale": True}}, {"method": "Page.windowOpen", "params": {}},
                        {"id": 1, "result": {"ok": True}}):
            os.write(self.rsp_w, json.dumps(message).encode() + b"\0")
        self.assertEqual(self.cdp.call("Target.getTargets", timeout=1), {"ok": True})
        self.assertEqual([event["method"] for event in events], ["Page.windowOpen"])

    def test_a_closed_pipe_is_final(self):
        self.read_messages()
        os.close(self.rsp_w)
        self.rsp_w = os.open(os.devnull, os.O_WRONLY)
        with self.assertRaises(broker.CdpClosed):
            self.cdp.call("Target.getTargets", timeout=1)


class Jobs(unittest.TestCase):
    """Requests nobody waits for are not run, and the queue cannot grow."""

    def request(self, jobs):
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        theirs.sendall(b'{"method": "recent"}\n')
        broker.serve_client(ours, jobs)
        return json.loads(theirs.recv(4096))

    def test_a_full_queue_answers_busy_without_queueing(self):
        jobs = broker.queue.Queue(1)
        jobs.put("occupied")
        self.assertEqual(self.request(jobs), {"error": "busy"})
        self.assertEqual(jobs.qsize(), 1)

    def test_a_request_that_times_out_is_cancelled(self):
        jobs = broker.queue.Queue(broker.MAX_PENDING_JOBS)
        original, broker.REQUEST_TIMEOUT = broker.REQUEST_TIMEOUT, 0.1
        try:
            self.assertEqual(self.request(jobs), {"error": "timeout"})
        finally:
            broker.REQUEST_TIMEOUT = original
        job = jobs.get_nowait()
        self.assertTrue(job.cancelled.is_set())
        cdp = FakeCdp([MAIL])
        broker.run_job(cdp, job)
        self.assertEqual(cdp.calls, [])
        self.assertTrue(job.result.empty())

    def test_an_expired_job_is_skipped_and_a_live_one_answered(self):
        cdp = FakeCdp()
        expired = broker.Job(b'{"method": "recent"}', time.monotonic() - 1)
        broker.run_job(cdp, expired)
        self.assertEqual(cdp.calls, [])
        live = broker.Job(b'{"method": "recent"}', time.monotonic() + 5)
        broker.run_job(cdp, live)
        self.assertEqual(live.result.get_nowait(), {"open": False, "loggedIn": False, "messages": []})

    def test_bad_requests_never_reach_the_browser(self):
        cdp = FakeCdp([MAIL])
        for request in (b"", b"not json", b"[1]", b'"text"', b'{"method": "evaluate"}'):
            self.assertIn("error", broker.handle_request(cdp, request))
        self.assertEqual(cdp.calls, [])

    def test_the_worker_stops_when_the_pipe_closes(self):
        class Closing(FakeCdp):
            def call(self, method, params=None, **_):
                if len(self.calls) >= 3:
                    raise broker.CdpClosed("gone")
                return super().call(method, params)

        jobs = broker.queue.Queue(broker.MAX_PENDING_JOBS)
        stop = threading.Event()
        log, broker.log = broker.log, lambda message: None
        try:
            thread = threading.Thread(target=broker.worker, args=(Closing(), jobs, stop), daemon=True)
            thread.start()
            thread.join(10)
        finally:
            broker.log = log
        self.assertTrue(stop.is_set())


class Rows(unittest.TestCase):
    def test_broker_rows_are_truncated(self):
        row = broker.parse_row({"sender": "s" * 500, "subject": "t" * 500, "time": "x" * 500, "unread": 1})
        self.assertEqual((len(row["sender"]), len(row["subject"]), len(row["time"])), (80, 160, 40))
        self.assertIs(row["unread"], True)

    def test_client_normalizes_to_the_exact_schema(self):
        reply = recent.normalize({
            "open": 1, "loggedIn": "yes", "surprise": "dropped",
            "messages": [{"sender": MARKUP, "subject": None, "time": 5, "unread": 0, "html": "<b>"}, "junk"]
                        + [{"sender": "x"}] * 100,
        })
        self.assertEqual(set(reply), {"open", "loggedIn", "messages"})
        self.assertLessEqual(len(reply["messages"]), recent.MAX_MESSAGES)
        self.assertEqual(reply["messages"][0],
                         {"sender": MARKUP, "subject": "", "time": "5", "unread": False})

    def test_client_rejects_non_objects(self):
        for value in (None, [], "text", 3):
            self.assertEqual(recent.normalize(value), recent.EMPTY)


class Client(unittest.TestCase):
    def run_client(self, env):
        return subprocess.run([sys.executable, "-B", str(BIN / "omarchy-protonmail-recent"), "--limit", "3"],
                              capture_output=True, text=True, timeout=30, env=env)

    def test_refuses_without_a_runtime_dir(self):
        env = {k: v for k, v in os.environ.items() if k != "XDG_RUNTIME_DIR"}
        result = self.run_client(env)
        self.assertEqual(result.returncode, 1)
        self.assertIn("XDG_RUNTIME_DIR is not set", result.stderr)

    def test_no_broker_is_an_empty_answer(self):
        with tempfile.TemporaryDirectory() as runtime:
            os.chmod(runtime, 0o700)
            result = self.run_client(dict(os.environ, XDG_RUNTIME_DIR=runtime))
        self.assertEqual(result.returncode, 1)
        self.assertIn("the broker is not running", result.stderr)

    def test_reads_rows_from_a_broker_socket(self):
        with tempfile.TemporaryDirectory() as runtime:
            os.chmod(runtime, 0o700)
            directory = os.path.join(runtime, "omarchy-protonmail")
            os.mkdir(directory, 0o700)
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(os.path.join(directory, "broker.sock"))
            server.listen(1)

            def serve():
                conn, _ = server.accept()
                request = json.loads(conn.recv(4096))
                conn.sendall(json.dumps({
                    "open": True, "loggedIn": True, "echo": request,
                    "messages": [{"sender": MARKUP, "subject": "Hi", "time": "18:42", "unread": True}],
                }).encode() + b"\n")
                conn.close()

            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            result = self.run_client(dict(os.environ, XDG_RUNTIME_DIR=runtime))
            thread.join(5)
            server.close()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "open": True, "loggedIn": True,
            "messages": [{"sender": MARKUP, "subject": "Hi", "time": "18:42", "unread": True}],
        })


if __name__ == "__main__":
    unittest.main()
