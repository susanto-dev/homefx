"""Exercise transient Search key paths with fabricated titles and recording sinks."""
from copy import copy
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock, patch

from test_native_series import row
from test_skin_source import EPISODE, FILE, MOVIE, local
from tools import skin_unified_search as search
from tools.skin_episodes import SeriesSnapshot
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_remote import SearchRemote, SearchView
from tools.skin_source import SkinSource


class SearchRemoteTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        movies = tuple(Title('movie', i, f'Night {i}') for i in range(1, 41))
        shows = (Title('show', 8, 'Night Series'),)
        lists = [Playlist(5, 'First', 'viewer', True, movies),
                 Playlist(6, 'Second', 'viewer', True, shows)]
        self.catalogue = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.remote = SearchRemote(self.rows)
        self.fixture = tuple(Title(kind, i, f'Night [{i}]') for i in range(1, 42)
                             for kind in ('show', 'movie'))
        self.source = SkinSource(self.rows, lambda: False)
        self.reader = Mock(side_effect=lambda title: [local(title)])
        self.keys = []

    def press(self, *keys):
        for key in keys:
            self.keys.append(key)
            view = self.remote.press(key, fixture=self.fixture)
        return view

    def type_query(self, control=401, query='Night'):
        self.assertTrue(self.remote.edit(control, query))
        return self.remote.flush()

    def request(self, panel, **changes):
        args = dict(source=self.source, requested=True, scope='local', local=self.reader, picker=lambda *_: 0)
        return self.remote.request_sources(panel, **dict(args, **changes))

    def test_local_and_explicit_details_cost_and_back_stack(self):
        with (patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as read,
              patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan):
            for text in ('N', 'Ni', 'Nig', 'Nigh'):
                self.remote.edit(401, text)
            self.type_query(query=' nIgHt ')
            self.assertEqual((read.call_count, self.probe.call_count, scan.call_count), (1, 2, 0))
            self.assertEqual(self.press('select').panel.title, 'Night 1')
            self.assertEqual((len(self.keys), read.call_count, self.probe.call_count, scan.call_count),
                             (1, 1, 7, 0))
            card = self.press('back', 'right')
            self.assertEqual(card.card, 1)
            self.keys.clear()
            self.probe.reset_mock()
            action = self.press('down')
            self.assertEqual(action.state, 'search_trakt')
            scan.assert_not_called()
            self.assertEqual(self.press('select', 'select').panel.title, 'Night (1)')
            self.assertEqual((len(self.keys), read.call_count, self.probe.call_count, scan.call_count),
                             (3, 1, 9, 1))
            self.assertEqual(self.press('back', 'back'), action)
            self.assertEqual(self.press('up'), card)
            self.assertEqual(self.press('back'), SearchView('input'))
            self.assertEqual(self.press('back'), SearchView('closed'))
            read.assert_called_once()
            scan.assert_called_once()
        self.reader.assert_not_called()
        self.assertEqual(self.source.recorded, ())
        self.assertFalse(self.remote.edit(401, 'Night'))

    def test_last_page_details_stop_and_explicit_search_return_without_rescanning(self):
        titles = tuple(Title('movie', i, f'Night {i}') for i in range(1, 10001))
        lists = [Playlist(i + 1, 'Film', 'viewer', True, titles[i:i + 2000])
                 for i in range(0, len(titles), 2000)]
        catalogue = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.rows = HomeRows(catalogue)
        self.remote = SearchRemote(self.rows)
        self.source = SkinSource(self.rows, lambda: False)
        self.type_query(402)
        card = self.remote.jump(500)
        with (patch.object(catalogue, 'search_titles', wraps=catalogue.search_titles) as scan,
              patch.object(search, '_trakt_page') as lookup):
            self.assertEqual(self.press('select').panel.title, 'Night 9981')
            self.assertEqual(self.press('back'), card)
            self.assertEqual(self.request(self.press('select').panel), 'accepted')
            self.reader.assert_called_once_with(dict(kind='movie', trakt_id=9981))
            callbacks = self.source.local_callbacks
            callbacks.callback('onPlayBackStopped')()
            self.assertEqual(self.remote.take_focus(callbacks), card)
            scan.assert_not_called()
            lookup.assert_not_called()
        card = self.press('right')
        action = self.press('down')
        read = Mock(return_value=self.fixture)
        with patch.object(catalogue, 'search_titles', wraps=catalogue.search_titles) as scan:
            response = self.remote.search_trakt(read=read, cancelled=lambda: False)
            self.assertEqual(response.source, 'trakt')
            self.probe.reset_mock()
            self.assertEqual(self.press('back'), action)
            self.assertEqual(self.probe.call_count, 2)
            self.assertEqual(self.press('up'), card)
            scan.assert_not_called()
        read.assert_called_once_with('Night', 402)

    def test_filtered_page_two_stop_restores_exact_card_once_and_can_continue(self):
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            self.type_query(103, ' nIgHt ')
            local_card = self.press(*(['right'] * 20))
            self.press('down', 'select', 'up', 'right', 'down')
            target = self.press(*(['right'] * 28))
            self.assertEqual((target.source, target.query, target.control, target.page, target.card),
                             ('trakt', ' nIgHt ', 402, 2, 8))
            panel = self.press('select').panel
            self.assertEqual(panel.title, 'Night (29)')
            self.assertEqual(self.request(panel, requested=1), 'ignored')
            self.reader.assert_not_called()
            self.assertEqual(self.request(panel, picker=lambda *_: -1), 'cancelled')
            self.assertEqual(self.source.recorded, ())
            self.assertEqual(self.request(panel), 'accepted')
            self.reader.assert_called_with(dict(kind='movie', trakt_id=29))
            self.assertEqual(self.source.recorded, (FILE,))
            handle = self.source.local_callbacks
            handle.callback('onAVStarted')()
            deliver = handle.callback('onPlayBackStopped')
            self.assertTrue(self.remote.pending)
            self.assertIsNone(self.remote.take_focus(handle))
            self.assertFalse(self.remote.close())
            self.assertFalse(self.remote.edit(401, 'Day'))
            self.assertEqual(self.press('back'), SearchView('busy'))
            deliver()
            self.assertIsNone(self.remote.take_focus(object()))
            self.assertEqual(self.remote.take_focus(handle), target)
            self.assertFalse(self.remote.pending)
            self.assertIsNone(self.remote.take_focus(handle))
            last = self.press(*(['right'] * 12))
            self.assertEqual(last.cards, (('movie', 41, 'Night (41)'),))
            self.assertEqual(self.press('right'), last)
            self.assertEqual(self.press('left').card, 19)
            self.assertEqual(self.press('back', 'up'), local_card)
            scan.assert_called_once()

    def test_local_full_final_page_and_filter_change(self):
        self.type_query(402)
        last = self.press(*(['right'] * 39))
        self.assertEqual((last.page, last.card), (2, 19))
        self.assertEqual(self.press('right'), last)
        self.assertEqual(self.press('select').panel.title, 'Night 40')
        self.assertEqual(self.press('back'), last)
        first = self.press(*(['left'] * 20))
        self.assertEqual((first.page, first.card), (1, 19))
        series = self.press('up', 'right', 'down')
        self.assertEqual(series.cards, (('show', 8, 'Night Series'),))

    def test_miss_cancel_empty_response_and_replacement_input(self):
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            miss = self.type_query(402, 'Day')
            self.assertEqual(miss.state, 'search_trakt')
            self.assertEqual(self.remote.press('select'), miss)
            scan.assert_not_called()
            empty = self.press('select')
            self.assertEqual((empty.source, empty.cards, empty.state), ('trakt', (), 'filter'))
            self.assertEqual(self.press('select', 'down'), empty)
            self.assertTrue(self.remote.edit(401, 'Night'))
            self.assertEqual(self.press('select'), SearchView('input'))
            self.assertEqual(self.remote.flush().source, 'local')
            scan.assert_called_once()

    def test_back_cannot_substitute_a_new_neighbour_for_a_withdrawn_card(self):
        self.type_query()
        self.assertEqual(self.press('down', 'select').source, 'trakt')
        self.catalogue.revoke(5)
        self.assertEqual(self.press('back'), SearchView('selection_lost'))
        self.assertEqual(self.press('up'), SearchView('input'))
        self.assertEqual(self.type_query().cards, (('show', 8, 'Night Series'),))

    def test_filter_round_trip_through_an_empty_page(self):
        self.type_query()
        self.press('right', 'down')
        self.remote.press('select', fixture=(Title('movie', 8, 'Night Sky'),))
        empty = self.press('up', 'left', 'down')
        self.assertEqual((empty.state, empty.control, empty.cards), ('filter', 403, ()))
        self.assertEqual(self.press('select'), empty)
        self.assertEqual(self.press('right', 'down', 'select').panel.title, 'Night Sky')
        self.assertEqual(self.press('back', 'back', 'up').card, 1)

    def test_only_current_panel_and_its_rows_can_dispatch(self):
        self.type_query(402, 'Night 8')
        old = self.press('select').panel
        self.type_query(402, 'Night 8')
        panel = self.press('select').panel
        self.assertEqual(panel, old)
        self.assertEqual(self.request(old), 'invalid')
        other = SkinSource(HomeRows(self.catalogue), lambda: False)
        self.assertEqual(self.request(panel, source=other), 'invalid')
        self.reader.assert_not_called()

        def pick(*_):
            self.assertEqual(self.press('back'), SearchView('busy'))
            self.assertFalse(self.remote.close())
            self.assertEqual(self.request(panel), 'busy')
            return 0

        self.assertEqual(self.request(panel, picker=pick), 'accepted')
        self.reader.assert_called_once_with(MOVIE)
        handle = self.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.catalogue.revoke(5)
        self.assertEqual(self.remote.take_focus(handle), SearchView('selection_lost'))
        self.assertIsNone(self.remote.take_focus(handle))

    def test_episode_requires_an_aired_choice_and_separate_source_action(self):
        card = self.type_query(403)
        panel = self.press('select').panel
        view = SeriesSnapshot(*self.scope, datetime(2026, 12, 1, tzinfo=timezone.utc),
                              [row(EPISODE, False, 44)])
        self.assertEqual(self.request(panel), 'invalid')
        self.assertFalse(self.remote.choose_episode(panel, lambda: view, lambda _: -1))
        self.assertEqual(self.request(panel), 'invalid')
        self.assertTrue(self.remote.choose_episode(panel, lambda: view, lambda _: 0))
        panel = self.press('select').panel
        self.assertEqual(panel.episode, 'S2E3')
        self.reader.assert_not_called()
        self.assertEqual(self.request(panel), 'accepted')
        self.reader.assert_called_once_with(EPISODE)
        handle = self.source.local_callbacks
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.remote.take_focus(handle), card)
        self.assertEqual(self.request(self.press('select').panel), 'invalid')

    def test_access_loss_during_motion_or_details_clears_the_display(self):
        self.type_query()
        def revoke():
            yield self.scope
            self.catalogue.revoke(5)
            yield self.scope

        self.probe.side_effect = revoke()
        self.assertEqual(self.press('right'), SearchView('selection_lost'))
        self.probe.side_effect = None
        self.type_query()
        self.press('select')
        self.probe.return_value = ('other', 5)
        self.assertEqual(self.press('back'), SearchView('selection_lost'))
        self.assertEqual(self.remote.flush(), SearchView('input'))

    def test_no_query_in_representation_or_saved_settings(self):
        card = self.type_query()
        for value in (card, self.remote):
            with self.assertRaises(TypeError):
                copy(value)
            self.assertNotIn('Night', repr(value))
        with self.assertRaisesRegex(PlaylistError, '^invalid_key$'):
            self.remote.press('play')
        self.assertTrue(self.remote.close())
        self.assertEqual(self.remote.flush(), SearchView('closed'))
        self.assertEqual(self.rows.settings(), ())

    def test_local_creator_with_no_title_hits_previews_without_fixture_access(self):
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            self.assertEqual(self.type_query(402, 'viewer').state, 'search_trakt')
            matches = self.remote.matching_lists()
            self.assertEqual(matches.labels, ('First · viewer · Private · Yours',))
            self.assertEqual(self.press('select').preview.cards[0], ('movie', 1, 'Night 1'))
            self.assertEqual(self.press('back'), matches)
            self.assertEqual(self.press('back').state, 'search_trakt')
            scan.assert_not_called()

    def test_matching_lists_restore_local_card_and_retyping_closes_preview(self):
        listing = Playlist(9, 'Night events', 'viewer', True, tuple(Title('movie', i, f'Night {i}') for i in range(1, 41)))
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], self.probe)
        self.remote = SearchRemote(HomeRows(self.catalogue))
        self.type_query()
        prior = self.press('right', 'right')
        self.assertEqual(self.remote.matching_lists().state, 'list')
        self.assertEqual(self.press('back'), prior)
        self.remote.matching_lists()
        self.assertEqual(self.press('select').state, 'preview')
        self.assertEqual(self.type_query(query='Night 17').cards, (('movie', 17, 'Night 17'),))
        self.assertEqual(self.press('back').state, 'input')

    def test_no_list_crosses_access_loss(self):
        self.type_query(query='viewer')
        self.assertEqual(self.remote.matching_lists().state, 'list')
        self.probe.return_value = ('other', 5)
        self.assertEqual(self.press('select').state, 'selection_lost')
        self.assertEqual(self.remote.matching_lists().state, 'invalid')

    def test_empty_list_match_cannot_trigger_search_trakt_on_select(self):
        self.type_query(query='absent')
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            self.assertEqual(self.remote.matching_lists().state, 'empty_lists')
            self.assertEqual(self.press('select').state, 'empty_lists')
            self.assertEqual(self.press('back').state, 'search_trakt')
            scan.assert_not_called()

    def test_explicit_fixture_cannot_open_local_list_search(self):
        self.type_query()
        self.assertEqual(self.press('down', 'select').source, 'trakt')
        self.assertEqual(self.remote.matching_lists().state, 'invalid')
