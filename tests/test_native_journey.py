"""Exercise selection through tagged callbacks using a recorder and a temporary account."""
from test_debrid_session import Credentials, SessionFixture, Tokens
from test_native_playback import EPISODE, MOVIE, RecordingPlayer

from tools.native_callbacks import NativeCallbacks
from tools.native_playback import EventResult, LocalSelection, PlaybackResult

FIRST = '/homefx-rehearsal/first.mkv'
SECOND = '/homefx-rehearsal/second.mp4'


class NativeJourneyTests(SessionFixture):
    def setUp(self):
        super().setUp()
        self.install()
        self.generation = self.session.current_generation()
        self.player = RecordingPlayer()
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
        # Model the events around a viewer opening search and backing out without a download.
        self.assertEqual(callbacks.callback('onPlayBackPaused', sequence=3, **tags), EventResult.ACCEPTED)
        self.assertEqual(movie.snapshot().state, 'paused')
        self.assertEqual(callbacks.callback('onPlayBackResumed', sequence=4, **tags), EventResult.ACCEPTED)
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

    def test_other_session_replaces_account_during_choice_and_invalidates_prior_events(self):
        movie, callbacks = self.selection(1, MOVIE)
        self.assertEqual(movie.choose(lambda labels: 0), PlaybackResult.ACCEPTED)
        tags = {'attempt_id': 1, 'generation': self.generation}
        self.assertEqual(callbacks.callback('onAVStarted', sequence=1, **tags), EventResult.ACCEPTED)
        self.assertEqual(callbacks.sample(60, 120, sequence=2, **tags), EventResult.ACCEPTED)

        episode, _ = self.selection(2, EPISODE)

        def replace_account(labels):
            self.reopen_store().install(Credentials('synthetic-second', 'synthetic-other-secret'),
                                        Tokens('synthetic-new-access', 'synthetic-new-refresh', 5000))
            return 1

        self.assertEqual(episode.choose(replace_account), PlaybackResult.SESSION_CHANGED)
        self.assertEqual(callbacks.callback('onPlayBackEnded', sequence=3, **tags), EventResult.TERMINAL)
        stale = movie.snapshot()
        self.assertEqual((stale.state, stale.position), ('session_changed', None))
        self.assertEqual(self.player.items, [FIRST])
