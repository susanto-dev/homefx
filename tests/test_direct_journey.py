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

    def recording(self):
        return DirectRecordingSession(self.open().session, self.player, lambda: False,
                                      clock=lambda: self.fixture.tick[0])

    def assert_resolution(self, account, link=SOURCE):
        headers, form = b''.join(self.network.sockets[-1].sent).split(b'\r\n\r\n', 1)
        self.assertTrue(headers.startswith(b'POST /rest/1.0/unrestrict/link HTTP/1.1'))
        self.assertIn(f'Authorization: Bearer synthetic-access-{account}'.encode(), headers)
        self.assertEqual(parse_qs(form.decode(), keep_blank_values=True, strict_parsing=True), {'link': [link]})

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
