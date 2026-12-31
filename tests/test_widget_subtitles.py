"""Widget-origin subtitle requests remain bound to one active recording."""
from unittest import TestCase
from unittest.mock import Mock, patch

from widget_fixtures import WidgetDirectoryFixture
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult
from tools.native_tracks import _snapshot
from tools.widget_source import WidgetSource
from tools.widget_subtitles import set_subtitle_visibility
from tools.widget_subtitles import TrackRecorder, search_subtitles, select_subtitle


def assert_terminal_veto(case, source, handle, *, deliver):
    """Capture between the setter's last ownership probe and its in-memory append."""
    player = source.track_player(handle)
    picker = Mock(return_value=1)
    pending = []
    delivered = []

    def capture(values):
        snapshot = _snapshot(values)
        if picker.called and not pending:
            pending.append(handle.callback('onPlayBackStopped'))
            if deliver:
                delivered.append(pending[0]())
        return snapshot

    with patch('tools.widget_subtitles._snapshot', capture):
        result = select_subtitle(source, handle, picker, requested=True)
    case.assertTrue(handle.terminal_captured)
    case.assertEqual(delivered, [EventResult.ACCEPTED] if deliver else [])
    if not deliver:
        case.assertEqual(pending[0](), EventResult.ACCEPTED)
    case.assertEqual(player.selected, [])
    case.assertEqual(result, 'stale')
    picker.assert_called_once()
    with case.assertRaises(ValueError):
        player.setSubtitleStream(1)


def assert_replaced_recorder_veto(case, source, handle, replace):
    """The same file and labels on another player cannot transfer the choice."""
    player = source.track_player(handle)
    other = TrackRecorder(player.tracks.copy())
    other.items = player.items.copy()

    def redirect(_):
        replace(other)
        return 1

    picker = Mock(side_effect=redirect)
    result = select_subtitle(source, handle, picker, requested=True)
    picker.assert_called_once()
    case.assertEqual((player.selected, other.selected), ([], []))
    case.assertEqual(result, 'stale')


class WidgetSubtitleTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.movie = ListOrigin(self.ref, self.library.widget_list(self.ref), 0)
        self.tracks = ['private-file.srt', 'en', 'id']
        self.generation = 4
        self.source = WidgetSource(4, lambda: self.abort, lambda: self.generation, tracks=self.tracks)
        self.calls.clear()

    def choose(self, scope='local'):
        def reader(identity):
            fixture = '/homefx-rehearsal/movie.mkv' if scope == 'local' else 'https://media.example/one.mp4'
            return [dict(identity=identity, authorized=True, generation=4, fixture=fixture)]
        result = self.source.discover(self.movie, requested=True, local=reader, supplied=reader,
                                      cloud=None, scope=scope, picker=lambda *_: 0)
        self.assertEqual(result, 'accepted')
        return self.source.local_callbacks if scope == 'local' else self.source.media_callbacks

    def start(self):
        handle = self.choose()
        handle.callback('onAVStarted')()
        return handle

    def test_local_visibility_during_pause_without_discovery_or_track_selection(self):
        handle = self.start()
        player = self.source._local
        with patch.object(player, 'getAvailableSubtitleStreams', side_effect=AssertionError):
            self.assertEqual(set_subtitle_visibility(self.source, handle, False, requested=True), 'recorded')
            self.assertEqual(handle.callback('onPlayBackPaused')(), EventResult.ACCEPTED)
            self.assertEqual(set_subtitle_visibility(self.source, handle, True, requested=True), 'recorded')
        self.assertEqual(self.source.visibility_requests, (False, True))
        self.assertEqual(player.selected, [])

    def test_visibility_needs_an_explicit_boolean_and_live_local_handle(self):
        handle = self.choose()
        change = set_subtitle_visibility
        self.assertEqual(change(self.source, handle, False, requested=True), 'stale')
        handle.callback('onAVStarted')()
        self.assertEqual(change(self.source, handle, False, requested=1), 'ignored')
        self.assertEqual(change(self.source, handle, 1, requested=True), 'invalid')
        stop = handle.callback('onPlayBackStopped')
        self.assertEqual(change(self.source, handle, True, requested=True), 'stale')
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(self.source._local.visibility, [])

    def test_supplied_widget_cannot_redirect_a_local_visibility_request(self):
        handle = self.choose('supplied')
        handle.callback('onAVStarted')()
        self.assertEqual(set_subtitle_visibility(self.source, handle, True, requested=True), 'stale')
        self.assertEqual(self.source._local.visibility, [])

    def test_visibility_rejects_replaced_sink_or_another_reserved_source_action(self):
        handle = self.start()
        with self.source._menu._lock:
            self.assertEqual(set_subtitle_visibility(self.source, handle, False, requested=True), 'busy')
        self.source._local.visibility = []
        self.assertEqual(set_subtitle_visibility(self.source, handle, True, requested=True), 'stale')
        self.assertEqual(self.source.visibility_requests, ())
        self.assertEqual(self.source._local.visibility, [])

    def test_visibility_is_uncertain_on_late_list_loss_and_never_repeats(self):
        handle = self.start()
        guard = self.movie._guard

        def withdraw():
            if self.source._local.visibility:
                self.preferences.save('synthetic-a', [])
            return guard()

        self.movie._guard = withdraw
        self.assertEqual(set_subtitle_visibility(self.source, handle, False, requested=True), 'uncertain')
        self.assertEqual(set_subtitle_visibility(self.source, handle, False, requested=True), 'stale')
        self.assertEqual(self.source._local.visibility, [False])

    def test_manual_paused_choice_redacts_paths_and_keeps_duplicate_language_slots(self):
        handle = self.start()
        self.tracks.append('EN')
        handle.callback('onPlayBackPaused')()
        picker = Mock(return_value=3)
        self.assertEqual(select_subtitle(self.source, handle, picker, preferred='en', requested=True), 'selected')
        picker.assert_called_once_with(('1. Unknown', '2. en (preferred)', '3. id', '4. en (preferred)'))
        self.assertEqual(self.source._local.selected, [3])
        self.assertEqual(self.source._menu._local.current.snapshot().state, 'paused')
        self.assertEqual(self.calls, [])
        with self.assertRaises(ValueError):
            self.source._local.setSubtitleStream(3)

    def test_rejects_before_start_implicit_old_or_unconfigured_direct_controls(self):
        old = self.choose()
        dialog = Mock()
        for action in (select_subtitle, search_subtitles):
            self.assertEqual(action(self.source, old, dialog, requested=True), 'stale')
        old.callback('onAVStarted')()
        for action in (select_subtitle, search_subtitles):
            self.assertEqual(action(self.source, old, dialog, requested=1), 'ignored')
        old.callback('onPlayBackStopped')()
        current = self.choose('supplied')
        current.callback('onAVStarted')()
        for handle in (old, current):
            for action in (select_subtitle, search_subtitles):
                self.assertEqual(action(self.source, handle, dialog, requested=True), 'stale')
        dialog.assert_not_called()

    def test_same_file_replacement_before_controls_cannot_inherit_dispatch(self):
        handle = self.start()
        session = self.source._menu._local
        original = self.source._local
        other = TrackRecorder(original.tracks.copy())
        other.items = original.items.copy()
        self.source._local = session.current._player = session._player = other
        session.current._playing_file = session._playing_file = other.getPlayingFile
        for action, answer in ((select_subtitle, 1), (search_subtitles, 'selected')):
            with self.subTest(action=action.__name__):
                dialog = Mock(return_value=answer)
                self.assertEqual(action(self.source, handle, dialog, requested=True), 'stale')
                dialog.assert_not_called()
        self.assertEqual((original.selected, other.selected), ([], []))

    def test_picker_cannot_replace_the_local_selection_player(self):
        handle = self.start()

        def replace(other):
            self.source._menu._local.current._player = other

        assert_replaced_recorder_veto(self, self.source, handle, replace)

    def test_withdrawal_after_picker_vetoes_the_actual_setter(self):
        handle = self.start()

        def withdraw(labels):
            self.preferences.save('synthetic-a', [])
            return 1

        self.assertEqual(select_subtitle(self.source, handle, withdraw, requested=True), 'stale')
        self.assertEqual(self.source._local.selected, [])

    def test_same_generation_profile_switch_in_picker_vetoes_local_and_supplied(self):
        for scope in ('local', 'supplied'):
            with self.subTest(scope=scope):
                self.source = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-a',
                                           tracks=self.tracks, media_tracks=self.tracks)
                handle = self.choose(scope)
                handle.callback('onAVStarted')()
                player = self.source.track_player(handle)

                def switch(_):
                    self.source._account = 'synthetic-b'
                    return 1

                picker = Mock(side_effect=switch)
                self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
                self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
                picker.assert_called_once()
                self.assertEqual(player.selected, [])
                with self.assertRaises(ValueError):
                    player.setSubtitleStream(1)

    def test_same_callback_with_replaced_saved_view_cannot_authorize_a_choice(self):
        handle = self.start()
        replacement = ListOrigin(self.ref, self.library.widget_list(self.ref), 0)

        def redirect(_):
            self.source._return = handle, replacement
            return 1

        self.assertEqual(select_subtitle(self.source, handle, redirect, requested=True), 'stale')
        self.assertEqual(self.source._local.selected, [])

    def test_withdrawal_on_last_generation_check_prevents_local_search(self):
        handle = self.start()
        probe = Mock(return_value=4)
        self.source._current = probe
        counts = []
        search_subtitles(self.source, handle, lambda: counts.append(probe.call_count), requested=True)
        self.assertEqual(len(counts), 1)
        probe.reset_mock()

        def withdraw():
            if probe.call_count == counts[0]:
                self.preferences.save('synthetic-a', [])
            return 4

        probe.side_effect = withdraw
        dialog = Mock()
        self.assertEqual(search_subtitles(self.source, handle, dialog, requested=True), 'stale')
        dialog.assert_not_called()
        self.assertFalse(self.movie.valid())

    def test_generation_check_after_track_choice_cannot_apply_to_withdrawn_list(self):
        handle = self.start()
        picker = Mock(return_value=1)

        def generation():
            if picker.called:
                self.preferences.save('synthetic-a', [])
            return 4

        self.source._current = generation
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
        picker.assert_called_once()
        self.assertEqual(self.source._local.selected, [])
        self.assertFalse(self.movie.valid())

    def test_last_row_check_cannot_replace_player_before_search(self):
        self.check_last_row(search=True)

    def test_last_row_check_cannot_replace_player_before_setter(self):
        self.check_last_row(search=False)

    def test_shutdown_in_last_row_check_blocks_search(self):
        self.check_last_row(search=True, change='shutdown')

    def test_shutdown_in_last_row_check_blocks_setter(self):
        self.check_last_row(search=False, change='shutdown')

    def test_generation_switch_in_last_row_check_blocks_search(self):
        self.check_last_row(search=True, change='generation')

    def test_generation_switch_in_last_row_check_blocks_setter(self):
        self.check_last_row(search=False, change='generation')

    def check_last_row(self, *, search, change='player'):
        handle = self.start()
        player = self.source._local
        guard = self.movie._guard
        stops = []
        before_setter = []

        def count():
            if not player.selected:
                before_setter.append(probes.call_count)
            return guard()

        probes = Mock(side_effect=count)
        self.movie._guard = probes

        def dialog(*args):
            stops.append(probes.call_count)
            return 1

        action = search_subtitles if search else select_subtitle
        action(self.source, handle, dialog, requested=True)
        target = stops[0] if search else before_setter[-1]
        probes.reset_mock()

        def interrupt():
            if probes.call_count == target:
                if change == 'generation':
                    self.generation += 1
                elif change == 'shutdown':
                    self.source._cancelled = lambda: True
                else:
                    self.source._local = TrackRecorder(self.tracks)
            return guard()

        probes.side_effect = interrupt
        choice = Mock(return_value=2)
        result = action(self.source, handle, choice, requested=True)
        if change == 'generation':
            self.assertEqual(self.generation, 5)
            self.assertTrue(self.movie.valid())
        elif change == 'shutdown':
            self.assertTrue(self.source._cancelled())
        else:
            self.assertIsNot(self.source._local, player)
        if search:
            choice.assert_not_called()
        else:
            self.assertEqual(player.selected, [1])
        self.assertEqual(result, 'stale')

    def test_profile_change_in_last_view_probe_blocks_local_search(self):
        handle = self.start()
        guard = self.movie._guard
        probes = []

        def switch():
            guard()
            probes.append(True)
            if len(probes) == 2:
                self.source._menu._resume_account = 'synthetic-b'

        self.movie._guard = switch
        dialog = Mock(return_value='selected')
        self.assertEqual(search_subtitles(self.source, handle, dialog, requested=True), 'stale')
        dialog.assert_not_called()

    def test_final_origin_probe_cannot_retarget_a_track(self):
        handle = self.start()
        guard = self.movie._guard
        picked = False

        def choose(labels):
            nonlocal picked
            picked = True
            return 0

        def reorder():
            if picked:
                self.tracks.reverse()
            return guard()

        self.movie._guard = reorder
        self.assertEqual(select_subtitle(self.source, handle, choose, requested=True), 'stale')
        self.assertEqual(self.source._local.selected, [])

    def test_cancellation_and_empty_list_do_not_trigger_search(self):
        handle = self.start()
        self.assertEqual(select_subtitle(self.source, handle, lambda _: -1, requested=True), 'cancelled')
        self.tracks.clear()
        picker = Mock()
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'unavailable')
        picker.assert_not_called()
        self.assertEqual(self.source._local.selected, [])

    def test_search_never_sends_metadata_or_exposes_private_answers(self):
        handle = self.start()
        for answer, state in ((401, 'login_required'), (429, 'throttled'), ('no_match', 'no_match'),
                              ('private', 'unavailable'), (RuntimeError('private'), 'unavailable')):
            dialog = Mock(side_effect=[answer])
            self.assertEqual(search_subtitles(self.source, handle, dialog, requested=True), state)
            dialog.assert_called_once_with()
        self.assertEqual(self.source._local.selected, [])
        self.assertEqual(self.calls, [])

    def test_stop_drops_search_result_and_reserves_focus_until_dialog_closes(self):
        handle = self.start()
        fresh = self.reopen().widget_list(self.ref)
        observed = []

        def dialog():
            handle.callback('onPlayBackStopped')()
            observed.append(select_subtitle(self.source, handle, Mock(), requested=True))
            observed.append(self.source.take_focus(handle, self.ref, fresh))
            return 'selected'

        self.assertEqual(search_subtitles(self.source, handle, dialog, requested=True), 'stale')
        self.assertEqual(observed, ['busy', None])
        self.assertEqual(self.source.take_focus(handle, self.ref, fresh), 0)

    def test_generation_switch_at_final_result_cannot_confirm_or_retry_a_sent_choice(self):
        handle = self.start()
        guard = self.movie._guard
        probes = Mock(wraps=guard)
        self.movie._guard = probes
        self.assertEqual(select_subtitle(self.source, handle, lambda _: 1, requested=True), 'selected')
        final = probes.call_count
        probes.reset_mock()

        def switch():
            if probes.call_count == final:
                self.generation += 1
            return guard()

        probes.side_effect = switch
        picker = Mock(return_value=2)
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'uncertain')
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
        picker.assert_called_once()
        self.assertEqual(self.source._local.selected, [1, 2])

    def test_post_dispatch_access_loss_is_uncertain_and_never_retried(self):
        handle = self.start()
        guard = self.movie._guard

        def withdraw():
            if self.source._local.selected:
                self.preferences.save('synthetic-a', [])
            return guard()

        self.movie._guard = withdraw
        picker = Mock(return_value=2)
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'uncertain')
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
        picker.assert_called_once()
        self.assertEqual(self.source._local.selected, [2])

    def test_stop_captured_during_final_origin_check_blocks_search(self):
        handle = self.start()
        guard = self.movie._guard
        probes = []

        def stop():
            probes.append(len(probes))
            if len(probes) == 2:
                handle.callback('onPlayBackStopped')
            return guard()

        self.movie._guard = stop
        dialog = Mock(return_value='selected')
        self.assertEqual(search_subtitles(self.source, handle, dialog, requested=True), 'stale')
        dialog.assert_not_called()

    def test_no_configured_local_tracks_still_allows_manual_local_search(self):
        self.source = WidgetSource(4, lambda: False, lambda: 4)
        handle = self.start()
        picker = Mock()
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'unavailable')
        picker.assert_not_called()
        dialog = Mock(return_value='selected')
        self.assertEqual(search_subtitles(self.source, handle, dialog, requested=True), 'selected')
        dialog.assert_called_once_with()

    def test_refresh_while_validating_labels_blocks_picker(self):
        handle = self.start()
        guard = self.movie._guard
        probes = []

        def change():
            probes.append(None)
            if len(probes) == 2:
                self.tracks.reverse()
            return guard()

        self.movie._guard = change
        picker = Mock(return_value=2)
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
        self.assertEqual(self.tracks[0], 'id')
        picker.assert_not_called()
        self.assertEqual(self.source._local.selected, [])

    def test_redirected_stream_reader_cannot_mislabel_valid_recorder_slots(self):
        handle = self.start()
        reader = Mock(return_value=['id', 'en', 'en'])
        self.source._local.getAvailableSubtitleStreams = reader
        picker = Mock(return_value=0)
        self.assertEqual(select_subtitle(self.source, handle, picker, requested=True), 'stale')
        reader.assert_not_called()
        picker.assert_not_called()
        self.assertEqual(self.source._local.selected, [])

    def test_terminal_capture_and_reentry_inside_setter_guard(self):
        handle = self.start()
        guard = self.movie._guard
        nested = []
        dialog = Mock()
        picked = False

        def pick(_):
            nonlocal picked
            picked = True
            return 1

        def stop():
            if picked and not nested:
                handle.callback('onPlayBackStopped')
                nested.append(select_subtitle(self.source, handle, dialog, requested=True))
                nested.append(search_subtitles(self.source, handle, dialog, requested=True))
            return guard()

        self.movie._guard = stop
        self.assertEqual(select_subtitle(self.source, handle, pick, requested=True), 'stale')
        self.assertEqual(nested, ['busy', 'busy'])
        dialog.assert_not_called()
        self.assertEqual(self.source._local.selected, [])
        with self.assertRaises(ValueError):
            self.source._local.setSubtitleStream(1)

    def test_terminal_capture_after_setter_probe_blocks_local_track(self):
        for deliver in (False, True):
            with self.subTest(deliver=deliver):
                assert_terminal_veto(self, self.source, self.start(), deliver=deliver)
