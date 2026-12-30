"""One explicit selection across synthetic provider sessions and a recording player."""
import unittest
from unittest.mock import Mock
from urllib.parse import parse_qs

from test_account_assembly_workflows import response
from test_debrid_readiness import DebridFixture
from resources.lib.playback import PlaybackResult
from resources.lib.playback_events import EventResult
from tools.direct_playback import play_selected
from tools.direct_selection import DirectSelection
from tools.direct_session import DirectRecordingSession


EPISODE = {'kind': 'episode', 'show_trakt_id': 23, 'season': 1, 'episode': 2}
SOURCE = 'https://host.example/chosen'
MEDIA = 'https://cdn.example/resolved'
RESOLVED = response(dict(id='fixture', filename='unrelated.mkv', filesize=10, download=MEDIA))


class DirectJourneyTests(DebridFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.player = Mock(return_value=True)

    def confirmed(self, generation, link=SOURCE):
        return DirectSelection(EPISODE, link, generation).confirm(
            title_matches=True, authorized=True, host_supported=True)

    def dispatch(self, selection, generation):
        return play_selected(selection, EPISODE, generation, self.open().session,
                             self.player, lambda: False, clock=lambda: self.fixture.tick[0])

    def recording(self, track_player=None):
        return DirectRecordingSession(self.open().session, self.player, lambda: False,
                                      clock=lambda: self.fixture.tick[0], track_player=track_player)

    def assert_resolution(self, account, link=SOURCE):
        headers, form = b''.join(self.network.sockets[-1].sent).split(b'\r\n\r\n', 1)
        self.assertTrue(headers.startswith(b'POST /rest/1.0/unrestrict/link HTTP/1.1'))
        self.assertIn(f'Authorization: Bearer synthetic-access-{account}'.encode(), headers)
        self.assertEqual(parse_qs(form.decode(), keep_blank_values=True, strict_parsing=True), {'link': [link]})

    def start_with_tracks(self):
        tracks = Mock(spec_set=['getAvailableSubtitleStreams', 'setSubtitleStream'])
        tracks.getAvailableSubtitleStreams.return_value = [MEDIA + '?marker=private', 'eng']
        tracks.setSubtitleStream.return_value = None
        recording = self.recording(tracks)
        generation = self.initial.generation
        self.network.responses.append(RESOLVED)
        self.assertEqual(recording.play(self.confirmed(generation), EPISODE, generation), PlaybackResult.ACCEPTED)
        self.assertEqual(recording.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(tracks.mock_calls, [])
        return recording, tracks

    def test_disconnect_on_last_poll_prevents_dispatch(self):
        self.check_last_poll(tracks=False)

    def test_disconnect_on_last_poll_prevents_subtitle_change(self):
        self.check_last_poll(tracks=True)

    def check_last_poll(self, *, tracks):
        # Measure the last poll before the operation on a stable grant.
        # Repeat with a fresh recorder and an explicit new selection.
        boundary = []
        for withdraw in (False, True):
            session = self.open().session
            generation = self.initial.generation
            controls = Mock(spec_set=['getAvailableSubtitleStreams', 'setSubtitleStream'])
            controls.getAvailableSubtitleStreams.return_value = ['eng']

            def cancelled():
                if withdraw and poll.call_count == boundary[0]:
                    session.disconnect()
                return False

            poll = Mock(side_effect=cancelled)
            if tracks:
                controls.setSubtitleStream.side_effect = lambda _: boundary.append(poll.call_count)
            else:
                self.player.side_effect = lambda *_: boundary.append(poll.call_count) or True
            recording = DirectRecordingSession(session, self.player, poll, track_player=controls)
            self.network.responses.append(RESOLVED)
            result = recording.play(self.confirmed(generation), EPISODE, generation)
            if tracks:
                self.assertEqual(result, PlaybackResult.ACCEPTED)
                self.assertEqual(recording.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
                result = recording.tracks.select_subtitle(lambda _: 0, requested=True)
                self.assertEqual(result, 'stale' if withdraw else 'selected')
            else:
                self.assertEqual(result, PlaybackResult.SESSION_CHANGED if withdraw else PlaybackResult.ACCEPTED)
            self.assertEqual(len(boundary), 1)
        self.assertEqual(self.snapshot().state, 'disconnected')

    def test_paused_track_choice_hides_private_names_and_needs_no_provider_request(self):
        before = len(self.network.calls)
        recording, tracks = self.start_with_tracks()
        self.assertEqual(recording.callbacks.sample(22, 120)(), EventResult.ACCEPTED)
        self.assertEqual(recording.callbacks.callback('onPlayBackPaused')(), EventResult.ACCEPTED)
        picker = Mock(return_value=-1)
        self.assertEqual(recording.tracks.select_subtitle(picker, requested=True, preferred='eng'), 'cancelled')
        picker.assert_called_once_with(('1. Unknown', '2. eng (preferred)'))
        tracks.setSubtitleStream.assert_not_called()

        picker.return_value = 1
        self.assertEqual(recording.tracks.select_subtitle(picker, requested=True), 'selected')
        picker.assert_called_with(('1. Unknown', '2. eng'))
        tracks.setSubtitleStream.assert_called_once_with(1)
        state = recording.snapshot()
        self.assertEqual((state.state, state.position), ('paused', 22))
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_resolution('first')
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_account_replacement_in_track_picker_discards_choice(self):
        recording, tracks = self.start_with_tracks()

        def replace(_):
            self.login('second')
            return 1

        self.assertEqual(recording.tracks.select_subtitle(replace, requested=True), 'stale')
        self.assertEqual(recording.snapshot().state, 'session_changed')
        tracks.setSubtitleStream.assert_not_called()
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_lost_acknowledgement_blocks_another_resolution_until_stop_and_explicit_choice(self):
        recording = self.recording()
        generation = self.initial.generation
        other = 'https://host.example/other'
        competing = self.confirmed(generation, other)
        starts = []

        def lose_response(*_):
            starts.append(recording.callbacks.callback('onAVStarted')())
            raise TimeoutError()

        before = len(self.network.calls)
        self.network.responses.append(RESOLVED)
        self.player.side_effect = lose_response
        result = recording.play(self.confirmed(generation), EPISODE, generation)
        self.assertEqual(result, PlaybackResult.START_UNCERTAIN)
        self.assertEqual(starts, [EventResult.ACCEPTED])
        self.assertEqual(recording.snapshot().state, 'playing')
        self.assertEqual(recording.play(competing, EPISODE, generation), PlaybackResult.ALREADY_ATTEMPTED)
        self.assert_resolution('first')
        delayed = recording.callbacks.callback('onPlayBackEnded')
        self.assertEqual(recording.callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(len(self.network.calls), before + 1)
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

        self.player.side_effect = None
        self.network.responses.append(RESOLVED)
        self.assertEqual(recording.play(competing, EPISODE, generation), PlaybackResult.ACCEPTED)
        self.assertEqual(len(self.network.calls), before + 2)
        self.assert_resolution('first', other)
        self.assertEqual(delayed(), EventResult.STALE)
        self.assertEqual(recording.snapshot().state, 'waiting')
        self.assertEqual(self.player.call_count, 2)

    def test_replacement_inside_dispatch_loses_progress_without_releasing_the_player(self):
        recording = self.recording()
        first = self.initial.generation
        observed = []

        def replace(*_):
            observed.append(recording.callbacks.callback('onAVStarted')())
            observed.append(recording.callbacks.sample(20, 120)())
            self.login('second')
            return True

        self.network.responses.append(RESOLVED)
        self.player.side_effect = replace
        self.assertEqual(recording.play(self.confirmed(first), EPISODE, first), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(observed, [EventResult.ACCEPTED, EventResult.ACCEPTED])
        second = self.snapshot().generation
        self.assertNotEqual(first, second)
        state = recording.snapshot()
        self.assertEqual((state.state, state.position), ('session_changed', None))
        before = len(self.network.calls)
        self.assertEqual(recording.play(self.confirmed(second), EPISODE, second), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_expired_grant_supersedes_the_choice_without_refresh_or_resolution(self):
        generation = self.initial.generation
        choice = self.confirmed(generation)
        before = len(self.network.calls)
        self.fixture.tick[0] += 3600
        self.assertEqual(self.dispatch(choice, generation), PlaybackResult.SESSION_CHANGED)
        self.assertEqual(self.dispatch(choice, generation), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_not_called()

    def test_disconnect_after_start_clears_progress_without_releasing_recorder(self):
        recording, _ = self.start_with_tracks()
        self.assertEqual(recording.callbacks.sample(22, 120)(), EventResult.ACCEPTED)
        before = len(self.network.calls)
        self.assertTrue(self.open().session.disconnect())
        state = recording.snapshot()
        self.assertEqual((state.state, state.position), ('session_changed', None))
        generation = self.initial.generation
        self.assertEqual(recording.play(self.confirmed(generation), EPISODE, generation),
                         PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_replacement_requires_its_own_selection_before_one_dispatch(self):
        first = self.initial.generation
        original = self.confirmed(first, 'https://host.example/original')
        rebound = self.confirmed(first, 'https://host.example/original')
        self.login('second')
        second = self.snapshot().generation
        before = len(self.network.calls)
        self.assertEqual(self.dispatch(original, first), PlaybackResult.SESSION_CHANGED)
        self.assertEqual(self.dispatch(rebound, second), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before)
        self.player.assert_not_called()

        chosen = self.confirmed(second)
        self.network.responses.append(RESOLVED)
        self.assertEqual(self.dispatch(chosen, second), PlaybackResult.ACCEPTED)
        self.assertEqual(self.dispatch(chosen, second), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_resolution('second')
        self.player.assert_called_once_with(MEDIA, EPISODE, 0)

    def test_truncated_reply_spends_selection_even_across_fresh_sessions(self):
        generation = self.initial.generation
        chosen = self.confirmed(generation)
        before = len(self.network.calls)
        self.network.responses.append(RESOLVED[:-5])
        self.assertEqual(self.dispatch(chosen, generation), PlaybackResult.RESOLVE_FAILED)
        self.assertEqual(self.dispatch(chosen, generation), PlaybackResult.SOURCE_MISSING)
        self.assertEqual(len(self.network.calls), before + 1)
        self.assert_resolution('first')
        self.player.assert_not_called()
