"""Native Ren'Py controls and work scheduling for the pinned CoC2 helper."""
from __future__ import annotations

import hashlib
import html
from itertools import groupby
import json
import re
import shutil
import sqlite3
import threading
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request

from live import status_signature
from local_service import BridgeError, OPENAI_COMPATIBLE_CONFIG as CONFIG, open_url

AI = "openai-compatible"
PRESETS = CONFIG["presets"]
DEFAULTS = dict(language="en", provider="google", preset="opencode-go", endpoint="",
                model="", effort="", concurrency="4", auto=True, interface=False,
                position="", prompt="", glossary="")
CAPTIONS = dict(language="language", provider="translationService", auto="autoTranslate",
                interface="interfaceLabel", retry="retryFailed", clear="delete", copy="copyLog",
                endpoint="endpoint", prompt="systemPrompt", glossary="glossary", effort="reasoningEffort",
                concurrency="parallelRequests", resetPrompt="restoreDefault", advanced="advanced",
                parameters="modelParameters", notice="cacheNotice", site="siteGlossary", local="localGlossary",
                change="changeKey", help="howItWorks", question="modelHelpQuestion", keyPlaceholder="keyPlaceholder")


def google(source, language):
    params = urlencode(dict(client="gtx", sl="en", tl=language, dt="t", q=source))
    request = Request("https://translate.googleapis.com/translate_a/single?" + params)
    with open_url(request, timeout=15) as response:
        payload = json.load(response)
    parts = payload[0]
    if not parts or any(not isinstance(p, list) or not p or not isinstance(p[0], str) for p in parts):
        raise ValueError("Unexpected response")
    return html.unescape("".join(p[0] for p in parts))


def with_glossary(prompt, source, site, local, contexts=None):
    # Local entries supersede site terms. Preserve free-form instructions.
    def normalize(text):
        return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

    text = normalize(source)
    contexts = contexts or {}
    selected = {}
    for layer, descriptions in ((site, contexts), (local, {})):
        for line in layer.splitlines():
            if not line.strip():
                continue
            key, sep, value = line.partition("=")
            if not sep or not key.strip() or not value.strip() or "=" in value:
                selected[line] = line
            elif re.search(r"(?<!\w)" + re.escape(normalize(key)) + r"(?!\w)", text):
                context = descriptions.get(key.strip())
                selected[normalize(key)] = line + (f" ({context})" if context else "")
    heading = "\n\nTranslation glossary. Apply these mappings consistently:\n"
    remaining = CONFIG["maxSystemPromptChars"] - len(prompt) - len(heading)
    additions = []
    for line in selected.values():
        if len(line) + 1 <= remaining:
            additions.append(line)
            remaining -= len(line) + 1
    return prompt + heading + "\n".join(additions) if additions else prompt


class Panel:
    def __init__(self, bridge, catalog, offline):
        self.bridge = bridge
        self.catalog = catalog
        self.offline = offline
        self.languages = {code: name for code, name, _ in catalog["languages"]}
        self.lock = threading.Lock()
        self.closed = False
        self.applied = self.generation = 0
        self.visible = {}
        self.results = {}
        self.pending = set()
        self.failed = set()
        self.manual = set()
        self.status = ""
        self.models = []
        self.saved = None
        self.site = {}
        self.checking = set()
        self.connection_version = 0
        self.cache_root = None
        self.cache_export = None
        self.db = sqlite3.connect(bridge.data_dir / "panel.sqlite3", timeout=0.5, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS cache (id TEXT PRIMARY KEY, result TEXT)")
        self.count = self.db.execute("SELECT count(*) FROM cache").fetchone()[0]
        self.settings = DEFAULTS.copy()
        for name, value in self.db.execute("SELECT name, value FROM settings"):
            if name in DEFAULTS:
                self.settings[name] = json.loads(value)
        if self.settings["language"] not in self.languages:
            self.settings["language"] = "en"
        if self.settings["preset"] not in PRESETS:
            self.settings["preset"] = DEFAULTS["preset"]

    def close(self):
        with self.lock:
            self.closed = True
            self.db.close()

    @property
    def ai(self):
        return self.settings["provider"] == AI

    @property
    def connection(self):
        preset = self.settings["preset"]
        return preset, PRESETS[preset]["baseURL"] or self.settings["endpoint"]

    @property
    def prompt(self):
        return self.settings["prompt"] or self.site.get("systemPrompt") or CONFIG["defaultSystemPrompt"]

    def efforts(self):
        model = self.settings["model"]
        return CONFIG["modelReasoningEfforts"].get(self.settings["preset"], {}).get(model, CONFIG["reasoningEfforts"])

    def snapshot(self):
        s = self.settings
        lang = s["language"]
        preset, endpoint = self.connection
        texts = self.catalog["labels"]
        t = texts.get(lang, texts["en"]) if s["interface"] else texts["en"]
        labels = {name: t[key] for name, key in CAPTIONS.items()}
        labels["autoState"] = t["on" if s["auto"] else "off"]
        labels["translate"] = t["cancel" if self.manual else "translate"]
        labels["status"] = t.get(self.status, self.status)
        try:
            log = self.bridge.log_status()["bytes"]
        except BridgeError:
            log = 0
        labels["cache"] = f'{t["cache"]} · {self.count}    {t["log"]} · {log} B'
        current = dict(language=lang, provider=s["provider"])
        options = dict(language=[[code, native] for code, _, native in self.catalog["languages"]],
                       provider=[["google", "Google Translate"], [AI, "OpenAI-compatible"]])
        disabled = {}
        if self.ai:
            model = s["model"]
            current.update(preset=preset, endpoint=endpoint, model=model, effort=s["effort"],
                           concurrency=s["concurrency"], prompt=self.prompt, glossary=s["glossary"],
                           site=self.site.get("glossary", ""))
            options["preset"] = [[k, v["name"]] for k, v in PRESETS.items()]
            models = list(dict.fromkeys(self.models + ([model] if model else [])))
            options["model"] = [[m, m] for m in models] + [[CONFIG["manualModelValue"], t["enterModel"]]]
            effort = {"": "providerDefault", "max": "maximum", "xhigh": "extraHigh"}
            options["effort"] = [[e, t[effort.get(e, e)]] for e in self.efforts()]
            options["concurrency"] = [[str(i), str(i)] for i in range(CONFIG["minConcurrency"], CONFIG["maxConcurrency"] + 1)]
            required = PRESETS[preset]["requiresKey"]
            labels["key"] = t["keySaved" if self.saved else "keyMissing" if required else "keyOptional"]
            labels["chooseModel"] = t["chooseModel"]
            disabled["key"] = "key" in self.checking
            if "site" in self.checking:
                labels["siteStatus"] = t["siteGlossaryLoading"]
            elif "entries" in self.site:
                labels["siteStatus"] = t["siteGlossaryLoaded"].replace("{count}", str(self.site["entries"]))
            else:
                labels["siteStatus"] = t["siteGlossarySourceLanguage" if lang == "en" else
                                         "siteGlossaryUnavailable" if self.site else "siteGlossaryNotLoaded"]
        return dict(current=current, options=options, labels=labels, disabled=disabled,
                    auto=s["auto"], interface=s["interface"], openAI=self.ai, position=s["position"],
                    savedKey=bool(self.saved), canCopy=bool(log), canClear=bool(log or self.count),
                    canTranslate=lang != "en", canRetry=bool(self.failed), busy=False)

    def reset(self):
        self.generation += 1
        self.manual.clear()
        self.failed.clear()
        self.results.clear()

    def save(self, **changes):
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                [(k, json.dumps(v)) for k, v in changes.items()])
        self.settings.update(changes)
        if changes.keys() & {"endpoint", "preset", "provider"}:
            self.connection_version += 1
        if changes.keys() - {"position", "interface", "concurrency"}:
            self.reset()

    def background(self, name, fn, apply):
        # Network calls, keychain access and the clipboard never hold up the screen.
        if name in self.checking:
            return
        self.checking.add(name)

        def run():
            try:
                result = fn()
            except Exception:
                result = None
            with self.lock:
                self.checking.discard(name)
                if not self.closed:
                    apply(result)

        threading.Thread(target=run, daemon=True).start()

    def refresh(self, key=None):
        connection = self.connection
        if self.offline:
            self.status = "keyUnknown"
            return
        self.bridge._connection(*connection)
        if key:
            self.status = "keyChecking"
            self.connection_version += 1
        elif "key" in self.checking:
            return
        version = self.connection_version

        def done(result):
            if version != self.connection_version or not self.ai:
                return
            if not result:
                self.status = "keyRejected" if key else "connectionFailed"
                return
            self.saved = result["configured"]
            self.models = [m for m in result["models"] if "astra" not in m.casefold()
                           and m != CONFIG["manualModelValue"] and 0 < len(m) <= 512]
            self.status = result.get("message", "")
            if key:
                self.reset()

        if key:
            self.background("key", lambda: self.bridge.set_openai_key(*connection, key), done)
        else:
            self.background(("models", version), lambda: self.bridge.openai_status(*connection), done)

    def action(self, name, value):
        self.status = ""
        if name in ("retry", "translate"):
            if self.manual:
                self.reset()
                self.status = "translationCancelled"
            elif self.ai and not self.settings["model"]:
                self.status = "modelRequired"
            elif self.ai and not self.connection[1]:
                self.status = "connectionFailed"
            else:
                wanted = self.failed if name == "retry" else self.visible.keys() - self.results.keys()
                self.manual.update(wanted)
                self.failed.clear()
        elif name == "clear":
            self.reset()
            with self.db:
                self.db.execute("DELETE FROM cache")
            if self.cache_root is not None:
                shutil.rmtree(self.cache_root, ignore_errors=True)
            self.cache_export = None
            self.count = 0
            self.bridge.clear_log()
            self.status = "cacheDeleted"
        elif name == "copy":
            self.background("copy", self.bridge.copy_log,
                            lambda ok: setattr(self, "status", "logCopied" if ok else "logCopyFailed"))
        elif name == "refreshModels" and self.ai:
            self.refresh()
        elif name == "key" and self.ai and value.strip():
            self.refresh(value.strip())
        elif name in ("auto", "interface") and value in ("true", "false"):
            self.save(**{name: value == "true"})
        elif name == "position" and re.fullmatch(r"\d{1,5},\d{1,5}", value):
            self.save(position=value)
        elif name == "language" and value in self.languages:
            self.save(language=value)
            self.site = {}
        elif name == "provider" and value in ("google", AI):
            self.save(provider=value)
            self.saved = None
        elif name == "preset" and value in PRESETS and value != self.settings["preset"]:
            self.save(preset=value, model="", effort="")
            self.models, self.saved = [], None
        elif name == "endpoint" and self.settings["preset"] == "custom":
            url = self.bridge._connection("custom", value)["baseURL"]
            if self.settings["endpoint"] != url:
                self.save(endpoint=url, model="", effort="")
                self.models, self.saved = [], None
        elif name in ("model", "manualModel") and value.strip():
            model = value.strip()
            if "astra" in model.casefold() or model == CONFIG["manualModelValue"]:
                self.status = "modelUnavailable"
                return
            efforts = CONFIG["modelReasoningEfforts"].get(self.settings["preset"], {}).get(model)
            effort = self.settings["effort"]
            self.save(model=model, effort=efforts[0] if efforts and effort not in efforts else effort)
        elif name == "effort" and value in self.efforts():
            self.save(effort=value)
        elif name == "concurrency" and value in tuple(str(i) for i in range(1, CONFIG["maxConcurrency"] + 1)):
            self.save(concurrency=value)
        elif name == "resetPrompt":
            self.save(prompt="")
        elif name == "prompt" and value.strip():
            self.save(prompt=value.strip())
        elif name == "glossary":
            self.save(glossary=value.strip())

    def schedule(self):
        s = self.settings
        lang = s["language"]
        if lang == "en" or (not self.visible and not s["auto"]):
            return
        if self.ai and not self.site and not self.offline:
            def loaded(config):
                if lang == self.settings["language"]:
                    self.site = config or {"unavailable": True}
            self.background("site", lambda: self.bridge.site_translation_config(
                self.bridge.credential_id, lang), loaded)
            return

        if self.ai and not s["model"]:
            self.status = self.status or "modelRequired"
            return
        if self.ai and ("key" in self.checking or not self.connection[1]):
            return
        config = [lang, s["provider"]]
        if self.ai:
            config.extend([self.connection, s["model"], s["effort"], self.prompt,
                           self.site.get("glossary", ""), s["glossary"], self.site.get("contexts", {})])
        variant = hashlib.sha256(json.dumps(config).encode()).hexdigest()
        slots = int(s["concurrency"]) if self.ai else 3
        for uid, job in self.visible.items():
            if uid in self.results or uid in self.failed or (self.generation, uid) in self.pending:
                continue
            if not s["auto"] and uid not in self.manual:
                continue
            cache_id = variant + uid
            row = self.db.execute("SELECT result FROM cache WHERE id=?", (cache_id,)).fetchone()
            if row:
                self.results[uid] = row[0]
                self.manual.discard(uid)
                continue
            if self.offline or len(self.pending) >= slots or not (s["auto"] or uid in self.manual):
                continue
            work = (self.generation, uid)
            self.pending.add(work)
            threading.Thread(target=self.request, args=(work, cache_id, job["source"], config, job["category"]),
                             daemon=True).start()
        if s["auto"]:
            return self.generation, variant

    @staticmethod
    def write_cache_shard(path, rows):
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)

    def publish_cache(self, scope):
        # The bundled Ren'Py runtime does not provide SQLite on all targets.
        # Publish only the active cache variant in the launcher's private directory.
        if self.cache_root is None or scope is None:
            return None
        if self.cache_export and self.cache_export[0] == scope:
            return scope
        folder = self.cache_root / f"{scope[0]}-{scope[1]}"
        low, high = scope[1] + "0" * 64, scope[1] + "f" * 64
        try:
            folder.mkdir(parents=True, exist_ok=True)
            rows = self.db.execute("SELECT id, result FROM cache WHERE id BETWEEN ? AND ? ORDER BY id", (low, high))
            entries = ((uid[64:], result) for uid, result in rows if re.fullmatch(r"[0-9a-f]{128}", uid))
            for prefix, group in groupby(entries, key=lambda entry: entry[0][:2]):
                self.write_cache_shard(folder / (prefix + ".json"), dict(group))
        except (OSError, sqlite3.Error):
            return None
        if self.cache_export:
            shutil.rmtree(self.cache_export[1], ignore_errors=True)
        self.cache_export = scope, folder
        return scope

    def append_display_cache(self, cache_id, result):
        scope = self.generation, cache_id[:64]
        if not self.cache_export or self.cache_export[0] != scope:
            return
        key = cache_id[64:]
        shard = self.cache_export[1] / (key[:2] + ".json")
        try:
            rows = json.loads(shard.read_text(encoding="utf-8")) if shard.exists() else {}
            if not isinstance(rows, dict):
                return
            rows[key] = result
            self.write_cache_shard(shard, rows)
        except (OSError, ValueError):
            pass

    def request(self, work, cache_id, source, config, category):
        lang, provider = config[:2]
        try:
            if provider == AI:
                connection, model, effort, prompt, site, local, contexts = config[2:]
                if category == "status":
                    prompt += ("\nTranslate the entire game status sentence. Preserve each numbered <vn1>...</vn1>"
                               " pair around the translated highlighted words. Preserve every self-closing marker"
                               " such as <vn2/> exactly once. The game will insert the live number there."
                               " Do not write the numbers yourself.")
                result = self.bridge.openai_translate(
                    lang, self.languages[lang], source, model, *connection,
                    with_glossary(prompt, source, site, local, contexts),
                    {"reasoningEffort": effort, "verbosity": CONFIG["translationVerbosity"]}
                )["translatedText"]
            else:
                result = google(source, self.catalog["google"][lang])
            if not isinstance(result, str) or not result.strip() or len(result) > 8000 or any(
                    ch in result for ch in "{}[\x00"):
                raise ValueError("Invalid result")
            if category == "status":
                signature = status_signature(source)
                if signature is None or status_signature(result) != signature:
                    raise ValueError("Invalid status markers")
            error = ""
        except BridgeError as exc:
            error = {"openai_key_invalid": "keyRejected", "openai_key_missing": "keyMissing",
                     "openai_rate_limited": "rateLimited", "openai_model_unavailable": "modelUnavailable",
                     "openai_billing_required": "billingRequired"}.get(exc.code, "requestFailed")
        except Exception:
            error = "requestFailed"
        with self.lock:
            self.pending.discard(work)
            generation, uid = work
            if self.closed or generation != self.generation or uid not in self.visible:
                return
            self.manual.discard(uid)
            if error:
                self.failed.add(uid)
                self.status = error
                return
            self.results[uid] = result
            try:
                with self.db:
                    added = self.db.execute("INSERT OR IGNORE INTO cache VALUES (?, ?)", (cache_id, result)).rowcount
                self.count += added
                if added:
                    self.append_display_cache(cache_id, result)
            except sqlite3.Error:
                self.status = "Cache unavailable"

    def exchange(self, jobs, command):
        with self.lock:
            if self.closed:
                raise BridgeError("closed", "Session ended", 503)
            self.visible = jobs
            self.results = {k: v for k, v in self.results.items() if k in jobs}
            self.manual.intersection_update(jobs)
            self.failed.intersection_update(jobs)
            cache_scope = None
            try:
                if command and command["id"] > self.applied:
                    self.applied = command["id"]
                    self.action(command["action"], command["value"])
                if self.ai and self.saved is None and not self.offline:
                    connection = self.connection
                    if connection[1] and "key" not in self.checking:
                        def checked(saved):
                            if self.connection == connection and self.saved is None:
                                self.saved = bool(saved)
                        self.background("vault", lambda: bool(self.bridge._credential_store(
                            connection[1]).get()), checked)
                cache_scope = self.publish_cache(self.schedule())
            except BridgeError as error:
                self.status = str(error)
            except sqlite3.Error:
                self.status = "Could not save settings or read cache"
            return {"ok": True, "applied": self.applied, "controls": self.snapshot(), "cacheScope": cache_scope,
                    "translations": self.results.copy()}
