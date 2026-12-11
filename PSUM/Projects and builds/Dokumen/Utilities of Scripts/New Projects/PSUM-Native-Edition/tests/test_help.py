from psum.ui.help import HELP_PAGE


def test_bundled_html_help_page_exists():
    assert HELP_PAGE.is_file()
    assert "PSUM Native Edition" in HELP_PAGE.read_text(encoding="utf-8")
