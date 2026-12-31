"""Viewer choices after a separate Home or Search source request."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

from test_skin_resume import LOCAL, NOW, REMOTE
from test_skin_source import FILE, MOVIE, local
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_remote import HomeRemote
from tools.skin_resume import observe_landing
from tools.skin_search_details import request_sources
from tools.skin_search_session import SearchSession
from tools.skin_source import SkinSource
from tools.skin_startup import choose_startup
from tools.skin_subtitles import search_subtitles
from tools.skin_unified_search import local_search


class StartupTests(TestCase):
    def setUp(self):
        self.cards = (Title('movie', 8, 'Sample'),)
        listing = Playlist(5, 'Private', 'viewer', True, self.cards)
        self.rows = HomeRows(PlaylistCatalogue('viewer', 4, [listing], lambda: ('viewer', 4)))
        self.rows.pin(5)
        self.source = SkinSource(self.rows, lambda: False)
        self.args = dict(requested=True, scope='local', local=lambda title: [local(title)], picker=lambda *_: 0)
        self.session = SearchSession(local_search(self.rows, 103, 'Sample'))
        self.page = self.session.search_trakt(self.rows, self.cards)
        self.view = ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, trakt=REMOTE)
        self.read = Mock(side_effect=lambda: self.view)
        self.picker = Mock(return_value=0)

    def search(self):
        selection = self.page.select(self.rows, 'movie', 8)
        self.assertEqual(request_sources(self.source, selection, supplied=None, cloud=None, **self.args), 'accepted')
        self.handle = self.source.local_callbacks

    def choose(self):
        return choose_startup(self.source, self.handle, started_ns=0, as_of=NOW, read=self.read, picker=self.picker)

    def stop(self):
        self.handle.callback('onPlayBackStopped')()
        self.assertEqual(self.source.take_focus(self.handle), (self.page, 0))

    def test_search_separate_choice_then_landing_subtitles_and_return(self):
        self.search()
        self.assertEqual(self.choose(), ('stale', None))
        self.read.assert_not_called()
        self.handle.callback('onAVStarted')()
        self.picker.assert_not_called()
        self.assertEqual(self.choose(), ('resume', 2400))
        menu, = self.picker.call_args.args
        self.assertEqual(menu.rows, ('Resume at 40:00 · Trakt · 2026-12-29 00:00:00 UTC',
                                     'Start from beginning', 'Cancel'))
        self.handle.sample(2400, 7200)()
        self.assertTrue(observe_landing(self.source, self.handle, 1))
        result = search_subtitles(self.source, self.handle, lambda: 'selected', requested=True)
        self.assertEqual(result.state, 'selected')
        self.stop()
        self.assertEqual(self.source.recorded, (FILE,))

    def test_home_start_over_blocks_nested_subtitles_and_returns_to_card(self):
        remote = HomeRemote(self.rows)
        card = remote.press('down')
        panel = remote.press('select').panel
        self.assertEqual(remote.request_sources(panel, self.source, **self.args), 'accepted')
        self.handle = self.source.local_callbacks
        self.handle.callback('onAVStarted')()
        nested = []
        dialog = Mock()

        def beginning(menu):
            nested.append(search_subtitles(self.source, self.handle, dialog, requested=True).state)
            return menu.rows.index('Start from beginning')

        self.picker.side_effect = beginning
        self.assertEqual(self.choose(), ('beginning', None))
        self.assertEqual(nested, ['busy'])
        dialog.assert_not_called()
        self.handle.sample(0, 7200)()
        self.assertTrue(observe_landing(self.source, self.handle, 1))
        self.handle.callback('onPlayBackStopped')()
        self.assertEqual(remote.take_focus(self.handle), card)

    def test_subtitles_first_closes_prompt_even_on_back(self):
        self.search()
        self.handle.callback('onAVStarted')()
        self.assertEqual(search_subtitles(self.source, self.handle, lambda: 'cancelled', requested=True).state,
                         'cancelled')
        self.assertEqual(self.choose(), ('stale', None))
        self.picker.assert_not_called()
        self.stop()

    def test_unknown_clock_keeps_both_positions_and_their_origins(self):
        self.search()
        self.handle.callback('onAVStarted')()
        self.handle.sample(3900, 7200)()
        self.stop()
        self.search()
        self.handle.callback('onAVStarted')()
        self.view = replace(self.view, local=replace(LOCAL, at=None))
        self.picker.return_value = 1
        self.assertEqual(self.choose(), ('resume', 2400))
        menu, = self.picker.call_args.args
        self.assertEqual(menu.rows[0], 'Resume at 65:00 · Local · time unknown')
        self.assertIn('Resume at 40:00 · Trakt', menu.rows[1])

    def test_matching_positions_share_one_row_with_both_times(self):
        self.search()
        self.handle.callback('onAVStarted')()
        self.handle.sample(2400, 7200)()
        self.stop()
        self.search()
        self.handle.callback('onAVStarted')()
        self.view = replace(self.view, local=replace(LOCAL, position=2400))
        self.assertEqual(self.choose(), ('resume', 2400))
        menu, = self.picker.call_args.args
        self.assertEqual(len(menu.rows), 3)
        self.assertIn('Local · 2026-12-28 22:00:00 UTC', menu.rows[0])
        self.assertIn('Trakt · 2026-12-29 00:00:00 UTC', menu.rows[0])

    def test_fractional_duration_difference_stays_visible(self):
        self.search()
        self.handle.callback('onAVStarted')()
        self.view = replace(self.view, duration=7200.25, trakt=replace(REMOTE, position=2400.75))
        self.picker.return_value = ('confirm', 0)
        self.assertEqual(self.choose(), ('resume', 2400.75))
        menu, = self.picker.call_args.args
        self.assertIn('7200.25 seconds', menu.comparison[0])
        self.assertIn('2400.75 seconds', menu.rows[0])

    def test_edition_review_withholds_private_identifiers_and_needs_confirmation(self):
        self.view = replace(self.view, edition='private identifier', duration=6600)
        for answer, decision in ((0, ('stale', None)), (('confirm', 0), ('resume', 2400))):
            self.search()
            self.handle.callback('onAVStarted')()
            self.picker.return_value = answer
            self.assertEqual(self.choose(), decision)
            menu, = self.picker.call_args.args
            self.assertEqual(menu.comparison, ('Current video · 110:00', 'Trakt · 120:00 · different edition'))
            for private in ('private identifier', 'cut', FILE, 'viewer'):
                self.assertNotIn(private, str((menu.heading, menu.comparison, menu.rows)))
            self.stop()

    def test_back_cancel_and_invalid_answers_never_select_an_offset(self):
        for answer, state in ((-1, 'cancelled'), (2, 'cancelled'), (False, 'stale'), ('beginning', 'stale')):
            self.search()
            self.handle.callback('onAVStarted')()
            self.picker.return_value = answer
            self.assertEqual(self.choose(), (state, None))
            self.assertEqual(self.choose(), ('stale', None))
            self.stop()

    def test_closing_search_during_choice_retires_the_start_and_return(self):
        self.search()
        self.handle.callback('onAVStarted')()

        def leave(menu):
            self.session.close()
            return 0

        self.picker.side_effect = leave
        self.assertEqual(self.choose(), ('stale', None))
        self.handle.callback('onPlayBackStopped')()
        self.assertIsNone(self.source.take_focus(self.handle))
