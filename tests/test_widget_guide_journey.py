"""Follow the documented Development Video widget choices with synthetic lists."""
import unittest
from urllib.parse import urlsplit

from markdown_it import MarkdownIt

import test_development_video as dev


def guide_text(filename):
    """Read displayed text and leading list labels regardless of wrapping or numbering."""
    source = (dev.ROOT / 'docs' / filename).read_text(encoding='utf-8')
    paragraphs, lists = [], []
    first_line = False
    for token in MarkdownIt('commonmark').parse(source):
        if token.type in {'ordered_list_open', 'bullet_list_open'}:
            lists.append([])
        elif token.type == 'list_item_open':
            first_line = True
        elif token.type == 'inline':
            words = []
            for part in token.children:
                if first_line and part.type == 'strong_close':
                    lists[-1].append(' '.join(''.join(words).split()))
                    first_line = False
                words.append(' ' if part.type.endswith('break') else part.content)
            paragraphs.append(''.join(words))
            first_line = False
    return ' '.join(' '.join(paragraphs).split()), lists


class WidgetGuideJourneyTests(unittest.TestCase):
    def test_documented_picker_and_first_saved_list(self):
        client = dev.DevelopmentVideoTests()
        self.addCleanup(client.doCleanups)
        client.setUp()
        paged_link = client.paged_fixture()
        client.service.requests.clear()

        def follow(target):
            parsed = urlsplit(target)
            self.assertEqual((parsed.scheme, parsed.netloc), ('plugin', dev.video.ADDON_ID))
            success, screen = client.invoke('?' + parsed.query)
            self.assertTrue(success)
            return screen

        guide, lists = guide_text('widget-setup.md')
        short, _ = guide_text('widgets.md')
        success, root = client.invoke()
        self.assertTrue(success)
        (picker, label), = [(url, item.label) for url, item, folder in root.rows
                            if folder and dev.routes.parse(urlsplit(url).query)[0] == 'trakt_widget_menu']
        self.assertIn(label, guide)
        menu = follow(picker)
        self.assertFalse(client.service.requests)
        self.assertTrue(all(folder for _, _, folder in menu.rows))
        # The guide promises menu order and must include the full history warnings.
        self.assertIn([item.label for _, item, _ in menu.rows], lists)

        self.assertIn('Widget folders → Selected lists → your saved list', guide)
        self.assertIn(label + ' → Selected lists → your saved list', short)
        selected, = [url for url, item, _ in menu.rows if item.label == 'Selected lists']
        choices = follow(selected)
        saved, _, folder = choices.rows[0]
        self.assertTrue(folder)
        widget = follow(saved)
        browser = follow(paged_link)
        titles = client.paged_titles(browser)
        self.assertEqual(len(titles), 20)
        self.assertGreater(len(browser.rows), len(titles))
        self.assertEqual(client.paged_titles(widget), widget.rows)
        self.assertEqual(len(widget.rows), len(client.service.list_rows))
        self.assertEqual([row[0] for row in widget.rows[:20]], [row[0] for row in titles])
        # Follow the restart worksheet's non-first movie check. Actual remote
        # focus after Back and elapsed time still need a TV and skin.
        self.assertIn('Move past the first tile', short)
        self.assertIn("Open a movie's details and press Back", short)
        target, movie, folder = widget.rows[1]
        self.assertFalse(folder)
        self.assertEqual(movie.tag.values['type'], 'movie')
        detail = follow(target)
        self.assertFalse(detail.rows)
        self.assertIn(client.service.list_rows[1]['movie']['title'], str(detail.details))
        reopened = follow(saved)
        self.assertEqual([row[0] for row in reopened.rows], [row[0] for row in widget.rows])
        for host, method, path, body in client.service.requests:
            self.assertEqual((host, method, body), ('api.trakt.tv', 'GET', None))
            self.assertIn(urlsplit(path).path, {'/users/settings', '/users/me/lists',
                                              '/users/likes/lists', '/users/me/lists/1/items'})
