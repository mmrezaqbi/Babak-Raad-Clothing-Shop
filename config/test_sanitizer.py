import unittest

from .sanitizer import sanitize_html as clean


class SanitizerTests(unittest.TestCase):
    def test_normal_formatting_is_kept(self):
        for html in ('<p>توضیح <b>فارسی</b></p>', '<h2 id="a">x</h2><ul><li>1</li></ul>',
                     '<table class="table"><tbody><tr><td colspan="2">x</td></tr></tbody></table>',
                     '<p style="text-align: center; color: #333">x</p>', '<a href="/fa/cart/">x</a>'):
            self.assertEqual(clean(html), html)

    def test_scripts_and_handlers_are_removed(self):
        for payload in (
                '<script>alert(1)</script>', '<img src=x onerror=alert(1)>', '<svg onload=alert(1)></svg>',
                '<a href="javascript:alert(1)">x</a>', '<a href=" JaVa\tScRiPt:alert(1)">x</a>',
                '<a href="&#106;avascript:alert(1)">x</a>', '<a href="data:text/html,<b>">x</a>',
                '<math><mtext><img src=x onerror=alert(1)></mtext></math>', '<style>*{}</style>',
                '<iframe src="https://evil.example/"></iframe>', '<iframe srcdoc="<script>alert(1)</script>">',
                '<form action="https://evil.example"><input name=p type=password></form>',
                '<meta http-equiv="refresh" content="0;url=//evil">', '<base href="//evil">',
                '<p style="background:url(//evil)">x</p>', '<p style="position:fixed;top:0">x</p>',
                '<div data-bs-toggle="modal">x</div>', '<!--<script>alert(1)</script>-->'):
            out = clean(payload).lower()
            for bad in ("<script", "onerror", "onload", "javascript:", "data:text", "<svg", "<style", "evil",
                        "<form", "<input", "<meta", "<base", "url(", "position", "data-bs", "srcdoc"):
                self.assertNotIn(bad, out, payload)

    def test_text_cannot_break_out(self):
        self.assertEqual(clean('a < b & "c"'), 'a &lt; b &amp; "c"')
        self.assertEqual(clean('<img alt=\'"><script>\' src="a.png">'),
                         '<img alt="&quot;&gt;&lt;script&gt;" src="a.png">')

    def test_unbalanced_markup_is_closed(self):
        self.assertEqual(clean('<div><b>x'), '<div><b>x</b></div>')
        self.assertEqual(clean('x</div></section>'), 'x')
        self.assertEqual(clean('<p>a<p>b'), '<p>a</p><p>b</p>')
        self.assertEqual(clean('<ul><li>a<li>b</ul>'), '<ul><li>a</li><li>b</li></ul>')
        self.assertEqual(clean('<ul><li>a<ul><li>b</ul></ul>'), '<ul><li>a<ul><li>b</li></ul></li></ul>')

    def test_known_video_players_are_sandboxed(self):
        out = clean('<iframe src="https://www.aparat.com/video/video/embed/videohash/abc/vt/frame"></iframe>')
        self.assertIn('sandbox="allow-scripts', out)
        self.assertEqual(clean('<iframe src="https://www.youtube.com.evil.example/embed/x"></iframe>'), "")

    def test_new_window_links_get_noopener(self):
        self.assertIn('rel="noopener"', clean('<a href="https://x.example" target="_blank">x</a>'))


class ScopedStylesheetTests(unittest.TestCase):
    def test_rules_are_kept_and_limited_to_the_scope(self):
        out = clean('<style>h3, body { color: red; gap: 8px } @media (max-width: 600px) { .a { width: 100% } }</style>',
                    css_scope=".d")
        self.assertEqual(out, "<style>.d h3, .d { color: red; gap: 8px } "
                              "@media (max-width: 600px) { .d .a { width: 100% } }</style>")

    def test_unsafe_css_is_dropped(self):
        for css in ('@import "//evil.example/a.css";', 'p { background: url(//evil.example) }',
                    'p { position: fixed }', 'body ~ footer { display: none }', '+ div { display: none }',
                    'p { width: ex\\70 ression(1) }', 'p { color: red } </style><script>x</script>',
                    'p[a="} { } body { color: red }'):
            out = clean(f"<style>{css}</style>", css_scope=".d")
            for bad in ("evil", "url(", "position", "<script", "~", "+", "expression", "\\"):
                self.assertNotIn(bad, out, css)

    def test_style_blocks_are_removed_without_a_scope(self):
        self.assertEqual(clean("<style>p { color: red }</style><p>x</p>"), "<p>x</p>")


if __name__ == "__main__":
    unittest.main()
