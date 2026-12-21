"""Exercise the final ZIP's panel and helper with local test providers."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import sys
import tempfile
import threading
from zipfile import ZipFile



class TestVault:
    backend = "fixture"
    key = None

    def get(self):
        return self.key

    def set(self, key):
        self.key = key


class TestProvider(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def reply(self, status, value):
        data = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != "/v1/models":
            self.reply(404, {})
            return
        self.reply(200, {"data": [{"id": "fixture-model"}]})

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.reply(404, {})
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system, user = body["messages"]
        if (self.headers.get("Authorization") != "Bearer fixture-only-key"
                or body["model"] != "fixture-model"
                or "Harbor = Гавань" not in system["content"]
                or user["content"] != "The harbor is open."):
            self.reply(400, {"error": {"message": "Unexpected test provider request"}})
            return
        self.server.completions += 1
        self.reply(200, {"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps({"translation": "Гавань открыта."}, ensure_ascii=False),
        }}]})


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    with ZipFile(sys.argv[1]) as archive:
        archive.extractall(root)
    resources = next(root.rglob("service.py")).parent
    sys.path.insert(0, str(resources))
    from service import create_server

    import hashlib
    import time

    job = {"source": "The harbor is open.", "category": "story"}
    job["id"] = hashlib.sha256(job["source"].encode()).hexdigest()
    with create_server(resources, root / "state", 0) as server, \
            ThreadingHTTPServer(("127.0.0.1", 0), TestProvider) as provider:
        vault = TestVault()
        server.bridge._injected_credential_store = vault
        server.bridge.site_translation_config = lambda *_: {"glossary": "", "entries": 0}
        provider.completions = 0
        threading.Thread(target=provider.serve_forever, daemon=True).start()
        try:
            panel = server.panel
            def exchange(action=None, value=""):
                cmd = {"id": panel.applied + 1, "action": action, "value": value} if action else None
                return panel.exchange({job["id"]: job}, cmd)

            def until(predicate):
                deadline = time.monotonic() + 6
                while time.monotonic() < deadline:
                    if predicate(exchange()):
                        return
                    time.sleep(.05)
                raise AssertionError("Missing expected state")

            assert len(exchange()["controls"]["options"]["language"]) == 31
            exchange("provider", "openai-compatible")
            exchange("preset", "custom")
            exchange("endpoint", f"http://127.0.0.1:{provider.server_port}/v1")
            exchange("key", "fixture-only-key")
            until(lambda packet: packet["controls"]["savedKey"])
            assert ["fixture-model", "fixture-model"] in exchange()["controls"]["options"]["model"]
            exchange("model", "fixture-model")
            exchange("glossary", "Harbor = Гавань")
            exchange("language", "ru")
            until(lambda packet: packet["translations"].get(job["id"]) == "Гавань открыта.")
            assert not exchange("language", "en")["translations"]
            exchange("language", "ru")
            until(lambda packet: packet["translations"].get(job["id"]) == "Гавань открыта.")
            assert provider.completions == 1
            exchange("clear")
            until(lambda packet: packet["translations"].get(job["id"]) == "Гавань открыта.")
            assert provider.completions == 2 and vault.key == "fixture-only-key"
            print(Path(sys.argv[1]).name, "passed with loopback fixture, vault, cache replay and clear")
        finally:
            provider.shutdown()
