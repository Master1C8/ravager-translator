"""Display-only Ravager 7.0.0a adapter for Ren'Py 8.5.3."""
from collections import OrderedDict
from copy import copy
import hashlib
import json
import os
from pathlib import Path
from queue import Empty, Full, Queue
import re
import sys
import threading
import time
from urllib.request import ProxyHandler, Request, build_opener
import weakref

MAX_JOBS = 48
QUICK_CAPTIONS = frozenset(("Back", "Skip", "Auto", "Status", "Save", "Load", "Options", "Hide", "Menu"))
# The raised center of Ravager's 1280×720 toolbar starts near y=684.
DIALOGUE_BOTTOM_RESERVE = 38
NAME_GLYPHS = {
    code: chr(0xE001 + index) for index, code in enumerate(
        ("zh", "zh-TW", "ja", "ko", "th", "hi", "ar", "fa", "he"))
}
CJK = re.compile(r"[\u1100-\u11ff\u2e80-\u312f\u3130-\u31ff\u3200-\u9fff\uac00-\ud7af\uf900-\ufaff\uff01-\uffee]+")
CJK_FONTS = ("zh", "zh-TW", "ja", "ko")
THAI = re.compile(r"[\u0e01-\u0e5b]+")
DEVANAGARI = re.compile(r"[\u0900-\u097f]+")
RTL = re.compile(r"[\u0590-\u08ff]+")
# Ravager attaches inline character icons and a goofy-choice marker. Keep
# these and Ren'Py presentation tags on the original display, outside jobs.
FORMAT = re.compile(
    r"({/?(?:b|i|u|s|plain|alt|noalt|color(?:=#[0-9a-fA-F]{3,8})?|size(?:=[+-]?\d+)?)}"
    r"|{[#](?:goofy|sfw|auto_page|quick_page)}|{image=inline:side [A-Za-z0-9_ -]{1,80}}"
    r"|{(?:w|p|nw)(?:=\d+(?:\.\d+)?)?}|{fast}|(?<={/color}):[ \t]+)"
)
NAME_FIELDS = (
    "nameBoof", "nameDrunk", "nameFangirl", "nameFarmer", "nameHunter",
    "nameKobold", "nameNaga", "nameNaga2", "nameRegent", "nameTrader",
    "nameTrap", "nameWolfgirl", "namepov", "titlepov", "titlepovFangirl",
)
NAME_SUBSTITUTION = re.compile(r"\[(" + "|".join(NAME_FIELDS) + r")(?:!([tcuql]+))?\]")
GUI_COLOR_SUBSTITUTION = re.compile(r"{color=\[gui\.(accent_color|stat_color)\]}")
PRIVATE_SCREENS = ("save", "load", "file_slots", "savegameName", "input", "history")
FILE_MENU_SCREENS = frozenset(("save", "load", "file_slots"))
FILE_MENU_LABELS = {
    "navigation_button_text": frozenset(("Start", "Status", "Save", "Load", "Options", "End Replay",
                                          "Main Menu", "Gallery", "Achievements", "About", "Walkthrough", "Quit")),
    "game_menu_label_text": frozenset(("Save", "Load")),
    "return_button_text": frozenset(("Return",)),
    "page_button_text": frozenset(("{#auto_page}Auto", "{#quick_page}Quick")),
    "slot_time_text": frozenset(("empty slot",)),
}
# Stock text used by the status screen in both game modes.
STATUS_WORDS = {
    "sWounds": ("uninjured", "injured", "severely injured", "dead"),
    "sStrength": ("scrawny", "wiry", "toned", "muscular", "mighty", "indomitable"),
    "sCharm": ("quiet", "reserved", "authoritative", "magnetic", "arresting", "enthralling", "irresistible"),
    "sPotency": ("still", "stirring", "quickening", "surging", "searing", "incandescent", "unadulterated"),
    "sCruelty": ("not known", "rumoured", "feared", "notorious", "infamous", "dreaded", "unquestionable"),
    "sMercy": ("not known", "known", "noted", "respected", "renowned", "celebrated", "unimpeachable"),
    "sConstabFaction": ("The Drakesguard", "The Hundred Companies", "Your kobold horde"),
}
STATUS_NUMBERS = ("nStrength", "nCharm", "nPotency", "nCruelty", "nMercy", "nTreasure", "nProsperity",
                  "nKoboldsMorale", "nWolfmenMorale", "nMercsMorale", "nGuardsMorale",
                  "nProteansMorale", "nDemonsMorale", "nWarlockMorale")
STATUS_FIELD = re.compile(r"\[(" + "|".join((*STATUS_WORDS, *STATUS_NUMBERS)) + r")!t\]")
STATUS_COLOR = re.compile(r"({color=#[0-9a-fA-F]{3,8}})([^{}]+){/color}")
STATUS_NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
STATUS_MARKUP = re.compile(r"<vn([1-9][0-9]*)>([^<>\n]+)</vn\1>|<vn([1-9][0-9]*)/>")


def job_id(source):
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def segments(source, names=(), template=None):
    # Keep unpredictable substitutions in the original display. For known
    # names, prove that substituting the literal store values yields the
    # resolved text, without evaluating a game expression a second time.
    if template and "[" in template:
        return None
    keep = [FORMAT.pattern[1:-1]]
    if names:
        keep.append(r"(?<!\w)(?i:" + "|".join(re.escape(n) for n in names) + r")(?!\w)")
    parts = re.split("(" + "|".join(keep) + ")", source)
    if any(any(marker in part for marker in "{}[") for part in parts[::2]):
        return None
    return parts


def resolve_gui_colors(template, store):
    def resolve_color(match):
        color = getattr(getattr(store, "gui", None), match[1], None)
        if isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{3,8}", color):
            return "{color=" + color + "}"
        return match[0]

    return GUI_COLOR_SUBSTITUTION.sub(resolve_color, template)


def status_source(template, resolved, store):
    """Verify a stock status row and retain its live values for rendering."""
    parts = STATUS_FIELD.split(resolve_gui_colors(template, store))
    pattern = r"([^<>\[\]\r\n]+?)".join(re.escape(part) for part in parts[::2])
    match = re.fullmatch(pattern, resolved)
    if match is None:
        return None

    spans = []
    numeric_fields = 0
    for index, field in enumerate(parts[1::2], 1):
        value = match[index]
        if field in STATUS_WORDS:
            value = value.removesuffix("{#" + field[1:].lower() + "}")
            if value not in STATUS_WORDS[field]:
                return None
        elif not STATUS_NUMBER.fullmatch(value):
            return None
        else:
            numeric_fields += 1
        spans.append((match.start(index), match.end(index), value))

    plain = resolved
    for start, end, value in reversed(spans):
        plain = plain[:start] + value + plain[end:]

    colors = {}
    numbers = {}

    def mark(match):
        color, value = match.groups()
        index = str(len(colors) + 1)
        colors[index] = color
        if STATUS_NUMBER.fullmatch(value):
            numbers[index] = value
            return f"<vn{index}/>"
        return f"<vn{index}>{value}</vn{index}>"

    marked = STATUS_COLOR.sub(mark, plain).strip()
    if (not colors or any(char in marked for char in "{}[")
            or status_signature(marked) is None or len(numbers) < numeric_fields):
        return None
    return marked, colors, numbers


def status_signature(value):
    matches = list(STATUS_MARKUP.finditer(value))
    entries = [(match[1] or match[3], match[3] is not None) for match in matches]
    unmarked = STATUS_MARKUP.sub("", value)
    if (not entries or len({index for index, _ in entries}) != len(entries)
            or any(char in unmarked for char in "<>") or any(char.isdigit() for char in unmarked)
            or any(match[2] is not None and (not match[2].strip() or any(c.isdigit() for c in match[2]))
                   for match in matches)):
        return None
    return tuple(sorted(entries))


def render_status(status, result, source, typeset):
    if not result or status_signature(result) != status_signature(status[0]):
        return None
    _, colors, numbers = status

    def restore(match):
        index = match[1] or match[3]
        content = numbers[index] if match[3] else match[2]
        return colors[index] + content + "{/color}"

    return typeset(STATUS_MARKUP.sub(restore, result.strip())) + source[len(source.rstrip()):]


def resolved_segments(template, resolved, store):
    template = resolve_gui_colors(template, store)
    # Ravager interpolates a local timing preference inside its pause tag.
    # Match the engine's resolved numeric value and leave it inside the tag.
    pause = "{w=[persistent.cpspt]}"
    if pause in template:
        delay = getattr(getattr(store, "persistent", None), "cpspt", None)
        if type(delay) not in (int, float) or not re.fullmatch(r"\d+(?:\.\d+)?", str(delay)):
            return None
        template = template.replace(pause, "{w=" + str(delay) + "}")
    names = []
    if "[Ravager!t]" in template:
        title = getattr(store, "Ravager", None)
        if title not in ("Ravager", "Rampager"):
            return None
        template = template.replace("[Ravager!t]", title)
        names.append(title)

    def resolve(match):
        field, conversion = match.groups()
        value = getattr(store, field, None)
        if not isinstance(value, str) or not value or any(c in value for c in "[]{}\n"):
            return match[0]
        conversion = conversion or ""
        if "u" in conversion:
            value = value.upper()
        if "l" in conversion:
            value = value.lower()
        if "c" in conversion:
            value = value[:1].capitalize() + value[1:]
        return value

    names.extend(resolve(match) for match in NAME_SUBSTITUTION.finditer(template))
    expected = NAME_SUBSTITUTION.sub(resolve, template)
    if "[" in expected or resolved != expected:
        return None
    return segments(resolved, sorted(set(names), key=lambda part: (-len(part), part)))


def visible_segments(parts, start, end):
    """Split revealed text into previous and current pause groups."""
    offset = 0
    before, current = [], []
    for index, part in enumerate(parts):
        limit = offset + len(part)
        if index % 2 and (offset < start < limit or offset < end < limit):
            return None
        before.append(part[:max(0, start - offset)])
        current.append(part[max(0, start - offset):max(0, end - offset)])
        offset = limit
    return before, current


def assembled(parts, translations, typeset):
    values = list(parts)
    changed = False
    for index in range(0, len(parts), 2):
        source = parts[index]
        core = source.strip()
        if not core:
            continue
        translated = translations.get(job_id(core))
        if not translated:
            continue
        if not isinstance(translated, str) or any(c in translated for c in "{}["):
            return None
        if translated.strip() and translated.strip() != core:
            values[index] = source.replace(core, typeset(translated.strip()), 1)
            changed = True
    return "".join(values) if changed else None


class DisplayCache:
    """Read only the cache namespace selected by the authenticated helper."""

    def __init__(self, path):
        self.root = Path(path) if path else None
        self.scope = None
        self.entries = OrderedDict()

    def select(self, scope):
        if (not isinstance(scope, list) or len(scope) != 2 or type(scope[0]) is not int
                or not isinstance(scope[1], str) or not re.fullmatch(r"[0-9a-f]{64}", scope[1])):
            scope = None
        if scope == self.scope:
            return False
        self.scope = scope
        self.entries.clear()
        return True

    def lookup(self, jobs, now):
        if self.root is None or self.scope is None or len(jobs) > MAX_JOBS:
            return {}
        missing = [key for key in jobs if key not in self.entries or self.entries[key][1] < now]
        if missing:
            generation, variant = self.scope
            folder = self.root / f"{generation}-{variant}"
            shards = {}
            for key in missing:
                prefix = key[:2]
                if prefix not in shards:
                    try:
                        data = json.loads((folder / (prefix + ".json")).read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        data = {}
                    shards[prefix] = data if isinstance(data, dict) else {}
                value = shards[prefix].get(key)
                if not isinstance(value, str) or not 0 < len(value) <= 8000 or any(c in value for c in "{}[\x00"):
                    value = ""
                self.entries[key] = (value, float("inf") if value else now + .25)
        for key in jobs:
            self.entries.move_to_end(key)
        while len(self.entries) > 512:
            self.entries.popitem(last=False)
        return {key: self.entries[key][0] for key in jobs if self.entries[key][0]}


class NativeControls(object):
    @property
    def help_url(self):
        guide = Path(__file__).resolve().with_name("USER-GUIDE.html")
        if guide.is_file():
            return guide.as_uri()
        return "https://vnrevival.fun/ru/games/ravager#translation-how-title"

    def open_help(self):
        # The foreground game can hand off a fixed URL even during a model refresh.
        if os.environ.get("VN_RAVAGER_OFFLINE_CHECK") == "1":
            return False
        try:
            if sys.platform == "win32":
                os.startfile(self.help_url)
                return True
            if sys.platform == "darwin":
                import subprocess
                return subprocess.call(["/usr/bin/open", self.help_url]) == 0
        except (AttributeError, ImportError, OSError):
            pass
        return False

    def __init__(self):
        self.state = {}
        self.pending = None
        self.sequence = 0
        self.position = None
        self.moved = None
        self.collapsed = False

    def placement(self, width, height):
        size = 52 if self.collapsed else 466
        x, y = self.position or (width - size - 20, 20)
        return self.bound_position(x, y, width, height)

    def bound_position(self, x, y, width, height):
        size = 52 if self.collapsed else 466
        # Reserve the header and a usable slice of the scrollable body.
        reserve = 52 if self.collapsed else min(172, height)
        return max(0, min(x, width - size)), max(0, min(y, height - reserve))

    @staticmethod
    def body_height(height, y):
        return max(80, min(596, height - y - 80))

    def picker(self, field, anchor, width, height):
        # The active button's bounds are in virtual screen pixels, even when
        # the game window is scaled. Recompute on provider catalog refresh.
        x, y, w, h = map(int, anchor)
        items = [(code, caption) for code, caption in self.options(field)
                 if caption and (code or field == "effort")]
        selected = self.current(field)
        index = next((i for i, entry in enumerate(items) if entry[0] == selected), 0)
        row = 30
        rows = max(1, min(8, len(items)))
        box_height = rows * row + 8
        w = min(w, width)
        x = max(0, min(x, width - w))
        below = y + h + 3
        top = below if below + box_height <= height else y - box_height - 3
        top = max(0, min(top, height - box_height))
        start = max(0, min(index - rows // 2, len(items) - rows))
        return (x, top), (w, box_height), items, row, start * row

    def move(self, x, y):
        self.position = (int(x), int(y))
        self.moved = "%d,%d" % self.position
        self.flush_move()

    def flush_move(self):
        if self.moved and self.state and not self.pending:
            self.send("position", self.moved)
            self.moved = None

    def toggle(self):
        self.collapsed = not self.collapsed

    def enabled(self, field):
        return bool(self.state) and not self.pending and not self.state.get("busy") and not (
            self.state.get("disabled", {}).get(field, False))

    def limit(self, field, fallback):
        return self.state.get("limits", {}).get(field, fallback)

    def submit_edit(self, field, payload):
        # Ren'Py can end the interaction with a boolean instead of input text.
        if not isinstance(payload, str):
            return
        if payload.strip() or field == "glossary":
            self.send(field, payload)

    def send(self, action, value=""):
        if self.pending or not self.state:
            return
        self.sequence += 1
        self.pending = {"id": self.sequence, "action": action, "value": value}

    def update(self, packet):
        state = packet.get("controls", {}) if packet else {}
        changed = state != self.state
        self.state = state
        if self.position is None and state.get("position"):
            saved = state["position"]
            if isinstance(saved, str) and re.match(r"^[0-9]{1,5},[0-9]{1,5}\Z", saved):
                self.position = tuple(map(int, saved.split(",")))
        if self.pending and packet and packet.get("applied", 0) >= self.pending["id"]:
            self.pending = None
            changed = True
        self.flush_move()
        return changed

    def label(self, key, fallback):
        return self.state.get("labels", {}).get(key) or fallback

    def current(self, key):
        return self.state.get("current", {}).get(key, "")

    def options(self, key):
        return self.state.get("options", {}).get(key, [])

    def selected_label(self, key, fallback):
        value = self.current(key)
        return next((label for code, label in self.options(key) if code == value), fallback)

    def language_glyph(self, code):
        return NAME_GLYPHS.get(code)

    def typeset(self, value, language=None):
        code = language or self.current("language")
        face = code if code in CJK_FONTS else "zh"
        for pattern, filename in (
            (CJK, f"vn_ravager_{face}.otf"),
            (THAI, "vn_ravager_th.ttf"),
            (DEVANAGARI, "vn_ravager_hi.ttf"),
            (RTL, "DejaVuSans.ttf"),
        ):
            value = pattern.sub(lambda match: f"{{font={filename}}}{match[0]}{{/font}}", value)
        return value

    def caption(self, value, language=None):
        escaped = str(value).replace("{", "{{").replace("[", "[[")
        return "{font=DejaVuSans.ttf}" + self.typeset(escaped, language) + "{/font}"


# Known source labels for the variables the player can rename. All other
# values of these variables are display-only and never sent to a provider.
PUBLIC_NAMES = {
    "nameBoof": ("Wolf", "Boof"),
    "nameDrunk": ("Drunk", "Cuchilla", "Cooch"),
    "nameFangirl": ("Excitable Woman", "Princess", "Darja"),
    "nameFarmer": ("Farmgirl", "Marie-Anne"),
    "nameHunter": ("Huntress", "Maëlys"),
    "nameKobold": ("Kobold", "Petruk", "Grokkan", "Kralak", "Durgok", "Breaker"),
    "nameNaga": ("Voice", "Malice"),
    "nameNaga2": ("Voice", "Malice"),
    "nameRegent": ("Regent", "Balthorne"),
    "nameTrader": ("Merchant", "Mina"),
    "nameTrap": ("???", "Feminine Kobold", "Issa"),
    "nameWolfgirl": ("Wolfgirl", "Naho"),
    "namepov": ("You", "Ravager"),
    "titlepov": ("Master",),
    "titlepovFangirl": ("Dragon",),
}


def private_names(store):
    names = set()
    for field, defaults in PUBLIC_NAMES.items():
        value = getattr(store, field, None)
        if isinstance(value, str) and value and value.casefold() not in {n.casefold() for n in defaults}:
            names.add(value)
    return sorted(names, key=lambda name: (-len(name), name))


def translation_style(style, code):
    result = style.copy()
    result.shaper = "harfbuzz"
    if code in ("ar", "fa", "he", "th"):
        result.justify = False
    if code in ("ar", "fa", "he"):
        result.text_align = 1.0
    return result


def replace_queue(queue, value):
    try:
        queue.put_nowait(value)
    except Full:
        try:
            queue.get_nowait()
        except Empty:
            pass
        queue.put_nowait(value)


def install(renpy):
    url = os.environ["VN_RAVAGER_BRIDGE"]
    token = os.environ["VN_RAVAGER_TOKEN"]
    if (getattr(renpy, "vn_ravager_controls", None) is not None
            or re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/live/game", url) is None):
        return

    text_class = renpy.text.text.Text
    original_text_init = text_class.__init__
    original_render = text_class.render
    box_class = renpy.display.layout.MultiBox
    original_box_render = box_class.render
    character_class = renpy.character.ADVCharacter
    original_prefix = character_class.prefix_suffix
    visible = weakref.WeakKeyDictionary()
    clones = weakref.WeakKeyDictionary()
    text_styles = weakref.WeakKeyDictionary()
    toolbar_sizes = weakref.WeakKeyDictionary()
    toolbar_fits = weakref.WeakKeyDictionary()
    dialogue_fits = weakref.WeakKeyDictionary()
    interpolated = OrderedDict()
    requests, responses = Queue(1), Queue(1)
    active, translations = {}, {}
    last_tick = last_rescan = 0.0
    last_success = time.monotonic()
    controls = NativeControls()
    cache = DisplayCache(os.environ.get("VN_RAVAGER_CACHE"))

    def text_init(text, *args, **kwargs):
        original_text_init(text, *args, **kwargs)
        # Ren'Py passes the named style into Text and then wraps it in a Style
        # instance. Remember the names used to recognize native controls.
        if type(text) is text_class:
            style = renpy.style.get_tuple_name(kwargs.get("style"))
            if style and (style[0] in FILE_MENU_LABELS or style[0] in ("quick_button_text", "status_text")):
                text_styles[text] = style[0]

    def prefix(character, thing, prefix_text, body, suffix):
        resolved = original_prefix(character, thing, prefix_text, body, suffix)
        if isinstance(resolved, str) and all(isinstance(part, str) for part in (prefix_text, body, suffix)):
            template = prefix_text + body + suffix
            if "[" in template:
                parts = resolved_segments(template, resolved, renpy.store)
                interpolated[resolved] = parts
                interpolated.move_to_end(resolved)
                if len(interpolated) > 1024:
                    interpolated.popitem(last=False)
        return resolved

    def translated_view(text):
        if (type(text) is not text_class or getattr(text, "tokenized", False)
                or text.mask or not text.text or len(text.text) != 1 or not isinstance(text.text[0], str)):
            return None
        if renpy.game.preferences.language not in (None, "english", "en"):
            return None
        if (not text.text_parameter or len(text.text_parameter) != 1
                or not isinstance(text.text_parameter[0], str)):
            return None
        source = text.text[0]
        template = text.text_parameter[0]
        private = [name for name in PRIVATE_SCREENS if renpy.get_screen(name) is not None]
        if private and (any(name not in FILE_MENU_SCREENS for name in private)
                        or source != template
                        or source not in FILE_MENU_LABELS.get(text_styles.get(text), ())):
            return None
        start = text.start if text.start is not None else 0
        end = text.end if text.end is not None else len(source)
        if len(source) > 3000 or not 0 <= start <= end <= len(source):
            return None
        if source.startswith("{font=DejaVuSans.ttf}"):
            # Our own overlay uses this prefix deliberately.
            return None
        names = private_names(renpy.store)
        status = None
        category = "story" if text.start is not None else "ui"
        if text_styles.get(text) == "status_text" and "{color=" in template:
            status = status_source(template, source, renpy.store)
            if status is None:
                return None
            parts = [status[0]]
            start, end = 0, len(status[0])
            category = "status"
        elif source in interpolated:
            parts = interpolated[source]
        elif "[" in template:
            parts = resolved_segments(template, source, renpy.store)
        else:
            parts = segments(source, names)
        if parts is None:
            return None
        # A third-party text filter may splice a custom name into another
        # segment after interpolation. Drop the whole job if it still occurs.
        if names and any(segments(part, names) != [part] for part in parts[::2]):
            return None
        groups = visible_segments(parts, start, end)
        if groups is None:
            return None
        before, current = groups
        jobs = {}
        for part in before[::2] + current[::2]:
            part = part.strip()
            if re.search(r"[A-Za-z]", part) and len(part) <= 2400:
                key = job_id(part)
                jobs[key] = {"id": key, "source": part, "category": category}
        if not jobs:
            return None
        seen = time.monotonic()
        active.update(jobs)
        visible[text] = (seen, jobs)
        code = controls.current("language")
        if not code or code == "en" or not controls.state.get("canTranslate") or seen - last_success > 3:
            return None
        pending = controls.pending
        if pending and pending["action"] in (
                "language", "provider", "model", "manualModel", "preset",
                "endpoint", "key", "effort", "auto", "prompt", "glossary", "clear", "resetPrompt"):
            return None
        hits = cache.lookup(jobs, seen)
        # Text buttons default to slow=None. Ren'Py uses the style to decide
        # whether they animate, even on the first render of a new screen.
        slow = text.style.slow_cps if text.slow is None else text.slow
        if slow and len(hits) != len(jobs):
            return None
        available = translations | hits
        translated_before = assembled(before, available, controls.typeset)
        translated_current = (render_status(status, available.get(job_id(status[0])), source, controls.typeset)
                              if status else assembled(current, available, controls.typeset))
        if translated_before is None and translated_current is None:
            return None

        rendered_before = translated_before or "".join(before)
        rendered_current = translated_current or "".join(current)
        translated = rendered_before + rendered_current + ("" if status else source[end:])
        clone_start = len(rendered_before) if text.start is not None else None
        clone_end = len(rendered_before) + len(rendered_current) if text.end is not None else None
        entry = clones.get(text)
        style_key = (code, text.style.prefix, clone_start, clone_end)
        if entry is None or entry[:3] != (translated, text.style, style_key):
            clone = copy(text)
            clone.style = translation_style(text.style, code)
            if text_styles.get(text) == "game_menu_label_text":
                # The original decorative title font has no Cyrillic glyphs.
                clone.style.font = "NotoSans-Medium.ttf"
            clone.text = [translated]
            clone.start, clone.end = clone_start, clone_end
            clone.slow_done = clone.slow_done_time = None
            clone.dirty = True
            entry = (translated, text.style, style_key, clone)
            clones[text] = entry
        return entry[3]

    def set_size(text, size):
        if text.style.size != size:
            text.style.size = size
            text.dirty = True

    def fit_toolbar(box, width, height, at):
        labels = [getattr(button, "_main", None) for button in box.children]
        if not labels or any(label is None or text_styles.get(label) != "quick_button_text"
                             or not label.text or label.text[0] not in QUICK_CAPTIONS for label in labels):
            return
        candidates = [translated_view(label) for label in labels]
        shift = abs(box.style.xoffset or 0)
        # Keep the row inside the center of the framed bar. The school-dream
        # variant also shifts the row right and has less room at that edge.
        limit = max(1, min(width // 2, width - 2 * shift - 16))
        spacing = box.style.spacing or 0
        gaps = (box.style.first_spacing if box.style.first_spacing is not None else spacing)
        fixed_width = gaps + spacing * (len(labels) - 2) if len(labels) > 1 else 0
        fixed_width += sum((button.style.left_padding or 0) + (button.style.right_padding or 0)
                           + (button.style.left_margin or 0) + (button.style.right_margin or 0)
                           for button in box.children)
        displays = [candidate or label for label, candidate in zip(labels, candidates)]
        key = (width, height, limit, fixed_width,
               tuple((display.text[0], label.style.size, display.style.font, display.style.prefix)
                     for label, display in zip(labels, displays)))
        fit = toolbar_fits.get(box)
        if fit is None or fit[0] != key:
            sizes = tuple(label.style.size for label in labels)
            reduction = 0
            if any(candidates):
                probes = [copy(display) for display in displays]
                for probe in probes:
                    probe.style = probe.style.copy()
                    probe.slow = False
                    probe.slow_done = None
                    probe.dirty = True
                for reduction in range(max(sizes)):
                    used = fixed_width
                    for probe, candidate, size in zip(probes, candidates, sizes):
                        set_size(probe, max(1, size - reduction) if candidate is not None else size)
                        used += original_render(probe, width, height, 0, at).get_size()[0]
                    if used <= limit:
                        break
            fit = key, tuple(max(1, size - reduction) if candidate is not None else size
                             for size, candidate in zip(sizes, candidates))
            toolbar_fits[box] = fit
        for label, size in zip(labels, fit[1]):
            if toolbar_sizes.get(label, label.style.size) != size:
                toolbar_sizes[label] = size
                renpy.display.render.invalidate(label)

    def render_box(box, width, height, st, at):
        if box.default_layout == "horizontal":
            previous_rtl = renpy.config.rtl
            try:
                if controls.current("language") in ("ar", "fa", "he"):
                    renpy.config.rtl = True
                fit_toolbar(box, width, height, at)
            except (AttributeError, TypeError, ValueError):
                pass
            finally:
                renpy.config.rtl = previous_rtl
        return original_box_render(box, width, height, st, at)

    def fit_dialogue(text, candidate, width, height, at):
        # Only the actual gameplay dialogue widget has the fixed textbox.
        y = text.style.ypos
        if (text.start is None or type(y) is not int or y < 0
                or renpy.get_widget("say", "what") is not text):
            return None
        store = renpy.store
        box_height = min(height, store.gui.textbox_height)
        toolbar_visible = getattr(store, "quick_menu", True) or getattr(store, "fInSchoolDream", False)
        reserve = DIALOGUE_BOTTOM_RESERVE if toolbar_visible else 4
        limit = max(1, box_height - y - (text.style.yoffset or 0) - reserve)
        key = width, height, limit, text.style.size
        if dialogue_fits.get(candidate) != key:
            candidate.slow = False
            for size in range(text.style.size, 0, -1):
                set_size(candidate, size)
                w, h = original_render(candidate, width, height, 0, at).get_size()
                if w <= width and h <= limit:
                    break
            dialogue_fits[candidate] = key
        return limit

    def render(text, width, height, st, at):
        candidate = None
        source_render = None
        try:
            candidate = translated_view(text)
            if candidate is not None:
                if text.slow is not False:
                    # Advance the original reveal clock and keep its callbacks.
                    # Only the translated copy is returned to the screen.
                    source_render = original_render(text, width, height, st, at)
                old_rtl = renpy.config.rtl
                try:
                    if controls.current("language") in ("ar", "fa", "he"):
                        renpy.config.rtl = True
                    if text_styles.get(text) == "quick_button_text":
                        set_size(candidate, toolbar_sizes.get(text, text.style.size))
                    limit = fit_dialogue(text, candidate, width, height, at)
                    candidate.slow = bool(text.slow)
                    shown_time = st
                    if candidate.slow:
                        source_layout = text.get_layout()
                        if not source_layout or source_layout.max_time <= 0:
                            candidate.slow = False
                        else:
                            layout = candidate.get_layout()
                            if candidate.dirty or layout is None or (layout.width, layout.height) != (source_layout.width, source_layout.height):
                                original_render(candidate, width, height, 0, at)
                                layout = candidate.get_layout()
                            shown_time = min(st / source_layout.max_time, 1) * layout.max_time
                    result = original_render(candidate, width, height, shown_time, at)
                    if limit is not None:
                        w, h = result.get_size()
                        if w > width or h > limit:
                            scale = min(width / max(1, w), limit / max(1, h))
                            result = renpy.display.motion.zoom_render(
                                result, 0, 0, w, h, max(1, int(w * scale)), max(1, int(h * scale)), True)
                    return result
                except Exception:
                    clones.pop(text, None)
                finally:
                    renpy.config.rtl = old_rtl
        except (AttributeError, TypeError, UnicodeError, ValueError):
            if candidate is not None:
                clones.pop(text, None)
        return source_render if source_render is not None else original_render(text, width, height, st, at)

    def worker():
        client = build_opener(ProxyHandler({}))
        while True:
            snapshot = requests.get()
            try:
                request = Request(url, json.dumps(snapshot).encode("utf-8"), {
                    "Content-Type": "application/json", "X-VNRevival-Token": token
                })
                with client.open(request, timeout=1) as response:
                    packet = json.loads(response.read(1024 * 1024).decode("utf-8"))
                replace_queue(responses, packet if isinstance(packet.get("translations"), dict) else None)
            except (OSError, ValueError, AttributeError):
                replace_queue(responses, None)

    def tick():
        nonlocal last_tick, last_success, last_rescan
        now = time.monotonic()
        if now - last_tick < 0.2:
            return
        last_tick = now
        cache_changed = False
        try:
            packet = responses.get_nowait()
        except Empty:
            updated = translations if now - last_success < 3 else {}
            if now - last_success >= 3:
                cache_changed = cache.select(None)
                if controls.update(None):
                    renpy.restart_interaction()
        else:
            updated = packet["translations"] if packet else {}
            cache_changed = cache.select(packet.get("cacheScope") if packet else None)
            if packet is not None:
                last_success = now
            if controls.update(packet):
                renpy.restart_interaction()
        changed = {key for key in set(translations) | set(updated) if translations.get(key) != updated.get(key)}
        if changed:
            translations.clear()
            translations.update(updated)
        rescan = now - last_rescan >= 0.8
        if rescan:
            last_rescan = now
        for view, (seen, jobs) in list(visible.items()):
            expired = now - seen > 1.8
            if expired:
                del visible[view]
            else:
                active.update(jobs)
            if expired or rescan or cache_changed or changed.intersection(jobs):
                renpy.redraw(view, 0)
        prioritized = sorted(active.values(), key=lambda item: item["category"] != "story")
        request = {"jobs": prioritized[:MAX_JOBS]}
        if controls.pending:
            request["command"] = controls.pending
        replace_queue(requests, request)
        active.clear()

    def show_panel():
        # Ren'Py excludes transient screens from its save and rollback snapshots.
        if renpy.get_screen("vn_ravager_overlay") is None:
            renpy.show_screen("vn_ravager_overlay", _transient=True)

    renpy.vn_ravager_controls = controls
    renpy.config.interact_callbacks.append(show_panel)
    character_class.prefix_suffix = prefix
    text_class.__init__ = text_init
    text_class.render = render
    box_class.render = render_box
    renpy.config.periodic_callbacks.append(tick)
    replace_queue(requests, {"jobs": []})
    threading.Thread(target=worker, name="vnrevival-translation", daemon=True).start()
