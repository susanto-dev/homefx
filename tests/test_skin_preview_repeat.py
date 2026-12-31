"""Cycle through matches without re-reading a growing prefix of a private list."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_list_remote import ListRemote, ListView
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title


class RepeatFindTests(TestCase):
    def setUp(self):
        self.scope = 'viewer', 4
        self.current = Mock(return_value=self.scope)
        items = tuple(Title(kind, n, f'Title {n}') for n in range(1, 1001) for kind in ('show', 'movie'))
        listing = Playlist(8, 'Collection', 'viewer', True, items)
        self.source = PlaylistCatalogue(*self.scope, [listing], self.current)
        self.remote = ListRemote(HomeRows(self.source))
        for key in ('down', 'right', 'down', 'select'):
            self.remote.press(key)
        self.current.reset_mock()

    def test_full_movie_cycle_reads_each_title_once_besides_display_pages(self):
        title = Title.title
        reads = []

        def observe(item):
            reads.append((item.kind, item.id))
            return title.__get__(item)

        with patch.object(Title, 'title', property(observe)):
            for i in range(1001):
                view = self.remote.find_title('Title' if i % 2 else ' TITLE ')
                page, slot = divmod(i % 1000, 20)
                self.assertEqual((view.page, view.focus, view.matched), (page + 1, slot, True))
                self.assertEqual(view.preview.cards[slot][:2], ('movie', i % 1000 + 1))
        # Fifty page changes including the wrap. Each formats twenty titles.
        self.assertCountEqual(reads, [('movie', n) for n in range(1, 1001)] * 2)
        self.assertEqual(self.current.call_count, 1001 * 2 + 50 * 4)

    def test_explicit_movements_restart_find_but_cancellation_preserves_it(self):
        first = self.remote.find_title('Title 99')
        self.assertEqual((first.page, first.focus), (5, 18))
        self.remote.pick_title(lambda *_: None)
        second = self.remote.find_title('Title 99')
        self.assertEqual((second.page, second.focus), (50, 9))
        self.remote.pick_title(lambda *_: 0)
        self.assertEqual(self.remote.find_title('Title 99'), first)
        self.assertEqual(self.remote.find_title('Title 99'), second)
        self.remote.press('left')
        self.assertEqual(self.remote.find_title('Title 99'), first)

    def test_withdrawal_on_wrap_drops_the_first_match_and_its_pin(self):
        only = self.remote.find_title('Title 1000')
        self.assertEqual((only.page, only.focus), (50, 19))
        self.current.reset_mock()

        def withdraw():
            if self.current.call_count == 2:
                self.source.revoke(8)
            return self.scope

        self.current.side_effect = withdraw
        self.assertEqual(self.remote.find_title('Title 1000'), ListView('selection_lost', 302))
        self.assertEqual(self.remote.pin(only.preview).state, 'invalid')
