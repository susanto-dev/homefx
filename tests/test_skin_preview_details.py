"""Find one exact title in a matching list and return to that filtered page."""
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock, patch

from test_native_series import row
from test_skin_source import EPISODE, MOVIE, local
from tools.skin_episodes import SeriesSnapshot
from tools.skin_home import HomeRows
from tools.skin_playlists import ListingInfo, Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote
from tools.skin_source import SkinSource


class PreviewDetailsTests(TestCase):
    def setUp(self):
        self.scope = 'viewer', 4
        self.current = Mock(return_value=self.scope)
        # Same name, different IDs. Same ID, different metadata. Same numeric
        # ID, different kinds. Only the chosen list and Find slot are correct.
        alias = Playlist(7, 'Other', 'viewer', True, (
            Title('movie', 8, 'Other name', ListingInfo('Different description')),
            Title('movie', 9, 'Missing'), Title('movie', 10, 'Collection A')))
        prefix = tuple(Title('movie', i, 'Filler') for i in range(100, 1081))
        listing = Playlist(9, 'Collection', 'guest', False, prefix + (
            Title('show', 8, 'Missing'), Title('movie', 3, 'Missing'),
            Title('movie', 8, 'Missing', ListingInfo('Chosen description'))))
        self.catalogue = PlaylistCatalogue(*self.scope, [alias, listing], self.current)
        self.rows = HomeRows(self.catalogue)
        self.search = SearchRemote(self.rows)
        self.source = SkinSource(self.rows, lambda: False)
        self.read = Mock(side_effect=lambda title: [local(title)])
        self.pick = Mock(return_value=0)
        self.preview = self.enterContext(patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview))

    def open(self, control=402, query='Collection'):
        self.search.edit(control, query)
        self.card = self.search.flush()
        self.header = self.search.matching_lists()
        self.search.press('select')
        self.first = self.search.find_title('Missing')
        self.found = self.search.find_title('Missing') if control == 402 else self.first
        self.preview.reset_mock()
        self.current.reset_mock()

    def request(self, panel):
        return self.search.request_sources(panel, self.source, requested=True, scope='local',
                                           local=self.read, picker=self.pick)

    def test_single_select_uses_exact_filtered_match_and_back_resumes_find(self):
        self.open()
        self.assertEqual((self.found.page, self.found.focus), (50, 2))
        with patch.object(self.catalogue, 'search_titles', side_effect=AssertionError):
            view = self.search.press('select')
            self.assertEqual((view.state, view.control), ('details', 402))
            panel = view.panel
            self.assertEqual((panel.kind, panel.title_id, panel.title), ('movie', 8, 'Missing'))
            self.assertIn('Chosen description', panel.description)
            self.assertEqual(panel.actions, ('Choose personal source',))
            self.assertEqual(self.current.call_count, 7)
            self.assertEqual(self.search.find_title('Filler').state, 'invalid')
            self.assertEqual(self.search.pick_page(Mock(side_effect=AssertionError)).state, 'invalid')
            self.assertEqual(self.search.press('back'), self.found)
            self.assertEqual(self.current.call_count, 9)
            self.preview.assert_called_once_with(9, 'movie', page=50)
            self.assertEqual(self.request(panel), 'invalid')
            self.read.assert_not_called()
            self.assertEqual(self.search.find_title('Missing'), self.first)
        self.assertEqual(self.search.press('back'), self.header)
        self.assertEqual(self.search.press('back'), self.card)
        self.assertEqual(self.rows.settings(), ())

    def test_display_edits_cannot_redirect_choice_and_stop_restores_exact_preview(self):
        self.open()
        object.__setattr__(self.found.preview, 'cards', (('movie', 9, 'Missing'),))
        panel = self.search.press('select').panel
        object.__setattr__(panel, 'title_id', 9)
        self.pick.return_value = -1
        self.assertEqual(self.request(panel), 'cancelled')
        self.assertIs(self.search.panel, panel)
        self.pick.return_value = 0
        self.assertEqual(self.request(panel), 'accepted')
        self.assertEqual([call.args[0] for call in self.read.call_args_list], [MOVIE, MOVIE])
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        restored = self.search.take_focus(handle)
        self.assertEqual((restored.page, restored.focus, restored.matched), (50, 2, True))
        self.assertEqual(restored.preview.cards[2], ('movie', 8, 'Missing'))
        self.assertIsNone(self.search.take_focus(handle))
        self.assertEqual(self.search.press('back'), self.header)
        self.assertEqual(self.search.press('back'), self.card)

    def test_creator_only_search_show_still_needs_a_separate_episode_choice(self):
        self.open(403, 'guest')
        self.assertEqual(self.card.state, 'search_trakt')
        panel = self.search.press('select').panel
        self.assertEqual(panel.actions, ('Choose episode',))
        self.assertEqual(self.request(panel), 'invalid')
        self.read.assert_not_called()
        series = SeriesSnapshot(*self.scope, datetime(2026, 12, 1, tzinfo=timezone.utc),
                                [row(EPISODE, False, 44)])
        self.assertTrue(self.search.choose_episode(panel, lambda: series, lambda _: 0))
        self.assertEqual(self.search.press('down').panel.episode, 'S2E3')
        self.read.assert_not_called()
        self.assertEqual(self.search.press('back'), self.found)
        self.assertEqual(self.search.press('back'), self.header)
        self.assertEqual(self.search.press('back'), self.card)

    def test_miss_never_opens_old_slot_and_keyboard_edit_retires_details(self):
        self.open()
        miss = self.search.find_title('Unlisted')
        self.assertFalse(miss.matched)
        self.assertEqual(self.search.press('select'), miss)
        self.search.find_title('Missing')
        panel = self.search.press('select').panel
        self.assertTrue(self.search.edit(402, 'Other name'))
        self.assertEqual(self.request(panel), 'invalid')
        self.read.assert_not_called()
        self.assertEqual(self.search.flush().cards, (('movie', 8, 'Other name'),))

    def test_withdrawal_at_last_profile_check_cannot_substitute_the_alias(self):
        self.open()

        def probe():
            if self.current.call_count == 7:
                self.catalogue.revoke(9)
            return self.scope

        self.current.side_effect = probe
        self.assertEqual(self.search.press('select').state, 'selection_lost')
        self.assertIsNone(self.search.panel)
        self.assertEqual(self.search.flush().state, 'input')

    def test_reentrant_select_cannot_move_find_and_recording_return_rechecks_list(self):
        self.open()
        seen = []

        def probe():
            if not seen:
                seen.append(self.search.press('select').state)
                seen.append(self.search.find_title('Filler').state)
                seen.append(self.search.edit(403, 'Other'))
            return self.scope

        self.current.side_effect = probe
        panel = self.search.press('select').panel
        self.assertEqual(seen, ['busy', 'busy', False])
        self.assertEqual(self.request(panel), 'accepted')
        self.read.assert_called_once_with(MOVIE)
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        self.catalogue.revoke(9)
        handle.callback('onPlayBackStopped')()
        self.assertEqual(self.search.take_focus(handle).state, 'selection_lost')
        self.assertIsNone(self.search.take_focus(handle))
        self.assertEqual(self.search.flush().state, 'input')

    def test_revoked_before_back_or_picker_does_not_use_another_list(self):
        self.open()
        panel = self.search.press('select').panel
        self.catalogue.revoke(9)
        self.assertNotEqual(self.request(panel), 'accepted')
        self.read.assert_not_called()
        self.assertEqual(self.search.press('back').state, 'selection_lost')
        self.assertIsNone(self.search.panel)
