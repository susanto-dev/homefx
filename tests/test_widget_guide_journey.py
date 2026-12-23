"""Follow the documented Development Video widget choices with synthetic lists."""
from datetime import datetime, timezone
import unittest
from unittest.mock import patch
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
    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_main_menu_date_rows_follow_the_guide_and_stay_with_the_original_account(self, _clock):
        client = dev.DevelopmentVideoTests()
        self.addCleanup(client.doCleanups)
        client.setUp()
        guide, _ = guide_text('widgets.md')
        success, root = client.invoke()
        self.assertTrue(success)
        shortcut, = [url for url, item, folder in root.rows if folder and item.label == 'Titles across selected lists']
        self.assertIn('Open Titles across selected lists on the Development Video main menu', guide)
        self.assertFalse(client.paths or client.factories or client.service.requests)

        selected = client.catalogue_fixture()
        selected[0]['movie']['released'] = '2026-01-02'
        selected[1]['show']['first_aired'] = '2026-01-02T01:00:00Z'
        start = len(client.service.requests)
        success, choices = client.invoke('?' + urlsplit(shortcut).query)
        self.assertTrue(success)
        links = {item.label: '?' + urlsplit(url).query for url, item, folder in choices.rows if folder}
        for label, kind in [('Upcoming movies — soonest first', 'movie'),
                            ('Upcoming show premieres — soonest first', 'tvshow'), ('Date unknown', 'movie')]:
            self.assertIn(label, guide)
            success, titles = client.invoke(links[label])
            self.assertTrue(success)
            [(_, item, folder)] = titles.rows
            self.assertFalse(folder)
            self.assertEqual(item.tag.values['type'], kind)
        client.assert_catalogue_reads(start)

        client.invoke('?action=disconnect')
        client.service.account = 'b'
        client.catalogue_fixture()
        start = len(client.service.requests)
        success, stale = client.invoke(links['Date unknown'])
        self.assertFalse(success)
        self.assertFalse(stale.rows or stale.details)
        self.assertTrue(all(path == '/users/settings' for _, _, path, _ in client.service.requests[start:]))
        success, replacement = client.invoke('?' + urlsplit(shortcut).query)
        self.assertTrue(success)
        fresh, = ['?' + urlsplit(url).query for url, item, folder in replacement.rows
                  if folder and item.label == 'Date unknown']
        self.assertNotEqual(fresh, links['Date unknown'])
        success, titles = client.invoke(fresh)
        self.assertTrue(success)
        self.assertEqual(len(titles.rows), 3)

    def test_local_help_matches_phone_topics_widget_folders_and_recovery_labels(self):
        client = dev.DevelopmentVideoTests()
        self.addCleanup(client.doCleanups)
        client.setUp()
        success, help_screen = client.local_widget_help(search_answers=[0, 1, 2, 3, -1])
        self.assertTrue(success)
        guide, lists = guide_text('widgets.md')
        self.assertIn('HomeFX Development Video → Widget setup help', guide)
        self.assertIn(list(help_screen.events[0][2]), lists)
        setup, history, restart, recovery = [body for _, body in help_screen.details]

        success, root = client.invoke()
        self.assertTrue(success)
        labels = {urlsplit(target).query: item.label for target, item, _ in root.rows}
        self.assertIn(labels['action=choose'], setup)
        self.assertIn(labels['action=status'], recovery)
        self.assertIn(labels['action=device_info'], recovery)
        success, picker = client.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        folders = {dev.routes.parse(urlsplit(target).query)[0]: item.label.split(' (')[0]
                   for target, item, folder in picker.rows if folder}
        self.assertIn(labels['route=trakt_widget_menu'] + ' > ' + folders['trakt_sources'], setup)
        self.assertIn('Use as widget', setup)
        for route in ('trakt_sources', 'trakt_catalogue_sources', 'trakt_movie_sources',
                      'trakt_show_sources', 'trakt_continue_sources'):
            self.assertIn(folders[route], history)
        self.assertIn('Neither needs watch history', history)
        self.assertIn('reads history across the account', history)
        for step in ('Fully restart Kodi', 'press Back', 'Time the same row again'):
            self.assertIn(step, restart)
        for status in ('credentials stored', 'refresh in progress', 'login required', 'disconnected'):
            self.assertIn(status, guide)
            self.assertIn(status, recovery)
        self.assertIn('Reopening the row cannot sign you in', recovery)
        self.assertFalse(client.paths or client.factories or client.service.requests)

    def test_phone_symptoms_match_the_offline_picker_and_its_viewers(self):
        client = dev.DevelopmentVideoTests()
        self.addCleanup(client.doCleanups)
        client.setUp()
        success, screen = client.invoke('?action=widget_help', search_answers=[4, 0, 1, 2, 3, 4, -1, -1])
        self.assertTrue(success)
        guide, lists = guide_text('widgets.md')
        topics, first, *rest = screen.events
        self.assertEqual(topics[2][4], 'Troubleshoot by symptom')
        self.assertEqual(first[1], 'Widget setup — ' + topics[2][4])
        symptoms = list(first[2])
        self.assertIn(symptoms, lists)
        self.assertEqual([title for title, _ in screen.details],
                         ['Widget setup — ' + symptom for symptom in symptoms])
        self.assertEqual(rest[-1][2], topics[2])
        self.assertIn('Help only displays instructions.', guide)
        self.assertFalse(client.paths or client.factories or client.service.requests)
        self.assertFalse(client.profile.exists())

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
