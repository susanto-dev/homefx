"""Direct remote selection within one local or explicitly loaded Search page."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_source import MOVIE, local
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView
from tools.skin_source import SkinSource


class SearchResultPickerTests(TestCase):
    def setUp(self):
        scope = 'viewer', 4
        self.profile = Mock(return_value=scope)
        self.titles = tuple(Title('movie', i + 100, f'Film {i}') for i in range(38))
        self.titles += (Title('show', 8, 'Film [same]'), Title('movie', 8, 'Film [same]'))
        listing = Playlist(5, 'Collection', 'viewer', True, self.titles)
        self.catalogue = PlaylistCatalogue(*scope, [listing], self.profile)
        self.rows = HomeRows(self.catalogue)
        self.remote = SearchRemote(self.rows)
        self.remote.edit(401, 'Film')
        self.remote.flush()
        self.page = self.remote.jump(2)
        self.profile.reset_mock()

    def test_local_last_slot_matches_nineteen_steps_and_select_with_fewer_probes(self):
        prompt = Mock(side_effect=[1, 9])
        with patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles) as read:
            direct = self.remote.pick_title(prompt)
            direct_cost = self.profile.call_count, read.call_count
            self.assertEqual((direct.panel.title_id, direct.panel.kind), (8, 'movie'))
            self.assertEqual(prompt.call_count, 2)
            self.assertEqual(prompt.call_args.args[0][-2:], ('19 · Series · Film (same)', '20 · Movie · Film (same)'))
            self.assertEqual(self.remote.press('back'), replace(self.page, card=19))
            self.remote.edit(401, 'Film')
            self.remote.flush()
            self.assertEqual(self.remote.jump(2), self.page)
            self.profile.reset_mock()
            read.reset_mock()
            for _ in range(19):
                self.remote.press('right')
            self.assertEqual(self.remote.press('select'), direct)
            self.assertEqual((direct_cost, (self.profile.call_count, read.call_count)), ((11, 0), (43, 0)))

    def test_one_explicit_lookup_through_recording_return_and_back(self):
        origin = self.remote.press('right')
        action = self.remote.press('down')
        read = Mock(return_value=self.titles)
        self.remote.search_trakt(read=read, cancelled=lambda: False)
        page = self.remote.jump(2)
        panel = self.remote.pick_title(Mock(side_effect=[1, 9])).panel
        source = SkinSource(self.rows, lambda: False)
        self.assertEqual(source.recorded, ())
        reader = Mock(return_value=[local(MOVIE)])
        self.assertEqual(self.remote.request_sources(panel, source, requested=True, local=reader,
                                                     scope='local', picker=lambda *_: 0), 'accepted')
        reader.assert_called_once_with(MOVIE)
        handle = source.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.remote.take_focus(handle), replace(page, card=19))
        self.assertEqual(self.remote.press('back'), action)
        self.assertEqual(self.remote.press('up'), origin)
        read.assert_called_once_with('Film', 401)

    def test_short_page_requires_explicit_series_choice(self):
        self.remote.edit(403, 'Film')
        card = self.remote.flush()
        prompt = Mock(side_effect=[None, 0])
        self.assertEqual(self.remote.pick_title(prompt), card)
        self.assertEqual(self.remote.pick_title(prompt).panel.actions, ('Choose episode',))
        self.assertEqual(prompt.call_args.args, (('1 · Series · Film (same)',), 0))
        self.assertEqual(self.remote.pick_title(prompt), SearchView('invalid'))
        self.assertEqual(self.remote.press('back'), card)

    def test_cancel_on_another_group_keeps_slot_without_title_scan(self):
        card = self.remote.press('right')
        with patch.object(self.catalogue, 'search_titles', side_effect=AssertionError):
            for answers in ([True], [1, -1], [1, None], [0, RuntimeError()]):
                prompt = Mock(side_effect=answers)
                self.assertEqual(self.remote.pick_title(prompt), card)
                self.assertIsNone(self.remote.panel)
            self.assertEqual(prompt.call_args.args[1], 1)

    def test_withdrawal_during_first_dialog_blocks_labels_and_nested_choice(self):
        nested = []

        def withdraw(*_):
            nested.append(self.remote.pick_title(Mock()))
            self.catalogue.revoke(5)
            return 1

        prompt = Mock(side_effect=withdraw)
        self.assertEqual(self.remote.pick_title(prompt), SearchView('selection_lost'))
        self.assertEqual(nested, [SearchView('busy')])
        prompt.assert_called_once()
        self.assertEqual(self.remote.press('select'), SearchView('input'))

    def test_profile_loss_during_cancel_clears_trakt_cards(self):
        def cancel(*_):
            self.profile.return_value = 'other', 5

        self.remote.press('down')
        self.assertEqual(self.remote.pick_title(Mock()), SearchView('invalid'))
        self.remote.press('select', fixture=self.titles)
        self.assertEqual(self.remote.pick_title(Mock(side_effect=cancel)), SearchView('selection_lost'))
        self.assertIsNone(self.remote.panel)

    def test_empty_list_search_cannot_open_hidden_result(self):
        self.assertEqual(self.remote.matching_lists(), SearchView('empty_lists'))
        prompt = Mock()
        self.assertEqual(self.remote.pick_title(prompt), SearchView('invalid'))
        prompt.assert_not_called()
        self.assertEqual(self.remote.press('back'), self.page)
