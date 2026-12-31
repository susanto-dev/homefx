"""Change the active media filter without leaving the current title."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_restart import SavedHome
from tools.skin_tabs import SkinTabs, TabView


class MediaFilterTests(TestCase):
    def setUp(self):
        self.items = tuple(Title(kind, i, f'Night {kind} {i}')
                           for i in range(1, 1001) for kind in ('show', 'movie'))
        catalogue = PlaylistCatalogue('viewer', 1, [Playlist(1, 'Shelf', 'viewer', True, self.items)],
                                      lambda: ('viewer', 1))
        self.editor = SavedHome(self.enterContext(TemporaryDirectory()), catalogue)
        self.editor.rows.pin(1)
        self.tabs = SkinTabs(self.editor)
        self.press = self.tabs.press

    def movies(self):
        return self.press('filter', media='movie', fixture=self.fail, prompt=self.fail)

    def test_same_movie_across_home_list_local_search_and_explicit_response(self):
        self.press('down')
        initial = self.press('find', query='movie 999')
        ticket = self.tabs.queue_artwork(initial, first=15, count=5)
        self.assertIsNotNone(ticket)
        home = self.movies()
        self.assertEqual((home.control, home.window.page, home.card), (202, 50, 18))
        self.assertEqual(self.tabs.flush_artwork(ticket, read=self.fail, cancelled=self.fail).state, 'stale')
        self.assertEqual(self.press('select').panel.title, 'Night movie 999')
        self.assertEqual(self.movies().state, 'invalid')
        for key in ('back', 'back', 'right', 'down', 'down', 'select'):
            self.press(key)
        self.press('find', query='movie 999')
        preview = self.movies()
        self.assertEqual((preview.control, preview.page, preview.focus), (302, 50, 18))
        self.assertEqual(preview.preview.cards[18][:2], ('movie', 999))
        for key in ('back', 'back', 'back', 'right', 'down'):
            self.press(key)
        search = self.tabs.active
        search.edit(401, 'Night')
        search.flush()
        read = Mock(return_value=self.items)
        for source in ('local', 'trakt'):
            if source == 'trakt':
                self.press('filter', media='all')
                self.press('down')
                search.search_trakt(read=read, cancelled=lambda: False)
            self.press('find', query='movie 999')
            result = self.movies()
            self.assertEqual((result.source, result.control, result.page, result.card), (source, 402, 50, 18))
            self.assertEqual(self.press('select').panel.title, 'Night movie 999')
            self.press('back')
        read.assert_called_once_with('Night', 401)

    def test_invalid_media_cannot_open_a_tab_or_switch_visibility(self):
        self.assertEqual(self.movies(), TabView('invalid', 101))
        self.press('right')
        self.press('down')
        self.press('down')
        self.press('select')
        for invalid in ('private', 'public', 305, None, True):
            self.assertEqual(self.press('filter', media=invalid), TabView('invalid', 102))
        self.assertEqual(self.press('back').control, 301)
