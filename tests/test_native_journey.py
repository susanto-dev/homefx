"""Exercise selection through tagged callbacks using a recorder and a temporary account."""
from unittest.mock import Mock

from test_debrid_session import Credentials, SessionFixture, Tokens
from test_native_playback import EPISODE, MOVIE, RecordingPlayer

from tools.native_callbacks import NativeCallbacks
from tools.native_playback import EventResult, LocalSelection, PlaybackResult
from tools.native_session import RecordingSession

FIRST = '/homefx-rehearsal/first.mkv'
SECOND = '/homefx-rehearsal/second.mp4'
SUCCESSOR = '/homefx-rehearsal/successor.mkv'


class NativeJourneyTests(SessionFixture):
    def setUp(self):
        super().setUp()
        self.install()
        self.generation = self.session.current_generation()
        self.player = RecordingPlayer()
        self.player.getAvailableSubtitleStreams = Mock(return_value=['fra', 'eng'])
        self.player.setSubtitleStream = Mock(return_value=None)
        self.recording = RecordingSession(self.player, self.generation, lambda: False,
                                          self.session.current_generation)
        self.addCleanup(self.assertEqual, self.oauth_calls, [])
        self.addCleanup(self.assertEqual, self.api_calls, [])

    def choices(self, title):
        return [{'identity': title, 'fixture': path, 'authorized': True} for path in (FIRST, SECOND)]

    def selection(self, attempt, title):
        selection = LocalSelection(self.player, attempt, self.generation, lambda: False,
                                   self.session.current_generation, confirmed=title,
                                   candidates=self.choices(title))
        return selection, NativeCallbacks(selection)

    def start_recording(self, title):
        result = self.recording.choose(title, self.choices(title), lambda _: 1)
        self.assertEqual(result, PlaybackResult.ACCEPTED)
        callbacks = self.recording.callbacks
        self.assertEqual(callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        return self.recording.current, callbacks

    def test_movie_subtitle_pause_and_cancel_resume_the_same_attempt(self):
        movie, callbacks = self.start_recording(MOVIE)
        controls = self.recording.controls
        self.assertEqual(callbacks.sample(30, 120)(), EventResult.ACCEPTED)

        # The dialog supplies the player events. HomeFX must not issue a second play.
        def cancel_search():
            self.assertEqual(callbacks.callback('onPlayBackPaused')(), EventResult.ACCEPTED)
            self.assertEqual(movie.snapshot().state, 'paused')
            self.assertEqual(callbacks.callback('onPlayBackResumed')(), EventResult.ACCEPTED)
            return 'cancelled'

        dialog = Mock(side_effect=cancel_search)
        self.assertEqual(controls.search_subtitles(dialog, requested=True), 'cancelled')
        self.player.setSubtitleStream.assert_not_called()
        self.assertEqual(controls.select_subtitle(lambda _: 1, preferred='eng', requested=True), 'selected')
        self.player.setSubtitleStream.assert_called_once_with(1)
        dialog.assert_called_once_with()
        resumed = movie.snapshot()
        self.assertEqual((resumed.state, resumed.position), ('playing', 30))
        self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertIsNone(movie.snapshot().watched)
        self.assertEqual(self.player.items, [SECOND])

    def test_late_movie_end_cannot_complete_a_new_episode_on_the_same_account(self):
        movie, previous = self.selection(1, MOVIE)
        self.assertEqual(movie.choose(lambda labels: 0), PlaybackResult.ACCEPTED)
        old = {'attempt_id': 1, 'generation': self.generation}
        self.assertEqual(previous.callback('onAVStarted', sequence=1, **old), EventResult.ACCEPTED)
        self.assertEqual(previous.callback('onPlayBackStopped', sequence=2, **old), EventResult.ACCEPTED)

        episode, current = self.selection(2, EPISODE)
        self.assertEqual(episode.choose(lambda labels: 1), PlaybackResult.ACCEPTED)
        new = {'attempt_id': 2, 'generation': self.generation}
        self.assertEqual(current.callback('onAVStarted', sequence=1, **new), EventResult.ACCEPTED)
        self.assertEqual(current.callback('onPlayBackEnded', sequence=3, **old), EventResult.STALE)
        self.assertEqual(episode.snapshot().state, 'playing')
        self.assertEqual(current.callback('onPlayBackEnded', sequence=2, **new), EventResult.ACCEPTED)
        self.assertEqual(episode.snapshot().state, 'ended')
        self.assertIsNone(episode.snapshot().watched)
        self.assertEqual(self.player.items, [FIRST, SECOND])

    def replace_account(self):
        self.reopen_store().install(Credentials('synthetic-second', 'synthetic-other-secret'),
                                    Tokens('synthetic-new-access', 'synthetic-new-refresh', 5000))
        return True

    def test_other_session_replaces_account_during_choice_and_invalidates_prior_events(self):
        movie, callbacks = self.selection(1, MOVIE)
        self.assertEqual(movie.choose(lambda labels: 0), PlaybackResult.ACCEPTED)
        tags = {'attempt_id': 1, 'generation': self.generation}
        self.assertEqual(callbacks.callback('onAVStarted', sequence=1, **tags), EventResult.ACCEPTED)
        self.assertEqual(callbacks.sample(60, 120, sequence=2, **tags), EventResult.ACCEPTED)

        episode, _ = self.selection(2, EPISODE)

        def replace_account(labels):
            self.replace_account()
            return 1

        self.assertEqual(episode.choose(replace_account), PlaybackResult.SESSION_CHANGED)
        self.assertEqual(callbacks.callback('onPlayBackEnded', sequence=3, **tags), EventResult.TERMINAL)
        stale = movie.snapshot()
        self.assertEqual((stale.state, stale.position), ('session_changed', None))
        self.assertEqual(self.player.items, [FIRST])

    def test_account_replacement_during_subtitle_choice_blocks_switch(self):
        episode, _ = self.start_recording(EPISODE)

        def switch_account(_):
            self.replace_account()
            return 0

        self.assertEqual(self.recording.controls.select_subtitle(switch_account, requested=True), 'stale')
        self.assertEqual(episode.snapshot().state, 'session_changed')
        self.player.setSubtitleStream.assert_not_called()
        self.assertEqual(self.player.items, [SECOND])

    def reconciled_pair(self):
        # Only the harness supplies completion and the successor relationship.
        return {'generation': self.generation, 'completed': EPISODE, 'next': dict(EPISODE, season=3, episode=1),
                'aired': True, 'watched': False}

    def stop_partial_episode(self):
        first, callbacks = self.start_recording(EPISODE)
        self.assertEqual(callbacks.sample(30, 120)(), EventResult.ACCEPTED)
        delayed = callbacks.sample(95, 120)
        self.assertEqual(callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        return first, delayed

    def test_resumed_episode_ends_before_a_separate_next_source_choice(self):
        first, delayed_sample = self.stop_partial_episode()
        episode, callbacks = self.start_recording(EPISODE)
        self.assertEqual(delayed_sample(), EventResult.STALE)
        resume, seeks = Mock(return_value=True), []
        controls = self.recording.controls
        self.assertTrue(controls.resume(first, resume, seeks.append))
        self.assertFalse(controls.resume(first, resume, seeks.append))
        resume.assert_called_once_with(30)
        self.assertEqual(seeks, [30])
        self.assertEqual(callbacks.sample(120, 120)(), EventResult.ACCEPTED)
        self.assertEqual(callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        delayed_end = callbacks.callback('onPlayBackEnded')

        pair, prompt = self.reconciled_pair(), Mock(return_value=True)
        self.assertTrue(self.recording.offer_next(episode, pair, prompt, self.reconciled_pair))
        prompt.assert_called_once_with(pair['next'])
        self.assertIsNone(episode.snapshot().watched)
        self.assertEqual(self.player.items, [SECOND, SECOND])

        picker = Mock(return_value=0)
        choices = [{'identity': pair['next'], 'fixture': SUCCESSOR, 'authorized': True}]
        self.assertEqual(self.recording.choose_next(episode, choices, picker), PlaybackResult.ACCEPTED)
        picker.assert_called_once()
        successor = self.recording.current
        self.assertEqual(delayed_end(), EventResult.TERMINAL)
        self.assertEqual(successor.snapshot().state, 'waiting')
        self.assertEqual(self.recording.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(successor.snapshot().state, 'playing')
        self.assertIsNone(successor.snapshot().position)
        self.assertEqual(self.player.items, [SECOND, SECOND, SUCCESSOR])

    def test_account_replacement_in_next_source_picker_blocks_dispatch(self):
        episode, callbacks = self.start_recording(EPISODE)
        self.assertEqual(callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        pair = self.reconciled_pair()
        self.assertTrue(self.recording.offer_next(episode, pair, lambda _: True, self.reconciled_pair))

        def switch_account(_):
            self.replace_account()
            return 0

        choices = [{'identity': pair['next'], 'fixture': SUCCESSOR, 'authorized': True}]
        result = self.recording.choose_next(episode, choices, switch_account)
        self.assertEqual(result, PlaybackResult.SESSION_CHANGED)
        self.assertEqual(episode.snapshot().state, 'session_changed')
        self.assertEqual(self.player.items, [SECOND])

    def test_account_replacement_during_resume_blocks_seek(self):
        first, _ = self.stop_partial_episode()
        episode, _ = self.start_recording(EPISODE)
        prompt, seeks = Mock(side_effect=lambda _: self.replace_account()), []
        self.assertFalse(self.recording.controls.resume(first, prompt, seeks.append))
        self.assertFalse(self.recording.controls.resume(first, prompt, seeks.append))
        prompt.assert_called_once_with(30)
        self.assertIsNone(first.stopped_bookmark())
        self.assertEqual(episode.snapshot().state, 'session_changed')
        self.assertEqual(seeks, [])
        self.assertEqual(self.player.items, [SECOND, SECOND])

    def test_account_replacement_during_next_offer_discards_choice(self):
        episode, callbacks = self.start_recording(EPISODE)
        self.assertEqual(callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        pair, prompt = self.reconciled_pair(), Mock(side_effect=lambda _: self.replace_account())
        self.assertFalse(self.recording.offer_next(episode, pair, prompt, self.reconciled_pair))
        self.assertFalse(self.recording.offer_next(episode, pair, prompt, self.reconciled_pair))
        prompt.assert_called_once_with(pair['next'])
        self.assertEqual(episode.snapshot().state, 'session_changed')
        self.assertEqual(self.player.items, [SECOND])
