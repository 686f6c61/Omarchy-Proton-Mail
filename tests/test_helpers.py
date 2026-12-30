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
        self.sent = []      # (method, sessionId) of commands sent with notify()

    def call(self, method, params=None, **_):
        self.calls.append(method)
        if method == "Target.getTargets":
            return {"targetInfos": self.targets}
        if method == "Target.closeTarget":
            if self.close_fails:
                raise broker.CdpError("close failed")
            self.closed.append(params["targetId"])
        return {}

    def notify(self, method, params=None, session_id=None):
        self.sent.append((method, session_id or (params or {}).get("sessionId")))

    def poll(self, timeout):
        pass

    def attach(self, target_id, deadline=None):
        return "session-" + target_id

    def detach(self, session_id):
        pass

    # What the browser would report.

    def window_open(self, opener, url, gesture=True):
        self.on_event({"method": "Page.windowOpen", "sessionId": "session-" + opener,
                       "params": {"url": url, "userGesture": gesture}})

    def new_window(self, name, opener="mail", waiting=True):
        info = {"type": "page", "targetId": name, "url": ""}
        if opener:
            info["openerId"] = opener
        self.on_event({"method": "Target.attachedToTarget",
                       "params": {"sessionId": "popup-" + name, "targetInfo": info,
                                  "waitingForDebugger": waiting}})

    def first_request(self, name, url, fragment=None):
        request = {"url": url}
        if fragment:
            request["urlFragment"] = fragment
        self.on_event({"method": "Fetch.requestPaused", "sessionId": "popup-" + name,
                       "params": {"requestId": "r", "request": request}})

    def released(self):
        return sorted(session[6:] for method, session in self.sent
                      if method == "Target.detachFromTarget")


def page(target_id, url, opener=None):
    target = {"type": "page", "targetId": target_id, "url": url}
    if opener:
        target["openerId"] = opener
    return target


MAIL = page("mail", "https://mail.proton.me/u/0/inbox")
LINK = "https://example.org/article"
OTHER = "https://example.net/elsewhere"


class SameLink(unittest.TestCase):
    def test_what_a_browser_may_change(self):
        for requested, clicked in (
                (LINK, LINK),
                ("https://example.org/a?x=1#top", "http://example.org/a?x=1#top"),
                ("https://example.org/a?x=1&z=3", "https://example.org/a?x=1&fbclid=abc&z=3"),
                ("https://example.org/a", "http://example.org/a?utm_source=mail")):
            self.assertTrue(broker.same_link(requested, clicked), (requested, clicked))

    def test_what_makes_it_another_link(self):
        for requested, clicked in (
                ("https://example.net/a", "https://example.org/a"),
                ("https://example.org/b", "https://example.org/a"),
                ("http://example.org/a", "https://example.org/a"),
                ("https://example.org/a?x=2", "https://example.org/a?x=1"),
                ("https://example.org/a?y=2&x=1", "https://example.org/a?x=1&y=2"),
                ("https://example.org/a?x=1&x=1", "https://example.org/a?x=1"),
                ("https://example.org/a#other", "https://example.org/a#top"),
                ("https://example.org:8443/a", "https://example.org/a"),
                ("https://[bad/a", "https://example.org/a")):
            self.assertFalse(broker.same_link(requested, clicked), (requested, clicked))


class Forwarding(unittest.TestCase):
    """A link reaches the default browser only on a click the browser
    reports, and only with the one window that click opened."""

    def setUp(self):
        self.now = 100.0
        self.opened = []
        self.cdp = FakeCdp([MAIL])
        self.forwarder = broker.Forwarder(self.cdp, opener=self.opened.append,
                                          clock=lambda: self.now)
        self.forwarder.sweep()  # auto-attach is on and the mail window watched
        self.log, broker.log = broker.log, lambda message: None

    def tearDown(self):
        broker.log = self.log

    def popup(self, name, url, opener="mail"):
        """A new window appears and asks for its first URL."""
        self.cdp.new_window(name, opener)
        self.forwarder.process()
        self.cdp.first_request(name, url)

    def test_a_clicked_link_is_opened_once_and_its_window_closed(self):
        self.cdp.window_open("mail", LINK)
        self.popup("tab", LINK)
        self.forwarder.process()
        self.forwarder.sweep()
        self.forwarder.process()
        self.assertEqual(self.opened, [LINK])
        self.assertEqual(self.cdp.closed, ["tab"])
        self.assertEqual(self.cdp.released(), [])

    def test_a_new_window_is_intercepted_before_it_runs(self):
        self.cdp.new_window("tab")
        self.forwarder.process()
        self.assertEqual(self.cdp.sent, [("Fetch.enable", "popup-tab"),
                                         ("Runtime.runIfWaitingForDebugger", "popup-tab")])

    def test_the_clicked_link_is_what_opens_not_what_the_browser_requested(self):
        clicked = "http://example.org/a?utm_source=mail&id=7#top"
        self.cdp.window_open("mail", clicked)
        self.cdp.new_window("tab")
        self.forwarder.process()
        self.cdp.first_request("tab", "https://example.org/a?id=7", "#top")
        self.forwarder.process()
        self.assertEqual(self.opened, [clicked])
        self.assertEqual(self.cdp.closed, ["tab"])

    def test_a_click_closes_its_own_window_and_no_other(self):
        self.cdp.window_open("mail", LINK)
        self.cdp.window_open("mail", OTHER, gesture=False)
        self.cdp.new_window("scripted")     # the scripted window comes first
        self.cdp.new_window("clicked")
        self.forwarder.process()
        self.cdp.first_request("scripted", OTHER)
        self.forwarder.process()            # still waiting for the other window
        self.assertEqual(self.opened, [])
        self.cdp.first_request("clicked", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [LINK])
        self.assertEqual(self.cdp.closed, ["clicked"])
        self.assertEqual(self.cdp.released(), ["scripted"])

    def test_two_windows_for_one_click_are_both_left(self):
        self.cdp.window_open("mail", LINK)
        self.cdp.new_window("one")
        self.cdp.new_window("two")
        self.forwarder.process()
        self.cdp.first_request("one", LINK)
        self.cdp.first_request("two", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.closed, [])
        self.assertEqual(self.cdp.released(), ["one", "two"])

    def test_two_opens_of_one_link_are_both_left(self):
        self.cdp.window_open("mail", LINK)
        self.cdp.window_open("mail", LINK, gesture=False)
        self.popup("one", LINK)
        self.forwarder.process()
        self.popup("two", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.released(), ["one", "two"])

    def test_a_released_group_takes_its_clicks_with_it(self):
        self.cdp.window_open("mail", LINK)
        self.cdp.new_window("one")
        self.cdp.new_window("two")
        self.forwarder.process()
        self.cdp.first_request("one", LINK)
        self.cdp.first_request("two", LINK)
        self.forwarder.process()            # ambiguous: both are released
        self.assertEqual(len(self.forwarder.opens), 0)
        self.popup("later", LINK)           # alone now, and asking for that link
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.closed, [])
        self.assertEqual(self.cdp.released(), ["later", "one", "two"])

    def test_a_click_no_window_answered_goes_with_the_window_released(self):
        self.cdp.window_open("mail", LINK)
        self.popup("rewritten", "https://example.org/somewhere-else")
        self.forwarder.process()            # matches nothing: released
        self.assertEqual(len(self.forwarder.opens), 0)
        self.popup("later", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.released(), ["later", "rewritten"])

    def test_a_scripted_window_released_retires_a_click_it_did_not_match(self):
        self.cdp.window_open("mail", LINK)                  # its window never comes
        self.cdp.window_open("mail", OTHER, gesture=False)
        self.popup("scripted", OTHER)
        self.forwarder.process()
        self.popup("later", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.released(), ["later", "scripted"])

    def test_a_silent_window_takes_its_openers_clicks_with_it(self):
        self.cdp.window_open("mail", LINK)
        self.cdp.new_window("silent")
        self.forwarder.process()
        self.now += broker.POPUP_WAIT + 1
        self.forwarder.process()
        self.assertEqual(len(self.forwarder.opens), 0)
        self.popup("later", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.released(), ["later", "silent"])

    def test_a_window_gone_before_it_was_decided_takes_them_too(self):
        self.cdp.window_open("mail", LINK)
        self.cdp.new_window("gone")
        self.forwarder.process()
        self.cdp.on_event({"method": "Target.detachedFromTarget",
                           "params": {"sessionId": "popup-gone"}})
        self.popup("later", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.released(), ["later"])

    def test_a_window_over_the_cap_takes_them_too(self):
        self.cdp.window_open("mail", LINK)
        for n in range(broker.MAX_POPUPS + 1):
            self.cdp.new_window("tab%d" % n)
        self.assertEqual(len(self.forwarder.opens), 0)

    def test_a_rate_limited_window_takes_them_too(self):
        self.forwarder.launches.extend([self.now] * broker.LAUNCH_LIMIT)
        self.cdp.window_open("mail", LINK)
        self.cdp.window_open("mail", OTHER)
        self.popup("limited", LINK)
        self.forwarder.process()
        self.forwarder.launches.clear()     # the limit is lifted; the click has not expired
        self.popup("later", OTHER)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.released(), ["later", "limited"])

    def test_a_click_made_after_a_release_is_forwarded(self):
        self.cdp.window_open("mail", LINK)
        self.popup("rewritten", "https://example.org/somewhere-else")
        self.forwarder.process()
        self.cdp.window_open("mail", LINK)  # the user clicks again
        self.popup("again", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [LINK])
        self.assertEqual(self.cdp.closed, ["again"])
        self.assertEqual(self.cdp.released(), ["rewritten"])

    def test_a_release_leaves_the_clicks_of_other_windows(self):
        self.cdp.targets.append(page("account", "https://account.proton.me/"))
        self.forwarder.sweep()
        self.cdp.window_open("account", LINK)
        self.popup("stray", OTHER, opener="mail")
        self.forwarder.process()            # released; "mail" has nothing on record
        self.popup("tab", LINK, opener="account")
        self.forwarder.process()
        self.assertEqual(self.opened, [LINK])
        self.assertEqual(self.cdp.closed, ["tab"])

    def test_a_clean_forward_keeps_a_click_whose_window_is_yet_to_come(self):
        self.cdp.window_open("mail", LINK)
        self.cdp.window_open("mail", OTHER)
        self.popup("first", LINK)
        self.forwarder.process()
        self.popup("second", OTHER)
        self.forwarder.process()
        self.assertEqual(self.opened, [LINK, OTHER])
        self.assertEqual(self.cdp.closed, ["first", "second"])
        self.assertEqual(self.cdp.released(), [])

    def test_a_window_without_a_click_is_left_alone(self):
        self.cdp.window_open("mail", LINK, gesture=False)
        self.popup("scripted", LINK)
        self.popup("unannounced", OTHER)
        self.cdp.new_window("extension", opener=None)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.closed, [])
        self.forwarder.sweep()
        self.assertEqual(self.cdp.released(), ["extension", "scripted", "unannounced"])

    def test_a_click_in_another_window_does_not_count(self):
        self.cdp.targets.append(page("account", "https://account.proton.me/"))
        self.forwarder.sweep()
        self.cdp.window_open("account", LINK)
        self.popup("tab", LINK, opener="mail")
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.released(), ["tab"])

    def test_a_window_that_will_not_close_is_never_opened_twice(self):
        self.cdp.close_fails = True
        self.cdp.targets.append(page("tab", LINK, "mail"))
        self.cdp.window_open("mail", LINK)
        self.popup("tab", LINK)
        self.forwarder.process()
        for _ in range(20):
            self.now += broker.SWEEP_INTERVAL
            self.forwarder.sweep()
        self.assertEqual(self.opened, [LINK])
        self.assertEqual(self.cdp.calls.count("Target.closeTarget"), broker.CLOSE_ATTEMPTS)
        self.assertEqual(self.cdp.released(), ["tab"])  # and it loads in the web app

    def test_launches_are_rate_limited(self):
        for n in range(broker.LAUNCH_LIMIT + 3):
            link = "https://example.org/%d" % n
            self.cdp.window_open("mail", link)
            self.popup("tab%d" % n, link)
            self.forwarder.process()
        self.assertEqual(len(self.opened), broker.LAUNCH_LIMIT)
        self.assertEqual(len(self.cdp.closed), broker.LAUNCH_LIMIT)
        self.assertEqual(len(self.cdp.released()), 3)

    def test_a_click_expires(self):
        self.cdp.window_open("mail", LINK)
        self.now += broker.OPEN_TTL + 1
        self.popup("tab", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.released(), ["tab"])

    def test_a_window_that_never_asks_for_a_url_is_let_go(self):
        self.cdp.window_open("mail", LINK)
        self.cdp.new_window("silent")
        self.forwarder.process()
        self.now += broker.POPUP_WAIT + 1
        self.forwarder.process()
        self.assertEqual(self.cdp.released(), ["silent"])
        self.assertEqual(self.forwarder.popups, {})

    def test_the_opener_must_be_on_a_proton_host_when_clicked(self):
        self.cdp.on_event({"method": "Page.frameNavigated", "sessionId": "session-mail",
                           "params": {"frame": {"id": "f", "url": "https://sso.example.org/login"}}})
        self.cdp.window_open("mail", LINK)
        self.popup("tab", LINK)
        self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.closed, [])  # nor is the sign-in window touched

    def test_only_web_links_outside_proton_are_forwarded(self):
        for n, url in enumerate(("https://account.proton.me/", "file:///etc/passwd",
                                 "about:blank", "https://example.org/" + "a" * 5000)):
            self.cdp.window_open("mail", url)
            self.popup("tab%d" % n, url)
            self.forwarder.process()
        self.assertEqual(self.opened, [])
        self.assertEqual(self.cdp.closed, [])

    def test_held_windows_are_capped_and_junk_is_ignored(self):
        for n in range(broker.MAX_POPUPS + 5):
            self.cdp.new_window("tab%d" % n)
        self.assertEqual(len(self.forwarder.popups), broker.MAX_POPUPS)
        self.assertEqual(len(self.forwarder.releasing), 5)
        for event in ({"method": "Page.windowOpen", "sessionId": "someone-else",
                       "params": {"url": LINK, "userGesture": True}},
                      {"method": "Page.windowOpen", "params": "junk"},
                      {"method": "Target.attachedToTarget", "params": {"sessionId": 7}},
                      {"method": "Fetch.requestPaused", "sessionId": "popup-tab0", "params": {"request": 3}}):
            self.cdp.on_event(event)
        self.assertEqual(len(self.forwarder.opens), 0)

    def test_sessions_to_existing_pages_are_let_go_when_auto_attach_starts(self):
        class WithExisting(FakeCdp):
            def call(self, method, params=None, **_):
                if method == "Target.setAutoAttach":
                    self.new_window("existing", opener=None, waiting=False)
                return super().call(method, params)

        cdp = WithExisting([MAIL])
        forwarder = broker.Forwarder(cdp, opener=self.opened.append)
        forwarder.sweep()
        self.assertEqual(cdp.released(), ["existing"])
        cdp.new_window("ours", opener=None, waiting=False)  # e.g. recent_messages attaching
        forwarder.sweep()
        self.assertEqual(cdp.released(), ["existing"])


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


class BrowserPinning(unittest.TestCase):
    def test_parse_args_supports_browser_and_focus_flags(self):
        self.assertEqual(broker.parse_args([]), (False, "default", False))
        self.assertEqual(broker.parse_args(["--plain"]), (True, "default", False))
        self.assertEqual(
            broker.parse_args(["--browser", "helium", "--focus-on-link-open"]),
            (False, "helium", True),
        )
        self.assertEqual(
            broker.parse_args(["--plain", "--browser=HELIUM"]),
            (True, "helium", False),
        )
        with self.assertRaises(SystemExit):
            broker.parse_args(["--browser", "chrome"])
        with self.assertRaises(SystemExit):
            broker.parse_args(["--browser"])
        with self.assertRaises(SystemExit):
            broker.parse_args(["--unknown"])

    def test_default_browser_resolution_uses_fallback_chain(self):
        orig_default, orig_exec = broker.default_browser, broker.desktop_exec
        try:
            broker.default_browser = lambda: "firefox.desktop"
            broker.desktop_exec = lambda entry: "/usr/bin/chromium" if entry == "chromium.desktop" else None
            self.assertEqual(broker.browser_binary("default"), "/usr/bin/chromium")
        finally:
            broker.default_browser, broker.desktop_exec = orig_default, orig_exec

    def test_helium_resolution_refuses_fallback_to_other_browsers(self):
        orig_exec, orig_which, orig_access = broker.desktop_exec, broker.shutil.which, os.access
        try:
            broker.desktop_exec = lambda entry: "/usr/bin/google-chrome" if "chrome" in entry else None
            broker.shutil.which = lambda name: None
            self.assertIsNone(broker.browser_binary("helium"))

            broker.desktop_exec = lambda entry: "/usr/bin/helium-browser" if entry == "helium.desktop" else None
            os.access = lambda path, mode: path == "/usr/bin/helium-browser"
            self.assertEqual(broker.browser_binary("helium"), "/usr/bin/helium-browser")

            broker.desktop_exec = lambda entry: None
            broker.shutil.which = lambda name: "/opt/helium/helium" if name == "helium" else None
            os.access = lambda path, mode: path == "/opt/helium/helium"
            self.assertEqual(broker.browser_binary("helium"), "/opt/helium/helium")
        finally:
            broker.desktop_exec, broker.shutil.which, os.access = orig_exec, orig_which, orig_access

    def test_open_in_browser_default_vs_pinned_and_refuses_non_http(self):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)

        log, broker.log = broker.log, lambda message: None
        try:
            self.assertTrue(broker.open_in_browser("https://example.org/a", browser="default", runner=fake_run))
            self.assertEqual(calls[-1], ["setsid", "-f", "xdg-open", "https://example.org/a"])

            self.assertTrue(broker.open_in_browser(
                "http://example.org/--flag", browser="helium", binary="/usr/bin/helium-browser", runner=fake_run))
            self.assertEqual(calls[-1], ["setsid", "-f", "/usr/bin/helium-browser", "--", "http://example.org/--flag"])

            count_before = len(calls)
            for bad in ("file:///etc/passwd", "javascript:alert(1)", "about:blank", None, 42):
                self.assertFalse(broker.open_in_browser(bad, browser="helium", binary="/usr/bin/helium-browser", runner=fake_run))
            self.assertEqual(len(calls), count_before)

            orig_bin = broker.browser_binary
            try:
                broker.browser_binary = lambda choice: None
                self.assertFalse(broker.open_in_browser("https://example.org/b", browser="helium", runner=fake_run))
            finally:
                broker.browser_binary = orig_bin
            self.assertEqual(len(calls), count_before)
        finally:
            broker.log = log

    def test_open_in_browser_triggers_focus_async(self):
        called = threading.Event()
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)

        ok = broker.open_in_browser(
            "https://example.org/page",
            browser="helium",
            focus=True,
            binary="/usr/bin/helium-browser",
            runner=fake_run,
            focus_fn=called.set,
        )
        self.assertTrue(ok)
        self.assertTrue(called.wait(timeout=2.0))
        self.assertEqual(calls, [["setsid", "-f", "/usr/bin/helium-browser", "--", "https://example.org/page"]])

    def test_find_browser_window_excludes_proton_mail(self):
        clients = [
            {"class": "helium-mail.proton.me__-Default", "initialClass": "helium-mail.proton.me__-Default", "address": "0x111"},
            {"class": "custom", "initialClass": "mail.proton.me", "address": "0x222"},
            {"class": "helium-notes", "initialClass": "helium-notes", "address": "0x333"},
            {"class": "helium", "initialClass": "helium", "address": "0x444"},
        ]
        self.assertEqual(broker.find_browser_window(clients, ("helium",)), "0x444")
        self.assertIsNone(broker.find_browser_window(clients[:3], ("helium",)))

    def test_focus_browser_window_prefers_lua_and_falls_back_to_legacy(self):
        commands = []
        sleeps = []
        responses = [
            json.dumps([{"class": "helium-mail.proton.me__-Default", "address": "0x111"}]),
            json.dumps([
                {"class": "helium-mail.proton.me__-Default", "address": "0x111"},
                {"class": "helium", "address": "0xabc"},
            ]),
        ]

        def fake_run(cmd, **kwargs):
            commands.append(cmd)
            if cmd == ["hyprctl", "clients", "-j"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=responses.pop(0))
            if "hl.dsp.focus" in cmd[2]:
                return subprocess.CompletedProcess(cmd, 1)
            return subprocess.CompletedProcess(cmd, 0)

        addr = broker.focus_browser_window(
            browser="helium",
            delays=(0.0, 0.35, 0.7),
            runner=fake_run,
            sleeper=sleeps.append,
        )
        self.assertEqual(addr, "0xabc")
        self.assertEqual(sleeps, [0.35])
        self.assertEqual(commands[2], ["hyprctl", "dispatch", 'hl.dsp.focus({ window = "address:0xabc" })'])
        self.assertEqual(commands[3], ["hyprctl", "dispatch", "focuswindow", "address:0xabc"])

    def test_focus_browser_window_returns_none_when_missing(self):
        sleeps = []

        def fake_run(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 0, stdout="[]")

        addr = broker.focus_browser_window(
            browser="helium",
            delays=(0.0, 0.35, 0.7),
            runner=fake_run,
            sleeper=sleeps.append,
        )
        self.assertIsNone(addr)
        self.assertEqual(sleeps, [0.35, 0.7])

    def test_forwarder_uses_pinned_opener_for_clicked_link(self):
        opened = []
        cdp = FakeCdp([MAIL])
        fwd = broker.Forwarder(
            cdp,
            opener=lambda url: broker.open_in_browser(
                url,
                browser="helium",
                binary="/usr/bin/helium-browser",
                runner=lambda cmd, **_: opened.append(cmd) or subprocess.CompletedProcess(cmd, 0),
            ),
            clock=lambda: 100.0,
        )
        fwd.sweep()
        log, broker.log = broker.log, lambda message: None
        try:
            cdp.window_open("mail", LINK)
            cdp.new_window("tab", "mail")
            fwd.process()
            cdp.first_request("tab", LINK)
            fwd.process()
        finally:
            broker.log = log
        self.assertEqual(opened, [["setsid", "-f", "/usr/bin/helium-browser", "--", LINK]])
        self.assertEqual(cdp.closed, ["tab"])


if __name__ == "__main__":
    unittest.main()
