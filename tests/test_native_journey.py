"""Exercise selection through tagged callbacks using a recorder and a temporary account."""
from unittest.mock import Mock

from test_debrid_session import Credentials, SessionFixture, Tokens
from test_native_playback import EPISODE, MOVIE, RecordingPlayer

from tools.native_callbacks import NativeCallbacks
from tools.native_followup import NextSelection
from tools.native_playback import EventResult, LocalSelection, PlaybackResult
from tools.native_resume import ResumeTransfer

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
        self.addCleanup(self.assertEqual, self.oauth_calls, [])
        self.addCleanup(self.assertEqual, self.api_calls, [])

    def selection(self, attempt, title):
        choices = [{'identity': title, 'fixture': path, 'authorized': True} for path in (FIRST, SECOND)]
        selection = LocalSelection(self.player, attempt, self.generation, lambda: False,
                                   self.session.current_generation, confirmed=title, candidates=choices)
        return selection, NativeCallbacks(selection)

    def test_movie_subtitle_pause_and_cancel_resume_the_same_attempt(self):
        movie, callbacks = self.selection(1, MOVIE)
        self.assertEqual(movie.choose(lambda labels: 1), PlaybackResult.ACCEPTED)
        tags = {'attempt_id': 1, 'generation': self.generation}
        self.assertEqual(callbacks.callback('onAVStarted', sequence=1, **tags), EventResult.ACCEPTED)
        self.assertEqual(callbacks.sample(30, 120, sequence=2, **tags), EventResult.ACCEPTED)
        # The dialog supplies the player events. HomeFX must not issue a second play.
        def cancel_search():
            self.assertEqual(callbacks.callback('onPlayBackPaused', sequence=3, **tags), EventResult.ACCEPTED)
            self.assertEqual(movie.snapshot().state, 'paused')
            self.assertEqual(callbacks.callback('onPlayBackResumed', sequence=4, **tags), EventResult.ACCEPTED)
            return 'cancelled'

        dialog = Mock(side_effect=cancel_search)
        self.assertEqual(movie.search_subtitles(dialog, requested=True, **tags), 'cancelled')
        self.player.setSubtitleStream.assert_not_called()
        self.assertEqual(movie.select_subtitle(lambda _: 1, preferred='eng', requested=True, **tags), 'selected')
        self.player.setSubtitleStream.assert_called_once_with(1)
        dialog.assert_called_once_with()
        resumed = movie.snapshot()
        self.assertEqual((resumed.state, resumed.position), ('playing', 30))
        self.assertEqual(callbacks.callback('onPlayBackStopped', sequence=5, **tags), EventResult.ACCEPTED)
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

    def start_episode(self, attempt):
        episode, callbacks = self.selection(attempt, EPISODE)
        self.assertEqual(episode.choose(lambda labels: 1), PlaybackResult.ACCEPTED)
        tags = {'attempt_id': attempt, 'generation': self.generation}
        self.assertEqual(callbacks.callback('onAVStarted', sequence=1, **tags), EventResult.ACCEPTED)
        return episode, callbacks, tags

    def test_account_replacement_during_subtitle_choice_blocks_switch(self):
        episode, _, tags = self.start_episode(1)

        def switch_account(_):
            self.replace_account()
            return 0

        self.assertEqual(episode.select_subtitle(switch_account, requested=True, **tags), 'stale')
        self.assertEqual(episode.snapshot().state, 'session_changed')
        self.player.setSubtitleStream.assert_not_called()
        self.assertEqual(self.player.items, [SECOND])

    def reconciled_pair(self):
        # Only the harness supplies completion and the successor relationship.
        return {'generation': self.generation, 'completed': EPISODE, 'next': dict(EPISODE, season=3, episode=1),
                'aired': True, 'watched': False}

    def stop_partial_episode(self):
        first, callbacks, tags = self.start_episode(1)
        self.assertEqual(callbacks.sample(30, 120, sequence=2, **tags), EventResult.ACCEPTED)
        self.assertEqual(callbacks.callback('onPlayBackStopped', sequence=3, **tags), EventResult.ACCEPTED)
        return first, tags

    def test_resumed_episode_ends_before_a_separate_next_source_choice(self):
        first, old = self.stop_partial_episode()
        transfer = ResumeTransfer(first)
        episode, callbacks, tags = self.start_episode(2)
        self.assertEqual(callbacks.sample(95, 120, sequence=4, **old), EventResult.STALE)
        resume, seeks = Mock(return_value=True), []
        self.assertTrue(transfer.offer(episode, resume, seeks.append))
        self.assertFalse(transfer.offer(episode, resume, seeks.append))
        resume.assert_called_once_with(30)
        self.assertEqual(seeks, [30])
        self.assertEqual(callbacks.sample(120, 120, sequence=2, **tags), EventResult.ACCEPTED)
        self.assertEqual(callbacks.callback('onPlayBackEnded', sequence=3, **tags), EventResult.ACCEPTED)

        pair, prompt = self.reconciled_pair(), Mock(return_value=True)
        following = NextSelection(episode)
        self.assertTrue(following.offer(pair, prompt, self.reconciled_pair))
        prompt.assert_called_once_with(pair['next'])
        self.assertIsNone(episode.snapshot().watched)
        self.assertEqual(self.player.items, [SECOND, SECOND])

        picker = Mock(return_value=0)
        choices = [{'identity': pair['next'], 'fixture': SUCCESSOR, 'authorized': True}]
        successor = following.choose(3, choices, picker)
        picker.assert_called_once()
        self.assertIsNotNone(successor)
        self.assertIs(following.current, successor)
        current = NativeCallbacks(successor)
        self.assertEqual(current.callback('onPlayBackEnded', sequence=4, **tags), EventResult.STALE)
        self.assertEqual(successor.snapshot().state, 'waiting')
        new = {'attempt_id': 3, 'generation': self.generation}
        self.assertEqual(current.callback('onAVStarted', sequence=1, **new), EventResult.ACCEPTED)
        self.assertEqual(successor.snapshot().state, 'playing')
        self.assertIsNone(successor.snapshot().position)
        self.assertEqual(self.player.items, [SECOND, SECOND, SUCCESSOR])

    def test_account_replacement_in_next_source_picker_blocks_dispatch(self):
        episode, callbacks, tags = self.start_episode(1)
        self.assertEqual(callbacks.callback('onPlayBackEnded', sequence=2, **tags), EventResult.ACCEPTED)
        following = NextSelection(episode)
        pair = self.reconciled_pair()
        self.assertTrue(following.offer(pair, lambda _: True, self.reconciled_pair))

        def switch_account(_):
            self.replace_account()
            return 0

        choices = [{'identity': pair['next'], 'fixture': SUCCESSOR, 'authorized': True}]
        self.assertIsNone(following.choose(2, choices, switch_account))
        self.assertEqual(episode.snapshot().state, 'session_changed')
        self.assertEqual(self.player.items, [SECOND])

    def test_account_replacement_during_resume_blocks_seek(self):
        first, _ = self.stop_partial_episode()
        transfer = ResumeTransfer(first)
        episode, _, _ = self.start_episode(2)
        prompt, seeks = Mock(side_effect=lambda _: self.replace_account()), []
        self.assertFalse(transfer.offer(episode, prompt, seeks.append))
        self.assertFalse(transfer.offer(episode, prompt, seeks.append))
        prompt.assert_called_once_with(30)
        self.assertIsNone(first.stopped_bookmark())
        self.assertEqual(episode.snapshot().state, 'session_changed')
        self.assertEqual(seeks, [])
        self.assertEqual(self.player.items, [SECOND, SECOND])

    def test_account_replacement_during_next_offer_discards_choice(self):
        episode, callbacks, tags = self.start_episode(1)
        self.assertEqual(callbacks.callback('onPlayBackEnded', sequence=2, **tags), EventResult.ACCEPTED)
        pair, prompt = self.reconciled_pair(), Mock(side_effect=lambda _: self.replace_account())
        self.assertIsNone(episode.offer_next(pair, prompt))
        self.assertIsNone(episode.offer_next(pair, prompt))
        prompt.assert_called_once_with(pair['next'])
        self.assertEqual(episode.snapshot().state, 'session_changed')
        self.assertEqual(self.player.items, [SECOND])
