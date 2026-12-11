from psum.ui.widgets import bind_canvas_keyboard_scroll, link_segments, lines_to_text


def test_lines_to_text_is_plain_and_copyable():
    text = lines_to_text(
        [("Reported gauge", "87%"), ("Remaining", "17.64 Wh")],
        "Battery #1",
    )
    assert "Battery #1" in text
    assert "Reported gauge  87%" in text
    assert "Remaining" in text
    assert "17.64 Wh" in text


def test_canvas_keyboard_scroll_supports_navigation_keys():
    class Canvas:
        def __init__(self):
            self.bindings = {}
            self.moves = []
            self.takefocus = None

        def configure(self, **options):
            self.takefocus = options.get("takefocus")

        def bind(self, sequence, handler):
            self.bindings[sequence] = handler

        def yview_scroll(self, amount, kind):
            self.moves.append((amount, kind))

        def yview_moveto(self, fraction):
            self.moves.append((fraction, "moveto"))

    canvas = Canvas()
    bind_canvas_keyboard_scroll(canvas)

    assert canvas.takefocus is True
    assert canvas.bindings["<Down>"](None) == "break"
    assert canvas.moves == [(1, "units")]
    assert canvas.bindings["<End>"](None) == "break"
    assert canvas.moves[-1] == (1, "moveto")


def test_link_segments_supports_markdown_and_plain_urls():
    parts = link_segments(
        "See [Lenovo article](https://support.lenovo.com/ht503492) "
        "or https://example.com/help"
    )
    assert ("Lenovo article", "https://support.lenovo.com/ht503492") in parts
    assert ("https://example.com/help", "https://example.com/help") in parts
