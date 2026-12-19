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


class Sweep(unittest.TestCase):
    """The app window is never closed; other external tabs are forwarded."""

    class FakeCdp:
        def __init__(self, targets):
            self.targets = targets
            self.closed = []

        def call(self, method, params=None, **_):
            if method == "Target.getTargets":
                return {"targetInfos": self.targets}
            if method == "Target.closeTarget":
                self.closed.append(params["targetId"])
            return {}

    def test_main_window_survives_a_foreign_host(self):
        opened = []
        original = broker.subprocess.run
        broker.subprocess.run = lambda command, **_: opened.append(command)
        try:
            cdp = self.FakeCdp([{"type": "page", "targetId": "main", "url": "https://mail.proton.me/"}])
            state = {"main": None}
            broker.sweep_external(cdp, state)
            cdp.targets = [
                {"type": "page", "targetId": "main", "url": "https://sso.example.org/login"},
                {"type": "page", "targetId": "link", "url": "https://example.org/article"},
                {"type": "page", "targetId": "proton", "url": "https://account.proton.me/"},
                {"type": "page", "targetId": "internal", "url": "chrome://newtab/"},
            ]
            broker.sweep_external(cdp, state)
        finally:
            broker.subprocess.run = original
        self.assertEqual(cdp.closed, ["link"])
        self.assertEqual([command[-1] for command in opened], ["https://example.org/article"])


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
