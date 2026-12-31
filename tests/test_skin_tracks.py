"""Manual embedded subtitle requests stay on one Home or Search recording."""
from unittest import TestCase
from unittest.mock import Mock

from test_skin_discovery import MEDIA
from test_skin_resume import NOW, REMOTE
from test_skin_source import FILE, MOVIE, SECOND, local
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_progress import ProgressSnapshot
from tools.skin_resume import resume_local
from tools.skin_source import SkinSource
from tools.skin_subtitles import SubtitleView, search_subtitles, select_subtitle
from tools.skin_unified_search import local_search
from tools.skin_view import home_window


class SkinTrackTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.shutdown = False
        cards = Title('movie', 8, 'Sample'), Title('movie', 9, 'Other')
        listing = Playlist(5, 'Private', 'viewer', True, cards)
        self.catalogue = PlaylistCatalogue(*self.scope, [listing], lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        self.rows.pin(5)
        self.window = home_window(self.rows, 202)
        self.details = open_details(self.rows, self.window, 5, 'movie', 8)
        self.tracks = ['EN', 'private-file.srt', 'en', 'id']
        self.source = SkinSource(self.rows, lambda: self.shutdown, tracks=self.tracks)

    def choose(self):
        return self.source.choose(self.details, MOVIE, requested=True, local=[local(MOVIE)], picker=lambda *_: 0)

    def start(self):
        self.assertEqual(self.choose(), 'accepted')
        handle = self.source.local_callbacks
        handle.callback('onAVStarted')()
        return handle

    def select(self, handle, picker, *, requested=True, preferred=None):
        return select_subtitle(self.source, handle, picker, requested=requested, preferred=preferred)

    def test_numbered_duplicates_keep_original_indices_and_pause(self):
        handle = self.start()
        handle.sample(28, 90)()
        handle.callback('onPlayBackPaused')()
        picker = Mock(return_value=2)
        self.assertEqual(self.select(handle, picker, preferred='EN'), SubtitleView('selected'))
        picker.assert_called_once_with(('1. en (preferred)', '2. Unknown', '3. en (preferred)', '4. id'))
        self.assertEqual(self.source.selected_tracks, (2,))
        self.assertEqual(self.source.recorded, (FILE,))
        state = self.source._menu._local.current.snapshot()
        self.assertEqual((state.state, state.position), ('paused', 28))
        self.assertEqual(search_subtitles(self.source, handle, lambda: 'cancelled', requested=True),
                         SubtitleView('cancelled'))

    def test_search_stop_capture_blocks_choice_until_delivery_then_returns_to_result_once(self):
        results = local_search(self.rows, 401, 'Sample')
        self.details = results.select(self.rows, 'movie', 8)
        handle = self.start()
        pending = []

        def stop(_):
            pending.append(handle.callback('onPlayBackStopped'))
            return 2

        self.assertEqual(self.select(handle, stop), SubtitleView('stale'))
        self.assertIsNone(self.source.take_focus(handle))
        picker = Mock()
        self.assertEqual(self.select(handle, picker), SubtitleView('stale'))
        picker.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())
        pending.pop()()
        self.assertEqual(self.source.take_focus(handle), (results, 0))
        self.assertIsNone(self.source.take_focus(handle))

    def test_explicit_request_only_after_av_start_and_no_same_file_retargeting(self):
        picker = Mock()
        self.assertEqual(self.choose(), 'accepted')
        old = self.source.local_callbacks
        self.assertEqual(self.select(old, picker), SubtitleView('stale'))
        old.callback('onAVStarted')()
        for value in (1, False, None):
            self.assertEqual(self.select(old, picker, requested=value), SubtitleView('ignored'))
        old.callback('onPlayBackStopped')()
        self.start()
        self.assertEqual(self.select(old, picker), SubtitleView('stale'))
        picker.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())

    def test_no_local_tracks_on_supplied_media(self):
        status = self.source.discover(self.details, MOVIE, requested=True, local=None, cloud=None,
                                      supplied=lambda _: [local(MOVIE, MEDIA)], scope='supplied', picker=lambda *_: 0)
        self.assertEqual(status, 'accepted')
        handle = self.source.media_callbacks
        handle.callback('onAVStarted')()
        picker = Mock()
        self.assertEqual(self.select(handle, picker), SubtitleView('stale'))
        picker.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())

    def test_back_invalid_answers_and_private_failure_never_retry_or_fall_back(self):
        handle = self.start()
        for answer, state in ((-1, 'cancelled'), (True, 'invalid'), (4, 'invalid'),
                              (RuntimeError(FILE), 'unavailable')):
            picker = Mock(side_effect=[answer])
            self.assertEqual(self.select(handle, picker), SubtitleView(state))
            picker.assert_called_once()
        picker = Mock()
        self.assertEqual(self.select(handle, picker, preferred=FILE), SubtitleView('invalid'))
        self.tracks.clear()
        self.assertEqual(self.select(handle, picker), SubtitleView('unavailable'))
        picker.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())
        self.assertEqual(self.source.recorded, (FILE,))

    def test_default_recorder_has_no_tracks(self):
        self.source = SkinSource(self.rows, lambda: False)
        picker = Mock()
        self.assertEqual(self.select(self.start(), picker), SubtitleView('unavailable'))
        picker.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())

    def test_back_from_picker_closes_startup_prompt(self):
        handle = self.start()
        view = ProgressSnapshot('viewer', 4, MOVIE, 'cut', 7200, NOW, trakt=REMOTE)
        prompt = Mock(return_value=0)
        self.assertEqual(self.select(handle, lambda _: -1), SubtitleView('cancelled'))
        decision = resume_local(self.source, handle, started_ns=0, as_of=NOW, read=lambda: view, prompt=prompt)
        self.assertIsNone(decision[1])
        prompt.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())

    def test_stream_fixture_is_bound_to_first_local_title_and_file_across_replays(self):
        self.start().callback('onPlayBackStopped')()
        picker = Mock(return_value=0)
        for title, path in ((MOVIE, SECOND), (dict(MOVIE, trakt_id=9), FILE)):
            details = open_details(self.rows, self.window, 5, 'movie', title['trakt_id'])
            result = self.source.choose(details, title, requested=True, local=[local(title, path)],
                                        picker=lambda *_: 0)
            self.assertEqual(result, 'accepted')
            handle = self.source.local_callbacks
            handle.callback('onAVStarted')()
            self.assertEqual(self.select(handle, picker), SubtitleView('unavailable'))
            handle.callback('onPlayBackStopped')()
        picker.assert_not_called()
        self.assertEqual(self.select(self.start(), picker), SubtitleView('selected'))
        self.assertEqual(self.source.selected_tracks, (0,))

    def test_dialog_reservation_survives_stop_until_picker_returns(self):
        handle = self.start()
        nested = []
        dialog = Mock()

        def choose(_):
            handle.callback('onPlayBackStopped')()
            nested.extend([self.select(handle, dialog), search_subtitles(self.source, handle, dialog, requested=True),
                           self.choose(), self.source.take_focus(handle)])
            return 0

        self.assertEqual(self.select(handle, choose), SubtitleView('stale'))
        self.assertEqual(nested, [SubtitleView('busy'), SubtitleView('busy'), 'busy', None])
        dialog.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())
        self.assertEqual(self.source.take_focus(handle), (self.window, 0, 0))

    def test_account_replacement_even_at_same_generation_vetoes_choice(self):
        handle = self.start()

        def switch(_):
            self.scope = ('other', 4)
            return 0

        self.assertEqual(self.select(handle, switch), SubtitleView('stale'))
        self.assertEqual(self.source.selected_tracks, ())

    def test_stream_change_shutdown_and_row_loss_veto_choice(self):
        handle = self.start()

        def change(_):
            self.tracks.reverse()
            return 0

        def shutdown(_):
            self.shutdown = True
            return 0

        def withdraw(_):
            self.catalogue.revoke(5)
            return 0

        for action in (change, shutdown, withdraw):
            self.assertEqual(self.select(handle, action), SubtitleView('stale'))
            self.shutdown = False
        self.assertEqual(self.source.selected_tracks, ())

    def test_replaced_setter_does_not_receive_index(self):
        handle = self.start()
        setter = Mock()

        def replace(_):
            self.source._recorder.setSubtitleStream = setter
            return 1

        self.assertEqual(self.select(handle, replace), SubtitleView('stale'))
        setter.assert_not_called()
        self.assertEqual(self.source.selected_tracks, ())

    def test_last_profile_probe_can_withdraw_stream_before_recording(self):
        handle = self.start()
        before = []

        def count():
            if not self.source.selected_tracks:
                before.append(probe.call_count)
            return self.scope

        probe = Mock(side_effect=count)
        self.catalogue._probe = probe
        self.assertEqual(self.select(handle, lambda _: 0), SubtitleView('selected'))
        target = before[-1]
        probe.reset_mock()

        def withdraw():
            if probe.call_count == target:
                self.tracks.pop()
            return self.scope

        probe.side_effect = withdraw
        picker = Mock(return_value=3)
        self.assertEqual(self.select(handle, picker), SubtitleView('stale'))
        picker.assert_called_once()
        self.assertEqual(self.source.selected_tracks, (0,))

    def test_stop_after_append_is_uncertain_and_never_replayed(self):
        handle = self.start()
        pending = []

        def cancelled():
            if self.source.selected_tracks and not pending:
                pending.append(handle.callback('onPlayBackStopped'))
            return False

        self.source._cancelled = cancelled
        picker = Mock(return_value=1)
        self.assertEqual(self.select(handle, picker), SubtitleView('uncertain'))
        self.assertEqual(self.select(handle, picker), SubtitleView('stale'))
        self.assertEqual(self.source.selected_tracks, (1,))
        picker.assert_called_once()
