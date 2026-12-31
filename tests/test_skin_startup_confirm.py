"""Two explicit remote actions under one recording-only startup reservation."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

from test_skin_resume import LOCAL, NOW, REMOTE
from test_skin_source import FILE, MOVIE, local
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_resume import observe_landing
from tools.skin_source import SkinSource
from tools.skin_startup import choose_startup
from tools.skin_view import home_window


class StartupConfirmationTests(TestCase):
    def setUp(self):
        listing = Playlist(5, 'Private', 'viewer', True, (Title('movie', 8, 'Sample'),))
        rows = HomeRows(PlaylistCatalogue('viewer', 4, [listing], lambda: ('viewer', 4)))
        rows.pin(5)
        self.details = open_details(rows, home_window(rows, 201), 5, 'movie', 8)
        self.source = SkinSource(rows, lambda: False)
        self.view = ProgressSnapshot('viewer', 4, MOVIE, 'private cut', 7200, NOW, trakt=REMOTE)
        self.read = Mock(side_effect=lambda: self.view)
        self.picker = Mock(return_value=0)
        self.confirm = Mock(return_value=True)

    def start(self):
        result = self.source.choose(self.details, MOVIE, requested=True, local=[local(MOVIE)], picker=lambda *_: 0)
        self.assertEqual(result, 'accepted')
        self.handle = self.source.local_callbacks
        self.handle.callback('onAVStarted')()

    def choose(self):
        return choose_startup(self.source, self.handle, started_ns=0, as_of=NOW, read=self.read,
                              picker=self.picker, confirm=self.confirm)

    def test_second_position_is_confirmed_without_seeking_or_reopening_the_offer(self):
        self.start()
        self.handle.sample(3900, 7200)()
        self.handle.callback('onPlayBackStopped')()
        self.start()
        self.view = replace(self.view, local=LOCAL)
        self.picker.return_value = 1
        nested = []
        self.confirm.side_effect = lambda *_: nested.append(self.choose()) or True
        self.assertEqual(self.choose(), ('resume', 2400))
        self.assertEqual(nested, [('stale', None)])
        menu, = self.picker.call_args.args
        self.confirm.assert_called_once_with(menu, 1)
        self.assertIn('Trakt', menu.rows[1])
        self.assertIn('different edition', menu.comparison[2])
        self.assertNotIn('private cut', str(menu.comparison))
        self.assertEqual(self.source.recorded, (FILE, FILE))
        self.assertIsNone(self.source._menu._local.current.snapshot().position)
        self.handle.sample(2400, 7200)()
        self.assertTrue(observe_landing(self.source, self.handle, 1))

    def test_duration_only_mismatch_requires_exact_approval(self):
        self.view = replace(self.view, edition='cut', duration=7200.25)
        for answer, expected in ((False, 'cancelled'), (1, 'stale'), (None, 'stale')):
            with self.subTest(answer=answer):
                self.start()
                self.confirm.return_value = answer
                self.assertEqual(self.choose(), (expected, None))
                self.assertEqual(self.choose(), ('stale', None))
                self.confirm.assert_called_once()
                self.confirm.reset_mock()
                self.handle.callback('onPlayBackStopped')()

    def test_no_second_dialog_for_actions_invalid_answers_or_matching_media(self):
        for index, expected in ((1, 'beginning'), (2, 'cancelled'), (-1, 'cancelled'),
                                (False, 'stale'), (('confirm', 0), 'stale'), (3, 'stale')):
            with self.subTest(index=index):
                self.start()
                self.picker.return_value = index
                self.assertEqual(self.choose(), (expected, None))
                self.handle.callback('onPlayBackStopped')()
        self.start()
        self.view = replace(self.view, edition='cut')
        self.picker.return_value = 0
        self.assertEqual(self.choose(), ('resume', 2400))
        self.confirm.assert_not_called()

    def test_changed_private_edition_suppresses_confirmation_even_with_identical_labels(self):
        self.start()
        self.read.side_effect = [self.view, replace(self.view, edition='another cut'), self.view]
        self.assertEqual(self.choose(), ('stale', None))
        self.confirm.assert_not_called()
        self.assertEqual(self.read.call_count, 2)

    def test_shutdown_during_second_read_prevents_another_display(self):
        self.start()

        def recheck():
            if self.picker.called:
                self.source._cancelled = lambda: True
            return self.view

        self.read.side_effect = recheck
        self.assertEqual(self.choose(), ('stale', None))
        self.picker.assert_called_once()
        self.confirm.assert_not_called()

    def test_changed_progress_after_confirmation_cannot_authorize_landing(self):
        self.start()
        self.read.side_effect = [self.view, self.view, replace(self.view, trakt=replace(REMOTE, position=1000))]
        self.assertEqual(self.choose(), ('stale', None))
        self.confirm.assert_called_once()
        self.handle.sample(2400, 7200)()
        self.assertFalse(observe_landing(self.source, self.handle, 1))

    def test_undelivered_stop_in_picker_suppresses_confirmation_and_private_reread(self):
        self.start()
        self.picker.side_effect = lambda _: self.handle.callback('onPlayBackStopped') and 0
        self.assertEqual(self.choose(), ('stale', None))
        self.confirm.assert_not_called()
        self.read.assert_called_once()

    def test_undelivered_error_during_confirmation_vetoes_approval(self):
        self.start()
        self.confirm.side_effect = lambda *_: self.handle.callback('onPlayBackError') and True
        self.assertEqual(self.choose(), ('stale', None))
        self.assertTrue(self.handle.terminal_captured)
        self.assertEqual(self.read.call_count, 2)
