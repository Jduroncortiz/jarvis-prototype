from collections import Counter
from html.parser import HTMLParser
import json
import unittest

from jarvis.interfaces.account_page import LOGIN_HTML, ACCOUNT_HTML, ADMIN_HTML, SESSION_JS
from jarvis.interfaces.chat_page import CHAT_HTML
from jarvis.interfaces.settings_page import SETTINGS_HTML
from jarvis.interfaces.ui import NAV, UI_CSS, UI_JS


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.ids, self.assets = [], []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.append(fields["id"])
        if tag in ("script", "link"):
            self.assets.append(fields.get("src", fields.get("href")))


class SharedUiTest(unittest.TestCase):
    def test_five_pages_share_local_styles_unique_ids_and_main_landmark(self):
        for source in (LOGIN_HTML, ACCOUNT_HTML, ADMIN_HTML, CHAT_HTML, SETTINGS_HTML):
            page = Page(source.replace("__NAV__", NAV).replace("__PUBLIC_ORIGIN__", json.dumps("http://jarvis.home")))
            self.assertTrue(all(n == 1 for n in Counter(page.ids).values()))
            self.assertIn("main", page.ids)
            self.assertIn("notice", page.ids)
            self.assertIn("/ui.css", page.assets)
            self.assertIn("/ui.js", page.assets)
            self.assertFalse(any(asset and not asset.startswith("/") for asset in page.assets))

    def test_shared_navigation_identity_focus_and_diagnostics_do_not_change_auth(self):
        self.assertIn('aria-label="Principal"', NAV)
        self.assertIn('href="/settings/preferences"', NAV)
        self.assertNotIn('href="/models"', NAV)
        self.assertNotIn('href="/admin"', NAV)
        self.assertIn("p.role!=='admin'", SESSION_JS)
        self.assertIn(":focus-visible", UI_CSS)
        self.assertIn("prefers-reduced-motion", UI_CSS)
        self.assertIn("effectiveOptions", UI_JS)
        self.assertNotIn("localStorage", UI_JS)
        self.assertIn("Diagnóstico del turno", CHAT_HTML)
        self.assertNotIn("certifica precios", CHAT_HTML)
        self.assertIn('id="model-diagnostic"', SETTINGS_HTML)
