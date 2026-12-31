"""One explicit Search response through Video's recording-only source picker."""
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_source import FILE, local
from tools import skin_unified_search as search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_details import request_sources, search_panel
from tools.skin_search_session import SearchSession
from tools.skin_source import SkinSource


class SearchJourneyTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        titles = tuple(Title('show', i, f'Night {i}') for i in range(1, 22))
        listing = Playlist(5, 'Private', 'viewer', True, titles)
        self.rows = HomeRows(PlaylistCatalogue(*self.scope, [listing], self.probe))
        self.local = search.local_search(self.rows, 103, ' nIgHt ', page=2)
        self.session = SearchSession(self.local)
        self.fixture = tuple(Title(kind, i, f'Night [{i}]') for i in range(1, 42)
                             for kind in ('show', 'movie'))
        self.source = SkinSource(self.rows, lambda: False)
        self.reader = Mock(side_effect=lambda title: [local(title)])

    def movies(self):
        self.session.search_trakt(self.rows, self.fixture)
        self.session.change_filter(self.rows, 402)
        return self.session.next_page(self.rows)

    def request(self, details, picker):
        return request_sources(self.source, details, requested=True, local=self.reader, scope='local',
                               supplied=None, cloud=None, picker=picker)

    def record(self, details):
        self.assertEqual(self.request(details, lambda *_: 0), 'accepted')
        self.assertEqual(self.source.recorded, (FILE,))
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        return handle

    def test_cancel_then_record_restore_exact_page_continue_and_leave(self):
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            page = self.movies()
            details = page.select(self.rows, 'movie', 29)
            self.assertEqual(search_panel(self.rows, details).title, 'Night (29)')
            self.reader.assert_not_called()
            self.assertEqual(self.request(details, lambda *_: -1), 'cancelled')
            self.assertEqual(self.source.recorded, ())
            self.assertEqual(details.return_focus(self.rows), (page, 8))

            handle = self.record(details)
            self.reader.assert_called_with(dict(kind='movie', trakt_id=29))
            deliver = handle.callback('onPlayBackStopped')
            self.assertIsNone(self.source.take_focus(handle))
            deliver()
            restored, index = self.source.take_focus(handle)
            self.assertEqual((restored.query, restored.control, restored.page, restored.cards, index),
                             (' nIgHt ', 402, 2, page.cards, 8))
            self.assertIsNone(self.source.take_focus(handle))
            last = self.session.next_page(self.rows)
            self.assertEqual(last.cards, (('movie', 41, 'Night (41)'),))
            self.assertEqual(last.back(self.rows), self.local)
            scan.assert_called_once()

    def test_filter_change_inside_picker_vetoes_even_a_return_to_identical_cards(self):
        page = self.movies()
        selected = page.select(self.rows, 'movie', 29)
        pages = []

        def switch(*_):
            self.session.change_filter(self.rows, 403)
            self.session.change_filter(self.rows, 402)
            pages.append(self.session.next_page(self.rows))
            return 0

        self.assertNotEqual(self.request(selected, switch), 'accepted')
        self.assertEqual(pages, [page])
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(search_panel(self.rows, selected).state, 'unavailable')
        with self.assertRaises(PlaylistError):
            page.back(self.rows)
        self.assertEqual(pages[0].select(self.rows, 'movie', 29).return_focus(self.rows), (page, 8))

    def test_stop_for_previous_selection_cannot_replace_new_details_on_same_page(self):
        page = self.movies()
        old = page.select(self.rows, 'movie', 29)
        handle = self.record(old)
        deliver = handle.callback('onPlayBackStopped')
        new = page.select(self.rows, 'movie', 30)
        deliver()
        self.assertIsNone(self.source.take_focus(handle))
        self.assertEqual(search_panel(self.rows, old).state, 'unavailable')
        self.assertEqual(new.return_focus(self.rows), (page, 9))

    def test_newer_selection_during_profile_probe_wins(self):
        page = self.movies()
        opened = []

        def select():
            self.probe.side_effect = None
            opened.append(page.select(self.rows, 'movie', 30))
            return self.scope

        self.probe.side_effect = select
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            page.select(self.rows, 'movie', 29)
        self.assertEqual(opened[0].return_focus(self.rows), (page, 9))

    def test_exit_before_delayed_stop_cannot_reclaim_focus_or_reopen_picker(self):
        page = self.movies()
        selected = page.select(self.rows, 'movie', 29)
        handle = self.record(selected)
        deliver = handle.callback('onPlayBackStopped')
        self.assertEqual(page.back(self.rows), self.local)
        deliver()
        self.probe.reset_mock()
        self.reader.reset_mock()
        self.assertIsNone(self.source.take_focus(handle))
        self.assertFalse(selected._retained(self.rows))
        self.assertNotEqual(self.request(selected, lambda *_: 0), 'accepted')
        self.reader.assert_not_called()
        self.probe.assert_not_called()

    def test_close_during_profile_check_discards_detail_return_and_back(self):
        def close():
            self.session.close()
            return self.scope

        for action in ('return_focus', 'back'):
            with self.subTest(action=action):
                self.session = SearchSession(self.local)
                page = self.movies()
                details = page.select(self.rows, 'movie', 29)
                read = details.return_focus if action == 'return_focus' else page.back
                self.probe.side_effect = close
                with self.assertRaisesRegex(PlaylistError, '^stale$'):
                    read(self.rows)
                self.probe.side_effect = None
                with self.assertRaises(PlaylistError):
                    self.session.next_page(self.rows)
