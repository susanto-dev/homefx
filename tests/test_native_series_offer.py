"""Session boundaries for a fresh series read and a separately selected next source."""
import unittest
from unittest.mock import Mock, call

from test_native_next import NEXT, evidence
from test_native_playback import EPISODE, FIXTURE, RecordingPlayer
from test_native_selection import SECOND, source
from test_native_series import row
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


def rows():
    return [row(EPISODE, True, 31), row(NEXT, False, 32)]


class SeriesOfferTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.generation = 4
        self.now = 0
        self.session = RecordingSession(self.player, 4, lambda: False, lambda: self.generation,
                                        clock=lambda: self.now)
        self.original = [source(identity=EPISODE)]
        self.candidates = [source(SECOND, NEXT)]
        self.assertEqual(self.session.choose(EPISODE, self.original, lambda _: 0), PlaybackResult.ACCEPTED)
        self.previous = self.session.current
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def finish(self, event='onPlayBackEnded'):
        self.assertEqual(self.session.callbacks.callback(event)(), EventResult.ACCEPTED)

    def test_replaced_player_after_end_cannot_read_series(self):
        self.finish()
        self.session._player = RecordingPlayer()
        read, prompt = Mock(return_value=rows()), Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, read, prompt))
        read.assert_not_called()
        prompt.assert_not_called()

    def test_replaced_reader_in_series_read_cannot_prompt(self):
        self.finish()

        def replace(_):
            self.session._playing_file = lambda: FIXTURE
            return rows()

        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, replace, prompt))
        prompt.assert_not_called()

    def test_predecessor_reader_replaced_after_source_choice_cancels_dispatch(self):
        self.finish()
        read = Mock(return_value=rows())
        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, read, lambda _: True))

        def detach(_):
            self.previous._playing_file = lambda: FIXTURE
            return rows()

        read.side_effect = detach
        self.assertEqual(self.session.choose_next(self.previous, self.candidates, lambda _: 0),
                         PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_playing_or_stopped_never_reads(self):
        read, prompt = Mock(), Mock()
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, read, prompt))
        self.finish('onPlayBackStopped')
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, read, prompt))
        read.assert_not_called()
        prompt.assert_not_called()

    def test_foreign_attempt_or_changed_profile_never_reads(self):
        read, prompt = Mock(), Mock()
        self.finish()
        self.assertFalse(self.session.offer_from_series(object(), NEXT, read, prompt))
        self.generation += 1
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, read, prompt))
        read.assert_not_called()
        prompt.assert_not_called()

    def test_initial_read_is_reserved_and_successor_detached_before_callbacks(self):
        self.finish()
        target = dict(NEXT)
        nested = []

        def load(show_id):
            target.clear()
            nested.append(self.session.choose(EPISODE, self.original, lambda _: 0))
            return rows()

        read = Mock(side_effect=load)
        prompt = Mock(return_value=True)
        self.assertTrue(self.session.offer_from_series(self.previous, target, read, prompt))
        prompt.assert_called_once_with(NEXT)
        self.assertEqual(self.player.items, [FIXTURE])
        self.assertEqual(self.session.choose_next(self.previous, self.candidates, lambda _: 0),
                         PlaybackResult.ACCEPTED)
        self.assertEqual(read.call_args_list, [call(EPISODE['show_trakt_id'])] * 3)
        self.assertEqual(nested, [PlaybackResult.ALREADY_ATTEMPTED] * 3)
        self.assertEqual(self.player.items, [FIXTURE, SECOND])

    def test_initial_read_failure_consumes_offer_and_releases_session(self):
        self.finish()
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, Mock(side_effect=TimeoutError), prompt))
        self.assertFalse(self.session.offer_next(self.previous, evidence(), prompt, evidence))
        prompt.assert_not_called()
        self.assertEqual(self.session.choose(EPISODE, self.original, lambda _: -1), PlaybackResult.CANCELLED)

    def test_profile_change_during_initial_read_prevents_prompt(self):
        self.finish()

        def load(show_id):
            self.generation += 1
            return rows()

        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, load, prompt))
        prompt.assert_not_called()

    def test_backwards_successor_never_reads(self):
        self.finish()
        read, prompt = Mock(), Mock()
        self.assertFalse(self.session.offer_from_series(self.previous, dict(EPISODE, episode=1), read, prompt))
        read.assert_not_called()
        prompt.assert_not_called()

    def test_successor_with_conflicting_display_identity_after_picker_blocks_dispatch(self):
        self.finish()
        changed = rows()
        changed[1]['id'] = 'trakt:episode:31'
        read = Mock(side_effect=[rows(), rows(), changed])
        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, read, lambda _: True))
        self.assertEqual(self.session.choose_next(self.previous, self.candidates, lambda _: 0),
                         PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_completed_episode_remapped_during_prompt_discards_approval(self):
        self.finish()
        changed = [row(EPISODE, True, 91), row(NEXT, False, 32)]
        read = Mock(side_effect=[rows(), changed])
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, read, prompt))
        prompt.assert_called_once_with(NEXT)
        self.assertEqual(self.session.choose_next(self.previous, self.candidates, lambda _: 0),
                         PlaybackResult.ALREADY_ATTEMPTED)

    def test_successor_remapped_during_picker_blocks_new_source(self):
        self.finish()
        changed = [row(EPISODE, True, 31), row(NEXT, False, 92)]
        read = Mock(side_effect=[rows(), rows(), changed])
        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, read, lambda _: True))
        self.assertEqual(self.session.choose_next(self.previous, self.candidates, lambda _: 0),
                         PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_account_switch_during_last_read_blocks_dispatch_even_with_matching_rows(self):
        self.finish()
        read = Mock(return_value=rows())
        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, read, lambda _: True))

        def switch(show_id):
            self.generation += 1
            return rows()

        read.side_effect = switch
        self.assertEqual(self.session.choose_next(self.previous, self.candidates, lambda _: 0),
                         PlaybackResult.CANCELLED)
        self.assertEqual(read.call_count, 3)
        self.assertIsNone(self.session.controls)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_last_read_that_exhausts_startup_budget_never_reaches_the_recorder(self):
        self.finish()
        read = Mock(return_value=rows())
        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, read, lambda _: True))

        def slow_read(show_id):
            self.now += 30
            return rows()

        read.side_effect = slow_read
        self.assertEqual(self.session.choose_next(self.previous, self.candidates, lambda _: 0), PlaybackResult.EXPIRED)
        self.assertEqual(read.call_count, 3)
        self.assertIsNone(self.session.callbacks)
        self.assertEqual(self.player.items, [FIXTURE])
