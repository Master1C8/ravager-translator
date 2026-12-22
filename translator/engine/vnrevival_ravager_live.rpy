# coding: utf-8

init python:
    def vn_ravager_caption(value):
        return renpy.vn_ravager_controls.caption(value)

    def vn_ravager_send(action, value=""):
        renpy.vn_ravager_controls.send(action, value)

    def vn_ravager_toggle():
        renpy.vn_ravager_controls.toggle()

    def vn_ravager_expand_focused():
        panel = renpy.get_widget("vn_ravager_overlay", "vn_ravager_drag", base=True)
        if panel is not None and panel is renpy.display.focus.get_focused():
            vn_ravager_toggle()
            renpy.restart_interaction()
            raise renpy.IgnoreEvent()

    def vn_ravager_option_caption(field, code, value):
        if field == "language":
            glyph = renpy.vn_ravager_controls.language_glyph(code)
            if glyph:
                return (u"{alt}" + vn_ravager_caption(value) + u"{/alt}"
                        u"{noalt}{font=vn_ravager_names.ttf}" + glyph + u"{/font}{/noalt}")
        return vn_ravager_caption(vn_ravager_short(value, 41))

    def vn_ravager_edit(field, title, limit):
        ui = renpy.vn_ravager_controls
        secret = field == "key"
        payload = renpy.invoke_in_new_context(
            renpy.input, title, default="" if secret or field == "manualModel" else ui.current(field),
            length=ui.limit(field, limit), screen="vn_ravager_input", mask="*" if secret else None, exclude="",
            show_compact=field not in ("prompt", "glossary"))
        ui.submit_edit(field, payload)

    def vn_ravager_save_input():
        box = renpy.get_widget("vn_ravager_input", "input", base=True)
        if box is not None:
            return box.content

    def vn_ravager_help():
        if renpy.vn_ravager_controls.open_help():
            renpy.notify("Opening the model guide in your browser…")
        else:
            renpy.show_screen("vn_ravager_help_error", _transient=True)

    def vn_ravager_open_picker(field):
        screen = "vn_ravager_advanced" if field in ("effort", "concurrency") else "vn_ravager_overlay"
        button = renpy.get_widget(screen, "vn_ravager_" + field, base=True)
        # Read the rendered rectangle before the modal takes focus.
        for focus in renpy.display.focus.focus_list:
            if focus.widget is button and focus.x is not None:
                anchor = (focus.x, focus.y, focus.w, focus.h)
                if field == "model":
                    renpy.vn_ravager_controls.send("refreshModels")
                renpy.show_screen("vn_ravager_picker", field=field, anchor=anchor, _transient=True)
                return

    def vn_ravager_choose(field, value):
        ui = renpy.vn_ravager_controls
        if field == "model" and value == ui.options("model")[-1][0]:
            vn_ravager_edit("manualModel", "Model ID", 512)
        else:
            ui.send(field, value)

    def vn_ravager_dragged(drags, drop):
        panel = drags[0]
        renpy.vn_ravager_controls.move(panel.x, panel.y)
        renpy.restart_interaction()

    def vn_ravager_drag_bounds(x, y):
        return renpy.vn_ravager_controls.bound_position(x, y, config.screen_width, config.screen_height)

    def vn_ravager_short(value, limit=37):
        return value if len(value) <= limit else value[:limit - 1] + u"…"

style vn_ravager_frame is frame:
    background Frame("vn_ravager_panel.png", 18, 18)
    padding (16, 14, 16, 14)

style vn_ravager_button is button:
    background Frame("vn_ravager_button.png", 10, 10)
    hover_background Frame("vn_ravager_hover.png", 10, 10)
    selected_background Solid("#5c5149")
    insensitive_background Frame("vn_ravager_select.png", 10, 10)
    padding (10, 6, 10, 6)
    yminimum 36

style vn_ravager_button_text is button_text:
    shaper "harfbuzz"
    font "DejaVuSans.ttf"
    size 18
    color "#f3ebe0"
    hover_color "#d9a567"
    insensitive_color "#98848f"
    yalign .5
    outlines []

style vn_ravager_label is default:
    shaper "harfbuzz"
    font "DejaVuSans.ttf"
    size 17
    color "#c4b9ae"
    outlines []

style vn_ravager_edit_text is vn_ravager_label:
    color "#f3ebe0"
    size 20
    caret Solid("#f8d491", xsize=2, ysize=24)

style vn_ravager_token_text is vn_ravager_edit_text:
    # Keys, endpoints and model IDs can fill several lines without spaces.
    language "anywhere"
    layout "greedy"

style vn_ravager_link is vn_ravager_button:
    background None
    padding (3, 2, 3, 2)
    yminimum 26

style vn_ravager_link_text is vn_ravager_button_text:
    size 16
    color "#d9a567"

screen vn_ravager_overlay():
    zorder 110
    style_prefix "vn_ravager"
    $ ready = renpy.vn_ravager_controls.enabled("provider")
    $ auto = renpy.vn_ravager_controls.state.get("auto", True)
    $ collapsed = renpy.vn_ravager_controls.collapsed
    $ origin = renpy.vn_ravager_controls.placement(config.screen_width, config.screen_height)
    if ready:
        key "ctrl_shift_K_t" action Function(vn_ravager_send, "translate")
    if collapsed:
        key "button_select" action vn_ravager_expand_focused capture False
    drag:
        id "vn_ravager_drag"
        drag_name "vn_ravager_panel"
        pos origin
        drag_handle ((0, 0, 52, 52) if collapsed else (0, 0, 119, 59))
        drag_offscreen vn_ravager_drag_bounds
        droppable False
        dragged vn_ravager_dragged
        clicked (Function(vn_ravager_toggle) if collapsed else None)
        if collapsed:
            frame:
                style "vn_ravager_button"
                padding (0, 0, 0, 0)
                xysize (52, 52)
                text vn_ravager_caption("+") style "vn_ravager_button_text" size 29 align (.5, .5)
        else:
            frame:
                xsize 466
                padding (2, 2, 2, 2)
                frame:
                    background None
                    xsize 462
                    vbox:
                        spacing 9
                        hbox:
                            spacing 8
                            text vn_ravager_caption(u"⠿ " + renpy.vn_ravager_controls.label("language", "Language")) style "vn_ravager_label" size 15 xsize 96 yalign .5
                            textbutton (vn_ravager_option_caption("language", renpy.vn_ravager_controls.current("language"), renpy.vn_ravager_controls.selected_label("language", "English")) + vn_ravager_caption(u"  ▾")):
                                id "vn_ravager_language"
                                background Frame("vn_ravager_select.png", 10, 10)
                                xsize 279
                                sensitive ready
                                action Function(vn_ravager_open_picker, "language")
                            textbutton vn_ravager_caption(u"−"):
                                id "vn_ravager_collapse"
                                xsize 39
                                text_size 23
                                action Function(vn_ravager_toggle)
                        viewport:
                            yfill False
                            ymaximum renpy.vn_ravager_controls.body_height(config.screen_height, origin[1])
                            mousewheel True
                            draggable True
                            scrollbars "vertical"
                            vscrollbar_xsize 9
                            vscrollbar_unscrollable "hide"
                            vbox:
                                spacing 9
                                if not renpy.vn_ravager_controls.state:
                                    text vn_ravager_caption(u"Connecting translator…") style "vn_ravager_label"
                                else:
                                    $ localized = renpy.vn_ravager_controls.state.get("interface", False)
                                    textbutton vn_ravager_caption((u"☑  " if localized else u"☐  ") + renpy.vn_ravager_controls.label("interface", "Translate panel interface")):
                                        id "vn_ravager_interface"
                                        style "vn_ravager_link"
                                        text_color "#c4b9ae"
                                        sensitive ready
                                        action Function(vn_ravager_send, "interface", "false" if localized else "true")
                                    button:
                                        id "vn_ravager_auto"
                                        xfill True
                                        ysize 54
                                        sensitive ready
                                        action Function(vn_ravager_send, "auto", "false" if auto else "true")
                                        fixed:
                                            xysize (409, 42)
                                            text vn_ravager_caption(renpy.vn_ravager_controls.label("auto", "Auto translate")) style "vn_ravager_button_text" bold True xmaximum 272 yalign .5
                                            text vn_ravager_caption(renpy.vn_ravager_controls.label("autoState", "On" if auto else "Off")) style "vn_ravager_label" xpos 348 xanchor 1.0 yalign .5
                                            frame:
                                                pos (358, 7)
                                                background Frame("vn_ravager_on.png" if auto else "vn_ravager_off.png", 13, 13)
                                                padding (5, 0, 5, 0)
                                                xysize (50, 28)
                                                text vn_ravager_caption(u"●") style "vn_ravager_label" size 19 color ("#191a1d" if auto else "#c4b9ae") xalign (1.0 if auto else 0.0) yalign .5
                                    if not auto:
                                        textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("translate", "Translate") + "    Ctrl+Shift+T"):
                                            id "vn_ravager_translate"
                                            xfill True
                                            background Frame("vn_ravager_on.png", 13, 13)
                                            text_color "#191a1d"
                                            text_xalign .5
                                            sensitive ready and renpy.vn_ravager_controls.state.get("canTranslate")
                                            action Function(vn_ravager_send, "translate")
                                    hbox:
                                        spacing 8
                                        ysize 46
                                        viewport:
                                            xysize (207, 46)
                                            mousewheel True
                                            draggable True
                                            text vn_ravager_caption(renpy.vn_ravager_controls.label("status", "") or renpy.vn_ravager_controls.label("hint", "")) style "vn_ravager_label" size 15 color "#f8d491"
                                        textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("retry", "Retry translation")):
                                            id "vn_ravager_retry"
                                            xsize 194
                                            text_size 16
                                            text_xalign .5
                                            sensitive ready and renpy.vn_ravager_controls.state.get("canRetry")
                                            action Function(vn_ravager_send, "retry")
                                    text vn_ravager_caption(renpy.vn_ravager_controls.label("provider", "Translation service")) style "vn_ravager_label"
                                    textbutton vn_ravager_caption(renpy.vn_ravager_controls.selected_label("provider", "Google Translate") + u"  ▾"):
                                        id "vn_ravager_provider"
                                        background Frame("vn_ravager_select.png", 10, 10)
                                        xfill True
                                        sensitive ready
                                        action Function(vn_ravager_open_picker, "provider")
                                    if renpy.vn_ravager_controls.state.get("openAI"):
                                        textbutton vn_ravager_caption(renpy.vn_ravager_controls.selected_label("preset", "Provider preset") + u"  ▾"):
                                            id "vn_ravager_preset"
                                            background Frame("vn_ravager_select.png", 10, 10)
                                            xfill True
                                            sensitive renpy.vn_ravager_controls.enabled("preset")
                                            action Function(vn_ravager_open_picker, "preset")
                                        if renpy.vn_ravager_controls.current("preset") == "custom":
                                            textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("endpoint", "API address") + u"  ·  " + vn_ravager_short(renpy.vn_ravager_controls.current("endpoint"), 27)):
                                                id "vn_ravager_endpoint"
                                                background Frame("vn_ravager_select.png", 10, 10)
                                                xfill True
                                                text_size 16
                                                sensitive renpy.vn_ravager_controls.enabled("endpoint")
                                                action Function(vn_ravager_edit, "endpoint", renpy.vn_ravager_controls.label("endpoint", "API address"), 2048)
                                        textbutton vn_ravager_caption(vn_ravager_short(renpy.vn_ravager_controls.selected_label("model", renpy.vn_ravager_controls.label("chooseModel", "Model"))) + u"  ▾"):
                                            id "vn_ravager_model"
                                            background Frame("vn_ravager_select.png", 10, 10)
                                            xfill True
                                            sensitive renpy.vn_ravager_controls.enabled("model")
                                            action Function(vn_ravager_open_picker, "model")
                                        hbox:
                                            spacing 8
                                            text vn_ravager_caption(renpy.vn_ravager_controls.label("question", "")) style "vn_ravager_label" size 14 yalign .5 xmaximum 282
                                            textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("help", "How it works")):
                                                id "vn_ravager_help"
                                                style "vn_ravager_link"
                                                text_underline True
                                                text_xmaximum 134
                                                action Function(vn_ravager_help)
                                        text vn_ravager_caption(renpy.vn_ravager_controls.label("key", "API key")) style "vn_ravager_label" size 15
                                        textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("change" if renpy.vn_ravager_controls.state.get("savedKey") else "keyPlaceholder", "API key")):
                                            id "vn_ravager_key"
                                            background Frame("vn_ravager_select.png", 10, 10)
                                            hover_background Frame("vn_ravager_input.png", 10, 10)
                                            xfill True
                                            text_xalign 0.0
                                            text_size 16
                                            sensitive renpy.vn_ravager_controls.enabled("key")
                                            action Function(vn_ravager_edit, "key", "API key", 8192)
                                        textbutton vn_ravager_caption(u"›  " + renpy.vn_ravager_controls.label("advanced", "Advanced")):
                                            id "vn_ravager_advanced"
                                            style "vn_ravager_link"
                                            sensitive ready
                                            action ShowTransient("vn_ravager_advanced")
                                    add Solid("#5c5149") xsize 410 ysize 1
                                    text vn_ravager_caption(renpy.vn_ravager_controls.label("cache", "Cache")) style "vn_ravager_label" size 16
                                    hbox:
                                        textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("copy", "Copy log")):
                                            id "vn_ravager_copy"
                                            style "vn_ravager_link"
                                            xsize 142
                                            sensitive ready and renpy.vn_ravager_controls.state.get("canCopy")
                                            action Function(vn_ravager_send, "copy")
                                        textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("clear", "Clear cache and log")):
                                            id "vn_ravager_clear"
                                            style "vn_ravager_link"
                                            text_color "#ffada0"
                                            text_xalign 1.0
                                            xsize 267
                                            sensitive ready and renpy.vn_ravager_controls.state.get("canClear")
                                            action ShowTransient("vn_ravager_clear")
                                    frame:
                                        padding (8, 6, 8, 6)
                                        background Frame("vn_ravager_button.png", 10, 10)
                                        xfill True
                                        vbox:
                                            xalign .5
                                            textbutton vn_ravager_caption("VN Revival   ·   more games here") style "vn_ravager_link" text_size 19 xalign .5 action OpenURL("https://vnrevival.fun/")
                                            hbox:
                                                xalign .5
                                                spacing 23
                                                for service, link in (("Discord", "https://vnrevival.fun/discord"), ("Telegram", "https://t.me/VnRevival"), ("Email", "mailto:master1c8@proton.me")):
                                                    textbutton vn_ravager_caption(service) style "vn_ravager_link" text_color "#c4b9ae" action OpenURL(link)

style vn_ravager_option is vn_ravager_button:
    padding (9, 2, 9, 2)
    yminimum 0
    background None
    hover_background Solid("#3a3634")
    selected_background Solid("#5c5149")

style vn_ravager_option_text is vn_ravager_button_text:
    size 16
    layout "nobreak"
    selected_color "#f8d491"

screen vn_ravager_picker(field, anchor):
    modal True
    zorder 121
    style_prefix "vn_ravager"
    key "game_menu" action Hide("vn_ravager_picker")
    $ origin, bounds, items, row, offset = renpy.vn_ravager_controls.picker(field, anchor, config.screen_width, config.screen_height)
    $ scrolling = len(items) * row > bounds[1] - 8
    button:
        background None
        hover_background None
        xfill True
        yfill True
        padding (0, 0)
        action Hide("vn_ravager_picker")
        id "vn_ravager_dismiss"
    frame:
        id "vn_ravager_menu"
        pos origin
        xysize bounds
        padding (4, 4)
        background Frame("vn_ravager_select.png", 10, 10)
        viewport:
            id "vn_ravager_list"
            mousewheel scrolling
            draggable scrolling
            yinitial offset
            scrollbars "vertical"
            vscrollbar_xsize (9 if scrolling else 0)
            vscrollbar_unscrollable "hide"
            vbox:
                for code, caption in items:
                    textbutton vn_ravager_option_caption(field, code, caption):
                        id ("vn_ravager_option_" + code)
                        style "vn_ravager_option"
                        xfill True
                        ysize row
                        tooltip (caption if len(caption) > 41 else None)
                        sensitive renpy.vn_ravager_controls.enabled(field)
                        selected code == renpy.vn_ravager_controls.current(field)
                        action [Hide("vn_ravager_picker"), Function(vn_ravager_choose, field, code)]
    if GetTooltip():
        frame:
            xpos min(origin[0], config.screen_width - 600)
            ypos (origin[1] + bounds[1] + 3 if origin[1] < config.screen_height // 2 else origin[1] - 3)
            yanchor (0.0 if origin[1] < config.screen_height // 2 else 1.0)
            xmaximum 600
            text vn_ravager_caption(GetTooltip()) style "vn_ravager_label"

screen vn_ravager_advanced():
    modal True
    zorder 120
    style_prefix "vn_ravager"
    key "game_menu" action Hide("vn_ravager_advanced")
    $ ready = renpy.vn_ravager_controls.enabled("provider")
    frame:
        xalign .98
        ypos 20
        xsize 666
        vbox:
            spacing 12
            hbox:
                text vn_ravager_caption(renpy.vn_ravager_controls.label("advanced", "Advanced")) style "vn_ravager_label" size 22 xsize 586 yalign .5
                textbutton vn_ravager_caption(u"×") action Hide("vn_ravager_advanced") id "vn_ravager_close_advanced"
            if renpy.vn_ravager_controls.current("preset") != "custom":
                text vn_ravager_caption(renpy.vn_ravager_controls.label("endpoint", "API address") + u"   " + renpy.vn_ravager_controls.current("endpoint")) style "vn_ravager_label"
            text vn_ravager_caption(renpy.vn_ravager_controls.label("parameters", "Model parameters")) style "vn_ravager_label"
            hbox:
                spacing 10
                for field, label in (("effort", "Reasoning effort"), ("concurrency", "Parallel requests")):
                    vbox:
                        spacing 6
                        text vn_ravager_caption(renpy.vn_ravager_controls.label(field, label)) style "vn_ravager_label" xsize 310
                        textbutton vn_ravager_caption(renpy.vn_ravager_controls.selected_label(field, label) + u"  ▾"):
                            id ("vn_ravager_" + field)
                            xsize 310
                            sensitive renpy.vn_ravager_controls.enabled(field)
                            action Function(vn_ravager_open_picker, field)
            text vn_ravager_caption(renpy.vn_ravager_controls.label("notice", "")) style "vn_ravager_label" size 16
            textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("prompt", "System prompt")):
                id "vn_ravager_prompt"
                xfill True
                sensitive ready
                action Function(vn_ravager_edit, "prompt", renpy.vn_ravager_controls.label("prompt", "System prompt"), 12000)
            textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("resetPrompt", "Restore default")):
                style "vn_ravager_link"
                sensitive ready
                action Function(vn_ravager_send, "resetPrompt")
            text vn_ravager_caption(renpy.vn_ravager_controls.label("site", "VN Revival glossary") + u"   ·   " + renpy.vn_ravager_controls.label("siteStatus", "")) style "vn_ravager_label"
            if renpy.vn_ravager_controls.current("site"):
                viewport:
                    ysize 282
                    mousewheel True
                    draggable True
                    scrollbars "vertical"
                    text vn_ravager_caption(renpy.vn_ravager_controls.current("site")) style "vn_ravager_label"
            textbutton vn_ravager_caption(renpy.vn_ravager_controls.label("local", "Local overrides")):
                id "vn_ravager_glossary"
                xfill True
                sensitive ready
                action Function(vn_ravager_edit, "glossary", renpy.vn_ravager_controls.label("local", "Local overrides"), 8000)

screen vn_ravager_clear():
    modal True
    zorder 121
    style_prefix "vn_ravager"
    key "game_menu" action Hide("vn_ravager_clear")
    frame:
        align (.5, .5)
        vbox:
            spacing 8
            text vn_ravager_caption(renpy.vn_ravager_controls.label("clear", "Clear cache and log") + "?") style "vn_ravager_label"
            hbox:
                spacing 8
                textbutton vn_ravager_caption("OK") action [Hide("vn_ravager_clear"), Function(vn_ravager_send, "clear")]
                textbutton vn_ravager_caption("Cancel") action Hide("vn_ravager_clear")

screen vn_ravager_help_error():
    modal True
    zorder 125
    style_prefix "vn_ravager"
    key "game_menu" action Hide("vn_ravager_help_error")
    frame:
        align (.5, .5)
        vbox:
            spacing 12
            text vn_ravager_caption("Unable to open the browser. Open this address manually:") style "vn_ravager_label"
            text vn_ravager_caption(renpy.vn_ravager_controls.help_url) style "vn_ravager_label" color "#f8d491"
            textbutton vn_ravager_caption("OK") action Hide("vn_ravager_help_error")

screen vn_ravager_input(prompt, compact=False):
    modal True
    zorder 125
    style_prefix "vn_ravager"
    # Return(None) opens the main menu there and produces True during play.
    key "game_menu" action Return(False)
    frame:
        align (.5, .5)
        xsize 900
        vbox:
            spacing 10
            text vn_ravager_caption(prompt) style "vn_ravager_label" size 20 color "#f3ebe0"
            frame:
                id "vn_ravager_field"
                background Frame("vn_ravager_input.png", 10, 10)
                padding (14, 12, 14, 12)
                xfill True
                yminimum 54
                if compact:
                    # Keep short entries in a compact single row.
                    viewport:
                        yfill False
                        ymaximum 96
                        mousewheel True
                        input id "input" style "vn_ravager_token_text" xfill True
                else:
                    viewport:
                        ysize 420
                        mousewheel True
                        scrollbars "vertical"
                        vscrollbar_unscrollable "hide"
                        input id "input" style "vn_ravager_edit_text" xfill True
            hbox:
                spacing 12
                textbutton vn_ravager_caption("Save") id "vn_ravager_save" action Function(vn_ravager_save_input):
                    background Frame("vn_ravager_on.png", 12, 12)
                    text_color "#191a1d"
                    text_hover_color "#191a1d"
                    xminimum 100
                textbutton vn_ravager_caption("Cancel") id "vn_ravager_cancel" action Return(False)
                text vn_ravager_caption("Press Enter to save") style "vn_ravager_label" yalign .5

init 999 python hide:
    import os
    engine = os.environ.get("VN_RAVAGER_ENGINE")
    if os.environ.get("VN_RAVAGER_BRIDGE") and engine:
        # Evaluate the companion adapter from the launcher-owned resource path.
        adapter = {"__name__": "vnrevival_ravager_adapter", "__file__": engine}
        try:
            with open(engine, "rb") as code:
                eval(compile(code.read(), engine, "exec"), adapter)
            adapter["install"](renpy)
        except Exception as error:
            print("VN Revival could not attach the translation bridge: " + type(error).__name__)
