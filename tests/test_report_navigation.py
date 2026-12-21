import unittest
from html.parser import HTMLParser

import app


class NavigationParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id") in ("weekly-view", "daily-view"):
            self.elements[attrs["id"]] = attrs
        if tag == "a" and "data-view" in attrs:
            self.elements[attrs["data-view"]] = attrs


class ReportNavigationTest(unittest.TestCase):
    def test_direct_navigation(self):
        client = app.app.test_client()
        for query, expected in (("", "weekly"), ("?view=daily", "daily"),
                                ("?view=weekly", "weekly"), ("?view=unknown", "weekly")):
            with self.subTest(query=query):
                parser = NavigationParser()
                parser.feed(client.get("/" + query).get_data(as_text=True))
                for view in ("weekly", "daily"):
                    self.assertEqual("hidden" in parser.elements[view + "-view"], view != expected)
                    self.assertEqual(parser.elements[view].get("aria-current") == "page", view == expected)
                    self.assertEqual(parser.elements[view]["href"], "?view=" + view)
