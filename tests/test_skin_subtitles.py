"""A local recording keeps Home focus and Kodi's pause state across a manual search."""
from unittest import TestCase
from unittest.mock import Mock

from test_skin_source import FILE, MOVIE, local
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_source import SkinSource
from tools.skin_subtitles import SubtitleView, search_subtitles
from tools.skin_view import home_window


class SkinSubtitleTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        listing = Playlist(5, 'Private list', 'viewer', True, (Title('movie', 8, 'Private title'),))
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        self.window = home_window(self.rows, 202)
        self.details = open_details(self.rows, self.window, 5, 'movie', 8)
        self.source = SkinSource(self.rows, lambda: False)

    def choose(self):
        return self.source.choose(self.details, MOVIE, requested=True, local=[local(MOVIE)], picker=lambda *_: 0)

    def start(self):
        self.assertEqual(self.choose(), 'accepted')
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        return handle

    def search(self, handle, dialog, requested=True):
        return search_subtitles(self.source, handle, dialog, requested=requested)

    def test_explicit_action_after_av_start_only_and_no_old_dialog_on_replay(self):
        dialog = Mock()
        self.assertEqual(self.choose(), 'accepted')
        old = self.source.local_callbacks
        self.assertEqual(self.search(old, dialog), SubtitleView('stale'))
        old.callback('onAVStarted')()
        for value in (1, False, None):
            self.assertEqual(self.search(old, dialog, value), SubtitleView('ignored'))
        old.callback('onPlayBackStopped')()
        self.start()
        self.assertEqual(self.search(old, dialog), SubtitleView('stale'))
        dialog.assert_not_called()

    def test_cancel_preserves_pause_progress_and_reservation_for_an_explicit_new_request(self):
        handle = self.start()
        handle.sample(27, 90)()
        handle.callback('onPlayBackPaused')()
        dialog = Mock(return_value='cancelled')
        self.assertEqual(self.search(handle, dialog), SubtitleView('cancelled'))
        dialog.assert_called_once_with()
        observed = self.source._menu._local.current.snapshot()
        self.assertEqual((observed.state, observed.position), ('paused', 27))
        dialog.return_value = 'selected'
        self.assertEqual(self.search(handle, dialog).state, 'selected')
        self.assertEqual(self.source.recorded, (FILE,))

    def test_fixed_guidance_never_exposes_error_or_retries(self):
        handle = self.start()
        for response, state, hint in ((401, 'login_required', 'Sign in'), (406, 'quota', 'daily'),
                                      (429, 'throttled', 'later'), ('no_match', 'no_match', 'No matching'),
                                      (RuntimeError('Private error'), 'unavailable', 'unavailable'),
                                      (FILE, 'unavailable', 'unavailable')):
            with self.subTest(state=state):
                dialog = Mock(side_effect=[response])
                view = self.search(handle, dialog)
                self.assertEqual(view.state, state)
                self.assertIn(hint, view.message)
                self.assertNotIn('Private', repr(view))
                self.assertNotIn(FILE, repr(view))
                dialog.assert_called_once_with()
        self.assertEqual(self.source.recorded, (FILE,))

    def test_stop_during_dialog_drops_result_and_defers_single_home_return(self):
        handle = self.start()
        nested = Mock()
        during = []

        def dialog():
            handle.callback('onPlayBackStopped')()
            during.extend([self.source.take_focus(handle), self.search(handle, nested), self.choose()])
            return 'selected'

        self.assertEqual(self.search(handle, dialog), SubtitleView('stale'))
        self.assertEqual(during, [None, SubtitleView('busy'), 'busy'])
        nested.assert_not_called()
        self.assertEqual(self.source.take_focus(handle), (self.window, 0, 0))
        self.assertIsNone(self.source.take_focus(handle))

    def test_pending_terminal_callback_suppresses_guidance_until_delivery(self):
        handle = self.start()
        pending = []

        def dialog():
            pending.append(handle.callback('onPlayBackEnded'))
            return 429

        self.assertEqual(self.search(handle, dialog), SubtitleView('stale'))
        self.assertIsNone(self.source.take_focus(handle))
        pending[0]()
        self.assertEqual(self.source.take_focus(handle), (self.window, 0, 0))

    def test_switch_during_dialog_suppresses_previous_profile_result(self):
        handle = self.start()

        def dialog():
            self.scope = ('other', 4)
            return 401

        self.assertEqual(self.search(handle, dialog), SubtitleView('stale'))

    def test_list_withdrawal_during_native_file_check_blocks_dialog(self):
        handle = self.start()
        dialog = Mock()

        def playing_file():
            self.catalogue.revoke(5)
            return FILE

        self.source._menu._local.current._playing_file = playing_file
        self.assertEqual(self.search(handle, dialog), SubtitleView('stale'))
        dialog.assert_not_called()
        self.assertEqual(self.source.recorded, (FILE,))

    def test_final_card_probe_cannot_open_search_over_another_file(self):
        self.check_last_probe('file')

    def test_final_card_probe_cannot_open_search_after_shutdown(self):
        self.check_last_probe('shutdown')

    def test_final_card_probe_cannot_show_guidance_over_another_file(self):
        self.check_last_probe('file', after_dialog=True)

    def check_last_probe(self, change, *, after_dialog=False):
        handle = self.start()
        probe = Mock(return_value=self.scope)
        self.catalogue._probe = probe
        opening = []
        self.search(handle, lambda: opening.append(probe.call_count))
        target = probe.call_count if after_dialog else opening[0]
        probe.reset_mock()

        def interrupt():
            if probe.call_count == target:
                if change == 'shutdown':
                    self.source._cancelled = lambda: True
                else:
                    self.source._recorder.items.append('/homefx-rehearsal/two.mp4')
            return self.scope

        probe.side_effect = interrupt
        dialog = Mock(return_value=401)
        result = self.search(handle, dialog)
        self.assertEqual(dialog.call_count, int(after_dialog))
        self.assertEqual(result, SubtitleView('stale'))

    def test_replaced_reader_before_search_cannot_claim_original_file(self):
        handle = self.start()
        other = type(self.source._recorder)()
        other.items.append(FILE)
        session = self.source._menu._local
        session._playing_file = session.current._playing_file = other.getPlayingFile
        dialog = Mock(return_value=401)
        self.assertEqual(self.search(handle, dialog), SubtitleView('stale'))
        dialog.assert_not_called()

    def test_missing_dialog_only_gives_guidance_on_original_file(self):
        handle = self.start()
        self.assertEqual(self.search(handle, None).state, 'unavailable')
        self.source._recorder.items.append('/homefx-rehearsal/two.mp4')
        self.assertEqual(self.search(handle, None), SubtitleView('stale'))

    def test_identical_file_on_replacement_recorder_suppresses_guidance(self):
        handle = self.start()

        def replace():
            self.source._recorder = type(self.source._recorder)()
            self.source._recorder.items.append(FILE)
            return 'selected'

        self.assertEqual(self.search(handle, replace), SubtitleView('stale'))

    def test_withdrawal_during_last_shutdown_probe_suppresses_guidance(self):
        handle = self.start()
        cancelled = Mock(return_value=False)
        self.source._cancelled = cancelled
        self.assertEqual(self.search(handle, lambda: 401).state, 'login_required')
        target = cancelled.call_count
        cancelled.reset_mock()

        def revoke():
            if cancelled.call_count == target:
                self.catalogue.revoke(5)
            return False

        cancelled.side_effect = revoke
        self.assertEqual(self.search(handle, lambda: 401), SubtitleView('stale'))
