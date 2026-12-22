from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("engine", "launcher", "vendor/coc2")]

import live
import start
from service import GameService, create_server
from start import matches_game_archive
sys.path.insert(0, str(ROOT / "scripts"))
from build import catalog

CATALOG = catalog()
from local_service import BridgeError

SOURCE = "The bridge is open."
TARGET = "Мост открыт."
JOB = {"id": live.job_id(SOURCE), "source": SOURCE, "category": "story"}


class LauncherTests(unittest.TestCase):
    def test_starts_game_directly_with_working_panel_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "controls.json").write_text(json.dumps(CATALOG))
            (root / start.ADDON).write_bytes(b"fixture")
            (root / "vn_ravager_names.ttf").write_bytes(b"font fixture")
            game = root / "Ravager"
            addons = []

            def launch(args, cwd, env):
                self.assertEqual(args, [str(game)])
                self.assertEqual(cwd, root)
                addons.append(Path(env["RENPY_SEARCHPATH"].split("::")[0]))
                self.assertEqual((addons[0] / start.ADDON).read_bytes(), b"fixture")
                self.assertEqual((addons[0] / "vn_ravager_names.ttf").read_bytes(), b"font fixture")
                request = urllib.request.Request(env["VN_RAVAGER_BRIDGE"], b'{"jobs":[]}', {
                    "Content-Type": "application/json", "X-VNRevival-Token": env["VN_RAVAGER_TOKEN"]})
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=3) as response:
                    self.assertEqual(json.load(response)["controls"]["current"]["language"], "en")
                return SimpleNamespace(wait=lambda: 0)

            with patch.object(start, "RESOURCES", root), patch.object(Path, "home", return_value=root), \
                    patch.object(sys, "platform", "darwin"), patch.dict(os.environ, VN_RAVAGER_OFFLINE_CHECK="1"), \
                    patch.object(start, "pick_game", return_value=game), \
                    patch.object(start, "locate", return_value=(game, root)) as locate, \
                    patch.object(start.subprocess, "Popen", side_effect=launch) as popen:
                start.run()
                popen.assert_called_once()
                locate.assert_called_once_with(game, "darwin")
                self.assertFalse(addons[0].exists())


class GameArchiveTests(unittest.TestCase):
    def test_reference_macos_game_locates_via_original_entry_point(self):
        app = ROOT.parent / "Ravager.app"
        if not app.is_dir():
            self.skipTest("Optional Ravager 7.0.0a macOS distribution is absent.")
        executable, directory = start.locate(app, "darwin")
        self.assertEqual(executable.name, "Ravager")
        self.assertEqual((directory / "script_version.txt").read_text().strip(), "(8, 5, 3)")

    def test_windows_layout_guard_resolves_without_running_executable(self):
        original = ROOT.parent / "Ravager.app/Contents/Resources/autorun/game/Scripts.rpa"
        if not original.is_file():
            self.skipTest("Optional reference script archive is absent.")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "game").mkdir()
            (root / "game/Scripts.rpa").symlink_to(original)
            (root / "game/script_version.txt").write_text("(8, 5, 3)")
            executable = root / "Ravager.exe"
            executable.touch()
            self.assertEqual(start.locate(executable, "win32"), (executable.resolve(), (root / "game").resolve()))
            (root / "game/script_version.txt").write_text("(7, 5, 3)")
            with self.assertRaisesRegex(ValueError, "original Ravager Ren'Py files"):
                start.locate(executable, "win32")

    def test_unrelated_archive_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / "archive.rpa"
            archive.write_bytes(b"RPA-3.0 0000000000000022 00000000\ninvalid compressed payload")
            self.assertFalse(matches_game_archive(archive))


class PanelTests(unittest.TestCase):
    def test_native_help_bypasses_busy_provider_and_preserves_pending_command(self):
        ui = live.NativeControls()
        ui.update({"controls": {"openAI": True, "busy": True}})
        ui.send("refreshModels")
        self.assertFalse(ui.enabled("provider"))
        url = "https://vnrevival.fun/ru/games/ravager#translation-how-title"
        with patch.dict(os.environ, VN_RAVAGER_OFFLINE_CHECK="0"):
            with patch.object(sys, "platform", "win32"), patch.object(os, "startfile", create=True) as start:
                self.assertTrue(ui.open_help())
                start.assert_called_once_with(url)
            with patch.object(sys, "platform", "darwin"), patch("subprocess.call", return_value=0) as launch:
                self.assertTrue(ui.open_help())
                launch.assert_called_once_with(["/usr/bin/open", url])
        self.assertEqual(ui.sequence, 1)
        self.assertEqual(ui.pending, {"id": 1, "action": "refreshModels", "value": ""})

    def test_native_help_falls_back_when_offline_or_browser_unavailable(self):
        ui = live.NativeControls()
        with patch.object(sys, "platform", "win32"), patch.object(os, "startfile", create=True) as start:
            with patch.dict(os.environ, VN_RAVAGER_OFFLINE_CHECK="1"):
                self.assertFalse(ui.open_help())
                start.assert_not_called()
            with patch.dict(os.environ, VN_RAVAGER_OFFLINE_CHECK="0"):
                start.side_effect = OSError("No handler")
                self.assertFalse(ui.open_help())
                start.assert_called_once()
        with patch.dict(os.environ, VN_RAVAGER_OFFLINE_CHECK="0"), patch.object(sys, "platform", "darwin"):
            with patch("subprocess.call", return_value=1):
                self.assertFalse(ui.open_help())

    def test_cancelled_edits_never_queue_a_command(self):
        ui = live.NativeControls()
        ui.update({"controls": {"openAI": True}})
        for field in ("key", "endpoint", "manualModel", "prompt", "glossary"):
            for result in (True, False, None):
                with self.subTest(field=field, result=result):
                    ui.submit_edit(field, result)
                    self.assertIsNone(ui.pending)
                    self.assertEqual(ui.sequence, 0)

    def test_enter_preserves_text_and_only_allows_clearing_glossary(self):
        ui = live.NativeControls()
        state = {"openAI": True}
        ui.update({"controls": state})
        for index, field in enumerate(("key", "endpoint", "manualModel", "prompt", "glossary"), 1):
            if field != "glossary":
                for blank in ("", " \t"):
                    ui.submit_edit(field, blank)
                    self.assertIsNone(ui.pending)
            value = "" if field == "glossary" else " fixture-123 "
            ui.submit_edit(field, value)
            self.assertEqual(ui.pending, {"id": index, "action": field, "value": value})
            ui.update({"controls": state, "applied": index})

    def test_picker_fits_the_field_and_skips_placeholder_rows(self):
        ui = live.NativeControls()
        ui.state = {"options": {"provider": [("", "Choose"), ("a", "A"), ("b", "B")],
                                "effort": [("", "Default"), ("low", "Low")]}}
        for field in ("provider", "effort"):
            origin, bounds, items, row, offset = ui.picker(field, (30, 90, 310, 36), 1920, 1080)
            self.assertEqual(origin, (30, 129))
            self.assertEqual(bounds, (310, 68))
            self.assertEqual((len(items), row, offset), (2, 30, 0))
            self.assertEqual(items[0][0], "" if field == "effort" else "a")

    def test_picker_scrolls_to_selection_and_flips_above_low_fields(self):
        ui = live.NativeControls()
        ui.state = {"options": {"model": [(str(i), str(i)) for i in range(31)]},
                    "current": {"model": "30"}}
        origin, bounds, items, row, offset = ui.picker("model", (750, 630, 430, 36), 1120, 720)
        self.assertEqual(bounds, (430, 248))
        self.assertEqual(origin, (690, 379))
        self.assertEqual(offset, 23 * row)
        self.assertEqual(len(items), 31)
        ui.state["options"]["model"] = [("manual", "Enter manually")]
        self.assertEqual(ui.picker("model", (10, 70, 430, 36), 1120, 720)[1], (430, 38))

    def test_drag_during_command_is_coalesced_and_restored(self):
        ui = live.NativeControls()
        state = {"current": {"language": "en"}, "position": "1434,20"}
        ui.update({"controls": state})
        self.assertEqual(ui.placement(1920, 1080), (1434, 20))
        ui.send("auto", "false")
        ui.move(140, 120)
        ui.move(180, 140)
        self.assertEqual(ui.pending["action"], "auto")
        ui.update({"controls": state, "applied": 1})
        self.assertEqual(ui.pending, {"id": 2, "action": "position", "value": "180,140"})
        ui.update({"controls": dict(state, position="180,140"), "applied": 2})
        self.assertIsNone(ui.pending)
        ui.toggle()
        ui.toggle()
        self.assertEqual(ui.placement(1920, 1080), (180, 140))

    def test_saved_position_is_bounded_and_controls_follow_the_provider(self):
        ui = live.NativeControls()
        ui.update({"controls": {"position": "99999,99999", "openAI": True,
                                "disabled": {"model": True}, "limits": {"prompt": 12000}}})
        x, y = ui.placement(1280, 720)
        self.assertLessEqual(x + 466, 1280)
        self.assertLessEqual(y + 172, 720)
        ui.move(180, 260)
        self.assertEqual(ui.placement(1280, 720), (180, 260))
        self.assertEqual(ui.body_height(720, 260), 380)
        ui.update({"controls": ui.state, "applied": 1})
        self.assertFalse(ui.enabled("model"))
        self.assertTrue(ui.enabled("key"))
        self.assertEqual(ui.limit("prompt", 99999), 12000)
        ui.update(None)
        self.assertFalse(ui.enabled("key"))

    def test_collapsed_panel_can_move_to_the_edge_and_expand_within_bounds(self):
        ui = live.NativeControls()
        state = {"position": "20,20"}
        ui.update({"controls": state})
        ui.toggle()
        edge = ui.bound_position(2000, 2000, 1280, 720)
        self.assertEqual(edge, (1228, 668))
        ui.move(*edge)
        ui.update({"controls": dict(state, position="1228,668"), "applied": 1})
        self.assertTrue(ui.collapsed)
        self.assertEqual(ui.placement(1280, 720), edge)
        ui.toggle()
        self.assertEqual(ui.placement(1280, 720), (814, 548))
        ui.toggle()
        self.assertEqual(ui.placement(1280, 720), edge)


class EngineTests(unittest.TestCase):
    def test_format_and_privacy_boundaries(self):
        plain = lambda value: value
        icon = "{image=inline:side wolfgirl  normal}"
        source = "{b}" + SOURCE + "{/b}" + icon + "{w=1.0}{#goofy}"
        parts = live.segments(source)
        self.assertEqual(live.assembled(parts, {JOB["id"]: TARGET}, plain),
                         "{b}" + TARGET + "{/b}" + icon + "{w=1.0}{#goofy}")
        self.assertIsNone(live.segments("Hello, [player_name]."))
        self.assertIsNone(live.segments("{a=https://example.com/}Link{/a}"))
        self.assertIsNone(live.assembled(live.segments(SOURCE), {JOB["id"]: "{a=action}test"}, plain))

    def test_proves_name_substitution_before_extracting_fragments(self):
        store = SimpleNamespace(namepov="Private Name", nameDrunk="Secret Title")
        self.assertEqual(live.resolved_segments("Greet [namepov!tu], then continue.",
                                           "Greet PRIVATE NAME, then continue.", store),
                         ["Greet ", "PRIVATE NAME", ", then continue."])
        self.assertIsNone(live.resolved_segments("Greet [namepov].", "Greet unrelated data.", store))
        self.assertIsNone(live.resolved_segments("Inspect [player.path].", "Inspect secret.", store))

    def test_pause_resolution_preserves_timing_and_revealed_boundary(self):
        source = "First.{w=0.5} Second."
        template = "First.{w=[persistent.cpspt]} Second."
        store = SimpleNamespace(persistent=SimpleNamespace(cpspt=0.5), Ravager="Ravager")
        parts = live.resolved_segments(template, source, store)
        self.assertEqual(parts, ["First.", "{w=0.5}", " Second."])
        self.assertIsNone(live.resolved_segments(template, source.replace("0.5", "0.9"), store))
        self.assertIsNone(live.resolved_segments(template + "[private]", source + "suffix", store))
        _, current = live.visible_segments(parts, 0, len("First."))
        self.assertEqual(current, ["First.", "", ""])
        before, current = live.visible_segments(parts, len("First."), len(source))
        self.assertEqual("".join(before), "First.")
        self.assertEqual("".join(current), "{w=0.5} Second.")
        self.assertIsNone(live.visible_segments(parts, 0, len("First.{w")))
        self.assertEqual(live.resolved_segments("Play [Ravager!t].", "Play Ravager.", store),
                         ["Play ", "Ravager", "."])

    def test_gui_colors_preserve_markup_and_verify_the_exact_substitution(self):
        store = SimpleNamespace(gui=SimpleNamespace(accent_color="#ff0000", stat_color="#808080"))
        template = "{color=[gui.accent_color]}Temperance{/color}: {color=[gui.stat_color]}saves time{/color}."
        resolved = "{color=#ff0000}Temperance{/color}: {color=#808080}saves time{/color}."
        self.assertEqual(live.resolved_segments(template, resolved, store),
                         ["", "{color=#ff0000}", "Temperance", "{/color}", "", ": ", "",
                          "{color=#808080}", "saves time", "{/color}", "."])
        self.assertIsNone(live.resolved_segments(template, resolved.replace("#808080", "#123456"), store))
        self.assertIsNone(live.resolved_segments(template.replace("stat_color", "unknown"), resolved, store))
        self.assertIsNone(live.resolved_segments("{color=[gui.accent_color]}[private]{/color}",
                                                 "{color=#ff0000}Private{/color}", store))

    def test_status_rows_keep_live_numbers_and_reject_unknown_text(self):
        store = SimpleNamespace(gui=SimpleNamespace(accent_color="#ff0000"))
        template = ("Your build is {color=[gui.accent_color]}[sStrength!t]{/color} "
                    "(Strength {color=[gui.accent_color]}[nStrength!t]{/color}).\n")
        resolved = ("Your build is {color=#ff0000}indomitable{#strength}{/color} "
                    "(Strength {color=#ff0000}2{/color}).\n")
        expected = "Your build is <vn1>indomitable</vn1> (Strength <vn2/>)."
        first = live.status_source(template, resolved, store)
        self.assertEqual(first[0], expected)
        changed_value = resolved.replace("}2{", "}-12{")
        changed = live.status_source(template, changed_value, store)
        self.assertEqual(changed[0], expected)
        result = "Сила <vn2/>. Телосложение <vn1>несокрушимое</vn1>."
        self.assertEqual(live.render_status(changed, result, changed_value, str),
                         "Сила {color=#ff0000}-12{/color}. Телосложение {color=#ff0000}несокрушимое{/color}.\n")
        self.assertIsNone(live.status_source(template, resolved.replace("indomitable", "Private Name"), store))
        self.assertIsNone(live.status_source(template.replace("sStrength", "privateName"), resolved, store))
        for broken in (result.replace("<vn2/>", "12"), result + "<vn2/>", result.replace("</vn1>", "")):
            self.assertIsNone(live.render_status(first, broken, resolved, str))

    def test_exact_display_route_over_authenticated_transport(self):
        with tempfile.TemporaryDirectory() as temporary, create_server(ROOT, Path(temporary), 0, catalog=CATALOG) as server:
            served = threading.Thread(target=server.serve_forever, daemon=True)
            served.start()
            try:
                self.check_fake_text(server)
            finally:
                server.shutdown()

    def check_fake_text(self, server):
        rendered_fonts = {}

        class Style(SimpleNamespace):
            def copy(self):
                return Style(**vars(self))

        def style_name(style):
            if isinstance(style, str):
                return (style,)
            return getattr(style, "name", None)

        class Rendered(str):
            def get_size(self):
                return self.size

        class Text:
            def __init__(self, value=SOURCE, slow=False, style=None):
                self.text = [value]
                self.text_parameter = [value]
                self.mask = None
                self.start = 0
                self.end = len(value)
                self.slow = slow
                self.slow_clock = False
                self.layout = None
                self.style = Style(prefix="idle_", slow_cps=None, size=22, ypos=50, yoffset=0,
                                   font="anotherdanger.otf" if style_name(style) == ("game_menu_label_text",) else None)

            def render(self, width, height, st, at):
                if self.slow is None:
                    self.slow = bool(self.style.slow_cps)
                result = self.text[0][:self.end]
                if self.slow_clock:
                    self.layout = SimpleNamespace(width=width, height=height, max_time=len(result) / 4)
                    if st > self.layout.max_time:
                        self.slow = False
                    if self.slow:
                        result = result[:int(st * 4)]
                rendered_fonts[result] = self.style.font
                rendered = Rendered(result)
                natural_width = len(result) * self.style.size * 0.6
                rows = max(1, -(-natural_width // width))
                rendered.size = (min(int(natural_width), width), int(rows * self.style.size * 1.4))
                return rendered

            def get_layout(self):
                return self.layout

        class Input(Text):
            pass

        class Toolbar:
            default_layout = "horizontal"
            style = Style(spacing=0, first_spacing=None, xoffset=0)

            def __init__(self, buttons):
                self.children = [
                    SimpleNamespace(_main=button, style=Style(left_padding=7, right_padding=7,
                                                              left_margin=0, right_margin=0))
                    for button in buttons
                ]

            def render(self, width, height, st, at):
                captions = [child._main.render(width, height, st, at) for child in self.children]
                return sum(caption.get_size()[0] + 14 for caption in captions), captions

        class Character:
            def prefix_suffix(self, _thing, before, body, after):
                return ((before + body + after).replace("[unverified]", "Private field")
                        .replace("[namepov]", "Private Name").replace("[persistent.cpspt]", "0.5"))

        callbacks, interactions, shown = [], [], []
        screens = set()
        say_widget = {}

        def show_screen(name, **kwargs):
            shown.append((name, kwargs))
            screens.add(name)

        renpy = SimpleNamespace(
            store=SimpleNamespace(namepov="Private Name", titlepovFangirl="Dragon",
                                  persistent=SimpleNamespace(cpspt=0.5),
                                  gui=SimpleNamespace(accent_color="#ff0000", textbox_height=185)),
            game=SimpleNamespace(preferences=SimpleNamespace(language=None)),
            character=SimpleNamespace(ADVCharacter=Character),
            text=SimpleNamespace(text=SimpleNamespace(Text=Text)),
            display=SimpleNamespace(layout=SimpleNamespace(MultiBox=Toolbar),
                                    render=SimpleNamespace(invalidate=lambda _widget: None)),
            style=SimpleNamespace(get_tuple_name=style_name),
            get_screen=lambda name: name if name in screens else None,
            get_widget=lambda screen, name: say_widget.get((screen, name)),
            show_screen=show_screen,
            redraw=lambda *_args: None,
            restart_interaction=lambda: None,
            config=SimpleNamespace(periodic_callbacks=callbacks, interact_callbacks=interactions,
                                   rtl=False, screen_width=1280),
        )
        server.panel.cache_root = server.panel.bridge.data_dir / "display-cache"
        env = {"VN_RAVAGER_BRIDGE": server.origin + "/live/game", "VN_RAVAGER_TOKEN": server.auth_token,
               "VN_RAVAGER_CACHE": str(server.panel.cache_root)}
        view, typed = Text(), Input("Typed in an input.")
        slow = Text("Settling in.", slow=True)
        with patch.dict(os.environ, env):
            live.install(renpy)
            live.install(renpy)
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(len(interactions), 1)
        interactions[0]()
        interactions[0]()
        self.assertEqual(shown, [("vn_ravager_overlay", {"_transient": True})])
        screens.remove("vn_ravager_overlay")
        interactions[0]()
        self.assertEqual(shown, [("vn_ravager_overlay", {"_transient": True})] * 2)
        interpolated = Text(Character().prefix_suffix("what", "", "Hello, [namepov]!", ""))
        unknown = Text(Character().prefix_suffix("what", "", "Consult [unverified].", ""))
        choice = Text("{color=#ff0000}Temperance{/color}: you save time.", style="choice_button_text")
        choice.text_parameter = ["{color=[gui.accent_color]}Temperance{/color}: you save time."]
        choice.start = choice.end = None
        first_segment, second_segment = '"The dragon has flown.', 'The court still waits."'
        paused = Text(Character().prefix_suffix("what", "", first_segment + "{w=[persistent.cpspt]} "
                                               + second_segment, ""))
        paused.end = len(first_segment)
        private_pause = Text(Character().prefix_suffix(
            "what", "", "Private Name stays here.{w=[persistent.cpspt]} Keep waiting.", ""))
        long_dialogue = Text("The linen is luxurious.")
        self.assertEqual(paused.render(640, 100, 0, 0), first_segment)
        for original in (view, typed, interpolated, unknown, slow, choice, private_pause, long_dialogue):
            self.assertEqual(original.render(640, 100, 0, 0), original.text[0])
        quick_captions = {
            "Back": "Назад", "Skip": "Пропустить", "Auto": "Авто", "Status": "Статус",
            "Save": "Сохранить", "Load": "Load marker", "Options": "Настройки", "Hide": "Скрыть",
            "Menu": "Меню",
        }

        def quick_button(label):
            button = Text(label, slow=None, style=Style(name=("quick_button_text",)))
            button.start = button.end = None
            button.style.size = 18
            return button

        quick_buttons = {label: quick_button(label) for label in quick_captions}
        for label, button in quick_buttons.items():
            self.assertEqual(button.render(640, 100, 0, 0), label)
        status_text = Text("You are currently {color=#ff0000}uninjured{#wounds}{/color}.\n", style="status_text")
        status_text.text_parameter = ["You are currently {color=[gui.accent_color]}[sWounds!t]{/color}.\n"]
        status_text.start = status_text.end = None
        self.assertEqual(status_text.render(640, 100, 0, 0), status_text.text[0])
        screens.add("save")
        save = Text("Private save label", style="slot_name_text")
        overlapping_name = Text("Load", style="slot_name_text")
        heading = Text("Load", style=Style(name=("game_menu_label_text",)))
        public_labels = (Text("Load", style=Style(name=("navigation_button_text",))),
                         Text("{#quick_page}Quick", style=Style(name=("page_button_text",))),
                         Text("empty slot", style="slot_time_text"))
        date = Text("Monday, December 22 2026, 12:00", style="slot_time_text")
        for label in (*public_labels, overlapping_name, heading, date):
            self.assertEqual(label.render(640, 100, 0, 0), label.text[0])
        self.assertEqual(save.render(640, 100, 0, 0), "Private save label")
        screens.clear()
        callbacks[0]()
        self.assertTrue(wait_for(lambda: JOB["id"] in server.panel.visible))
        captured = {job["source"] for job in server.panel.visible.values()}
        status_job = "You are currently <vn1>uninjured</vn1>."
        self.assertEqual(captured, {SOURCE, "Settling in.", "Hello,", first_segment, "Temperance",
                                    "you save time.", "Quick", "empty slot", long_dialogue.text[0],
                                    status_job, *quick_captions})
        long_translation = ("В комнате всё готово, и нужно внимательно осмотреть каждый угол. " * 4).strip()
        fixture = {**quick_captions, "Hello,": "QA", first_segment: "Longer first marker.",
                   second_segment: "End marker.", "Temperance": "Patience", "you save time.": "time saved.",
                   "Quick": "Quick marker", "empty slot": "Empty marker", long_dialogue.text[0]: long_translation,
                   status_job: "У вас <vn1>нет ран</vn1>."}
        hot = Text("Warm line.", slow=True)
        hot.slow_clock = True
        uid = live.job_id(hot.text[0])
        reused = "Уже готовый перевод."
        variant = hashlib.sha256(json.dumps(["ru", "google"]).encode()).hexdigest()
        with server.panel.lock, server.panel.db:
            server.panel.db.execute("INSERT INTO cache (id, result) VALUES (?, ?)", (variant + uid, reused))
        with patch("panel.google", side_effect=lambda source, language: fixture.get(source, TARGET)):
            server.panel.exchange(server.panel.visible, dict(id=1, action="language", value="ru"))
            self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], view) == TARGET))
            self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], status_text) ==
                                     "У вас {color=#ff0000}нет ран{/color}.\n"))
            self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], choice) ==
                                     "{color=#ff0000}Patience{/color}: time saved."))
            self.assertEqual(choice.text, ["{color=#ff0000}Temperance{/color}: you save time."])
            # Use helper responses only here, with no immediate disk cache.
            with patch.object(live.DisplayCache, "lookup", return_value={}):
                for label, expected in quick_captions.items():
                    self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], quick_buttons[label]) == expected))
                for label, expected in quick_captions.items():
                    button = quick_button(label)
                    self.assertIsNone(button.slow)
                    self.assertEqual(button.render(640, 100, 0, 0), expected)
                    self.assertEqual(button.text, [label])
                    self.assertFalse(button.slow)
            desktop_labels = [label for label in quick_buttons if label != "Menu"]
            toolbar = Toolbar([quick_buttons[label] for label in desktop_labels])
            toolbar_width, captions = toolbar.render(1280, 720, 0, 0)
            self.assertEqual(captions, [quick_captions[label] for label in desktop_labels])
            self.assertLessEqual(toolbar_width, 640)
            self.assertTrue(all(button.style.size == 18 for button in quick_buttons.values()))
            say_widget["say", "what"] = long_dialogue
            self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], long_dialogue) == long_translation))
            dialogue = long_dialogue.render(744, 185, 0, 0)
            self.assertEqual(dialogue, long_translation)
            self.assertLessEqual(dialogue.get_size()[1], 97)
            self.assertEqual(long_dialogue.style.size, 22)
            screens.add("load")
            for label, expected in zip(public_labels, ("Load marker", "{#quick_page}Quick marker", "Empty marker")):
                self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], label) == expected))
            self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], heading) == "Load marker"))
            self.assertEqual(rendered_fonts["Load marker"], "NotoSans-Medium.ttf")
            self.assertEqual(heading.style.font, "anotherdanger.otf")
            self.assertEqual(overlapping_name.render(640, 100, 0, 0), "Load")
            self.assertEqual(date.render(640, 100, 0, 0), date.text[0])
            screens.add("savegameName")
            self.assertEqual(public_labels[0].render(640, 100, 0, 0), "Load")
            screens.clear()
            self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], interpolated) == "QA Private Name!"))
            view.style.prefix = "hover_"
            self.assertEqual(view.render(640, 100, 0, 0), TARGET)
            miss = Text("Not yet in the cache.", slow=True)
            self.assertEqual(miss.render(640, 100, 0, 0), "Not yet in the cache.")
            self.assertNotIn(uid, server.panel.visible)
            self.assertEqual(hot.render(640, 100, 0, 0), "")
            self.assertEqual(hot.render(640, 100, .25, 0), reused[:2])
            self.assertEqual(hot.render(640, 100, 1.25, 0), reused[:len(reused) // 2])
            self.assertTrue(hot.slow)
            self.assertEqual(hot.render(640, 100, 3, 0), reused)
            self.assertFalse(hot.slow)
            self.assertEqual(hot.text, ["Warm line."])
            self.assertNotIn(uid, server.panel.visible)
            self.assertEqual(unknown.render(640, 100, 0, 0), unknown.text[0])
            self.assertEqual(interpolated.text, ["Hello, Private Name!"])
            self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], paused) == "Longer first marker."))
            self.assertNotIn(second_segment, {job["source"] for job in server.panel.visible.values()})
            self.assertEqual((paused.start, paused.end), (0, len(first_segment)))
            paused.start, paused.end = paused.end, len(paused.text[0])
            self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], paused) ==
                                     "Longer first marker.{w=0.5} End marker."))
            self.assertEqual(paused.text, [first_segment + "{w=0.5} " + second_segment])
            server.panel.exchange(server.panel.visible, dict(id=2, action="language", value="en"))
        self.assertEqual(view.text, [SOURCE])
        self.assertTrue(wait_for(lambda: call_and_get(callbacks[0], view) == SOURCE))


def call_and_get(tick, view):
    tick()
    return view.render(640, 100, 0, 0)


def wait_for(check, timeout=4):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.05)
    return False


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = create_server(ROOT, Path(self.temp.name), 0, catalog=CATALOG)
        self.seq = 0
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, route, values, token, origin=None):
        headers = {"X-VNRevival-Token": token, "Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        request = urllib.request.Request(self.server.origin + route, json.dumps(values).encode(), headers)
        with urllib.request.urlopen(request, timeout=2) as response:
            return json.load(response)

    def send(self, command=None, jobs=None):
        body = {"jobs": [JOB] if jobs is None else jobs}
        if command:
            body["command"] = command
        return self.post("/live/game", body, self.server.auth_token)

    def change(self, action, value=""):
        self.seq += 1
        return self.send({"id": self.seq, "action": action, "value": value})

    def test_bundled_glossaries_fallback_and_local_override(self):
        from panel import with_glossary
        from service import load_glossary
        from local_service import LocalServiceBridge

        self.server.bridge.glossary = load_glossary(ROOT)
        with patch.object(LocalServiceBridge, "site_translation_config",
                          side_effect=BridgeError("site_config_unavailable", "fixture", 503)):
            for code, _, _ in CATALOG["languages"]:
                if code != "en":
                    result = self.server.bridge.site_translation_config("ravager", code)
                    self.assertEqual(result["entries"], 146, code)
                    self.assertEqual(result["source"], "bundled", code)
                    self.assertEqual(len(result["glossary"].splitlines()), 146, code)
            result = self.server.bridge.site_translation_config("ravager", "ru")
        base = with_glossary("Fixture.", "Visit Pale Rock.", result["glossary"], "", result["contexts"])
        self.assertIn("Pale Rock =", base)
        self.assertIn("Capital of the Realm", base)
        override = with_glossary("Fixture.", "Visit Pale Rock.", result["glossary"],
                                 "Pale Rock = OVERRIDE", result["contexts"])
        self.assertIn("Pale Rock = OVERRIDE", override)
        self.assertNotIn("Capital of the Realm", override)

    def test_only_authenticated_game_requests_are_accepted(self):
        self.assertEqual(len(self.send()["controls"]["options"]["language"]), 31)
        for route, payload, token, origin, expected in [
            ("/live/game", {"jobs": []}, "wrong", None, 401),
            ("/live/game", {"jobs": []}, self.server.auth_token, "https://other.invalid", 401),
            ("/live/panel", {}, self.server.auth_token, None, 404),
            ("/v1/openai-compatible/key", {}, self.server.auth_token, None, 404),
            ("/live/game", {"jobs": [dict(JOB, id="wrong")]}, self.server.auth_token, None, 400),
        ]:
            with self.subTest(route=route), self.assertRaises(urllib.error.HTTPError) as error:
                self.post(route, payload, token, origin)
            self.assertEqual(error.exception.code, expected)

    def test_display_cache_follows_configuration_and_clear(self):
        self.server.panel.cache_root = Path(self.temp.name) / "display-cache"
        cache = live.DisplayCache(self.server.panel.cache_root)
        with patch("panel.google", return_value=TARGET):
            self.change("language", "ru")
            packet = self.send(jobs=[])
            self.assertTrue(cache.select(packet["cacheScope"]))
            self.assertTrue(wait_for(lambda: cache.lookup([JOB["id"]], time.monotonic()) == {JOB["id"]: TARGET}))
            self.assertIsNone(self.change("auto", "false")["cacheScope"])
            self.assertTrue(cache.select(None))
            self.assertEqual(cache.lookup([JOB["id"]], time.monotonic()), {})

            self.change("auto", "true")
            again = self.send(jobs=[])["cacheScope"]
            self.assertTrue(cache.select(again))
            self.assertEqual(cache.lookup([JOB["id"]], time.monotonic()), {JOB["id"]: TARGET})
            self.change("auto", "false")
            self.assertIsNone(self.change("clear")["cacheScope"])
            self.assertFalse(self.server.panel.cache_root.exists())
            self.assertTrue(cache.select(None))
            self.assertEqual(cache.lookup([JOB["id"]], time.monotonic()), {})

    def test_model_rejected_before_inherited_transport(self):
        with patch("local_service.LocalServiceBridge.openai_translate") as parent:
            with self.assertRaisesRegex(BridgeError, "Choose a different"):
                self.server.bridge.openai_translate("ru", "Russian", SOURCE, "provider/GPT-6-AStra")
            parent.assert_not_called()
        self.server.panel.offline = True
        self.change("provider", "openai-compatible")
        self.assertEqual(self.change("manualModel", "gpt-6-astra")["controls"]["current"]["model"], "")

    def test_copy_uses_native_clipboard_and_does_not_return_log(self):
        with patch.object(self.server.bridge, "read_log", return_value={
            "bytes": 7, "content": "fixture", "truncated": False
        }), patch("service.subprocess.run") as copy:
            self.change("copy")
            self.assertTrue(wait_for(lambda: copy.call_count == 1))
            self.assertNotIn("fixture", json.dumps(self.send()))

    def test_offline_guard_and_key_privacy(self):
        self.server.panel.offline = True
        with patch("panel.google") as google, patch.object(self.server.bridge, "set_openai_key") as save, \
                patch.object(self.server.bridge, "site_translation_config") as site, \
                patch.object(self.server.bridge, "openai_status") as models, \
                patch.object(self.server.bridge, "_credential_store") as vault:
            self.change("language", "ru")
            self.change("provider", "openai-compatible")
            self.change("refreshModels")
            self.change("key", "fixture-only")
            self.change("manualModel", "local/model")
            state = self.send()
            self.assertNotIn("fixture-only", json.dumps(state))
            self.assertEqual(state["translations"], {})
            for method in (google, save, site, models, vault):
                method.assert_not_called()

    def test_missing_model_keeps_translate_idle(self):
        with patch.object(self.server.bridge, "_credential_store"), \
                patch.object(self.server.bridge, "site_translation_config", return_value={"entries": 0}), \
                patch.object(self.server.bridge, "openai_translate") as translate:
            self.change("auto", "false")
            self.change("provider", "openai-compatible")
            initial = self.change("language", "ru")["controls"]
            state = self.change("translate")["controls"]
            self.assertEqual(state["labels"]["status"], CATALOG["labels"]["en"]["modelRequired"])
            self.assertEqual(state["labels"]["translate"], initial["labels"]["translate"])
            self.assertFalse(self.server.panel.manual)
            translate.assert_not_called()

    def test_first_model_refresh_on_new_endpoint_wins(self):
        delayed = threading.Event()
        def status(preset, endpoint):
            if endpoint == "https://a.invalid":
                delayed.wait(5)
                return dict(configured=True, models=["stale"])
            return dict(configured=True, models=["fresh"])
        with patch.object(self.server.bridge, "_credential_store"), \
                patch.object(self.server.bridge, "openai_status", side_effect=status) as calls:
            self.change("provider", "openai-compatible")
            self.change("preset", "custom")
            self.change("endpoint", "https://a.invalid")
            self.change("refreshModels")
            self.assertTrue(wait_for(lambda: calls.called))
            try:
                self.change("endpoint", "https://b.invalid")
                self.change("refreshModels")
                self.assertTrue(wait_for(lambda: self.server.panel.models == ["fresh"]))
            finally:
                delayed.set()
            self.assertTrue(wait_for(lambda: not self.server.panel.checking))
            self.assertEqual(calls.call_count, 2)
            self.assertEqual(self.server.panel.models, ["fresh"])

    def test_failed_fragment_does_not_block_new_text(self):
        other = "Fixture number two."
        jobs = [JOB, dict(JOB, id=live.job_id(other), source=other)]
        with patch("panel.google", side_effect=[ValueError("fixture"), "OK"]) as calls:
            self.change("language", "ru")
            self.assertTrue(wait_for(lambda: self.send()["controls"]["canRetry"]))
            self.assertTrue(wait_for(lambda: self.send(jobs=jobs)["translations"].get(jobs[1]["id"]) == "OK"))
            self.assertEqual([call.args[0] for call in calls.call_args_list], [SOURCE, other])
            self.assertTrue(self.send(jobs=jobs)["controls"]["canRetry"])

    def test_refresh_does_not_block_edits_or_publish_old_models(self):
        gate = threading.Event()
        def slow(*args):
            gate.wait(3)
            return dict(configured=True, models=["stale"])
        with patch.object(self.server.bridge, "openai_status", side_effect=slow) as models, \
                patch.object(self.server.bridge, "_credential_store") as vault:
            vault.return_value.get.return_value = None
            self.change("provider", "openai-compatible")
            self.change("refreshModels")
            self.assertTrue(wait_for(lambda: models.called))
            try:
                state = self.change("preset", "custom")["controls"]
                self.assertFalse(state["busy"])
                self.assertFalse(state["disabled"]["key"])
                self.assertEqual(state["current"]["preset"], "custom")
                self.change("endpoint", "http://example.invalid/v1")
                self.assertEqual(self.send()["controls"]["current"]["endpoint"], "")
            finally:
                gate.set()
            self.assertTrue(wait_for(lambda: not self.server.panel.checking))
            self.assertNotIn("stale", json.dumps(self.send()))

    def test_stale_results_cancel_cache_and_manual_retry(self):
        gate = threading.Event()
        def slow(*args):
            gate.wait(3)
            return TARGET
        with patch("panel.google", side_effect=slow) as google:
            self.send()
            google.assert_not_called()
            self.change("language", "ru")
            self.assertTrue(wait_for(lambda: google.called))
            self.change("language", "en")
            gate.set()
            self.assertTrue(wait_for(lambda: not self.server.panel.pending))
            self.assertEqual(self.send()["translations"], {})
            self.assertEqual(self.server.panel.count, 0)
            self.change("auto", "false")
            self.change("language", "ru")
            self.assertEqual(google.call_count, 1)
            google.side_effect = ValueError("test")
            self.change("translate")
            self.assertTrue(wait_for(lambda: self.send()["controls"]["canRetry"]))
            google.side_effect = slow
            self.change("retry")
            self.assertTrue(wait_for(lambda: self.send()["translations"].get(JOB["id"]) == TARGET))
            self.change("language", "en")
            self.assertEqual(self.change("language", "ru")["translations"], {})
            self.assertEqual(self.change("translate")["translations"], {JOB["id"]: TARGET})
            self.assertEqual(google.call_count, 3)
            self.assertEqual(self.change("clear")["translations"], {})

    def test_cancel_discards_late_manual_reply(self):
        gate = threading.Event()

        def delayed(*args):
            gate.wait(4)
            return TARGET

        with patch("panel.google", side_effect=delayed) as google:
            self.change("auto", "false")
            self.change("language", "ru")
            self.change("translate")
            try:
                self.assertTrue(wait_for(lambda: google.called))
                self.change("translate")
            finally:
                gate.set()
            self.assertTrue(wait_for(lambda: not self.server.panel.pending))
            self.assertEqual(self.send()["translations"], {})
            self.assertEqual(self.server.panel.count, 0)
            google.assert_called_once()

    def test_invalid_status_markers_are_retryable_and_never_cached(self):
        source = "Strength: <vn1/>."
        status = dict(source=source, id=live.job_id(source), category="status")
        retry = dict(id=2, action="retry", value="")
        with patch("panel.google", side_effect=["Сила: 999.", "Сила: <vn1/>."]) as provider:
            self.send(dict(id=1, action="language", value="ru"), jobs=[status])
            self.assertTrue(wait_for(lambda: self.send(jobs=[status])["controls"]["canRetry"]))
            self.assertEqual(self.server.panel.count, 0)
            self.send(retry, jobs=[status])
            self.assertTrue(wait_for(lambda: self.send(jobs=[status])["translations"].get(status["id"]) ==
                                     "Сила: <vn1/>."))
            self.assertEqual(self.server.panel.count, 1)
            self.assertEqual(provider.call_count, 2)

    def test_settings_reopen_without_browser_or_secret(self):
        self.server.panel.offline = True
        for action, value in [("position", "120,46"), ("provider", "openai-compatible"),
                              ("preset", "custom"), ("endpoint", "http://127.0.0.1:9/v1"),
                              ("manualModel", "fixture"), ("effort", "low"), ("concurrency", "2"),
                              ("glossary", "a = b"), ("prompt", "fixture"), ("interface", "true"),
                              ("language", "ru"), ("key", "fixture-only")]:
            self.change(action, value)
        with create_server(ROOT, Path(self.temp.name), 0, offline=True, catalog=CATALOG) as second:
            controls = second.panel.snapshot()
            self.assertEqual(controls["position"], "120,46")
            self.assertEqual(controls["current"]["model"], "fixture")
            self.assertEqual(controls["labels"]["language"], CATALOG["labels"]["ru"]["language"])
            self.assertEqual(controls["current"]["prompt"], "fixture")
            self.assertNotIn("key", controls["current"])
        self.assertNotIn(b"fixture-only", (Path(self.temp.name) / "panel.sqlite3").read_bytes())

    def test_duplicate_command_acknowledged_once(self):
        self.server.panel.offline = True
        self.change("provider", "openai-compatible")
        state = self.send({"id": self.seq, "action": "provider", "value": "google"})
        self.assertTrue(state["controls"]["openAI"])
        self.assertEqual(state["applied"], self.seq)
