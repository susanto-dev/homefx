"""Fresh single-season reads at each decision, with a fabricated Trakt account."""
from collections import Counter
from unittest.mock import Mock

from test_native_playback import FIXTURE, RecordingPlayer
from test_native_selection import SECOND, source
from test_series_workflow import NOW, PAUSES, PROGRESS, SEASONS, episode
from test_trakt_library import AccountFixture
from resources.lib.trakt_client import Response
from resources.lib.trakt_library import Library
from resources.lib.trakt_session import Session
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession

FIRST = dict(kind='episode', show_trakt_id=10, season=1, episode=1)
NEXT = dict(FIRST, episode=2)
EPISODES = '/shows/10/seasons/1?extended=full'


class SeriesJourneyTests(AccountFixture):
    def setUp(self):
        super().setUp()
        self.watched = {1}
        self.requests = []
        self.oauth = Mock(side_effect=AssertionError('unexpected refresh'))
        self.account = Session(self.store, self.oauth, self.api, 'synthetic-client',
                               'https://example.invalid/callback', clock=lambda: 1000)
        self.player = RecordingPlayer()
        self.clock = Mock(return_value=0)
        self.session = RecordingSession(self.player, self.account.cache_key(), lambda: False,
                                        self.account.cache_key, clock=self.clock)
        self.assertEqual(self.session.choose(FIRST, [source(identity=FIRST)], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onPlayBackEnded')(), EventResult.ACCEPTED)
        self.previous = self.session.current
        self.sources = [source(SECOND, NEXT)]

    def api(self, method, path, headers, body=None):
        self.requests.append((method, path))
        replies = {
            SEASONS: [dict(number=1, ids={'trakt': 1001}, episode_count=2, aired_episodes=2, title='Synthetic')],
            EPISODES: [episode(101, 1, 1, '2026-11-01T00:00:00Z'), episode(102, 1, 2, '2026-11-02T00:00:00Z')],
            PROGRESS: {'seasons': [dict(number=1, episodes=[
                dict(number=n, completed=n in self.watched) for n in (1, 2)])]},
            PAUSES: [],
        }
        return Response(200, body=replies[path])

    def read_rows(self, show_id):
        return Library(self.account).series_view(show_id, NOW)

    def assert_reads(self, count):
        self.oauth.assert_not_called()
        self.assertEqual(Counter(self.requests), Counter({
            ('GET', path): count for path in (SEASONS, EPISODES, PROGRESS, PAUSES)}))

    def test_ended_without_watched_confirmation_never_prompts(self):
        self.watched.clear()
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, self.read_rows, prompt))
        prompt.assert_not_called()
        self.assertEqual(self.player.items, [FIXTURE])
        self.assert_reads(1)

    def test_approval_waits_for_separate_choice_then_rechecks_before_recording(self):
        prompt = Mock(return_value=True)
        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, self.read_rows, prompt))
        prompt.assert_called_once_with(NEXT)
        self.assertEqual(self.player.items, [FIXTURE])
        self.assert_reads(2)
        picker = Mock(return_value=0)
        self.assertEqual(self.session.choose_next(self.previous, self.sources, picker), PlaybackResult.ACCEPTED)
        picker.assert_called_once()
        self.assertEqual(self.player.items, [FIXTURE, SECOND])
        self.assert_reads(3)

    def pair(self):
        return dict(completed=FIRST, next=NEXT, generation=self.account.cache_key(),
                    aired=True, watched=False)

    def test_delayed_offer_from_prior_episode_cannot_prompt_during_replay(self):
        pair = self.pair()
        prompt, recheck = Mock(return_value=True), Mock(return_value=pair)
        self.assertEqual(self.session.choose(FIRST, [source(identity=FIRST)], lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(self.session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertIsNone(self.previous.offer_next(pair, prompt, recheck=recheck))
        prompt.assert_not_called()
        recheck.assert_not_called()
        self.assertEqual(self.session.current.snapshot().state, 'playing')
        self.assertEqual(self.player.items, [FIXTURE, FIXTURE])
        self.assertEqual(self.requests, [])
        self.oauth.assert_not_called()

    def test_delayed_offer_cannot_consume_the_real_series_prompt_during_first_read(self):
        pair = self.pair()
        stale, prompt = Mock(return_value=True), Mock(return_value=True)
        answers = []

        def read(show_id):
            if not self.requests:
                answers.append(self.previous.offer_next(pair, stale))
            return self.read_rows(show_id)

        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, read, prompt))
        self.assertEqual(answers, [None])
        stale.assert_not_called()
        prompt.assert_called_once_with(NEXT)
        self.assertEqual(self.session.choose_next(self.previous, self.sources, lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(self.player.items, [FIXTURE, SECOND])
        self.assert_reads(3)

    def test_completion_revoked_during_confirmation_discards_approval(self):
        def confirm(_):
            self.watched.clear()
            return True

        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, self.read_rows, confirm))
        picker = Mock(return_value=0)
        self.assertEqual(self.session.choose_next(self.previous, self.sources, picker), PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_not_called()
        self.assertEqual(self.player.items, [FIXTURE])
        self.assert_reads(2)

    def test_successor_watched_during_picker_cancels_dispatch(self):
        def pick(_):
            self.watched.add(2)
            return 0

        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, self.read_rows, lambda _: True))
        self.assertEqual(self.session.choose_next(self.previous, self.sources, pick), PlaybackResult.CANCELLED)
        self.assertEqual(self.player.items, [FIXTURE])
        self.assert_reads(3)

    def test_successor_watched_during_recorder_setup_consumes_choice_without_an_extra_read(self):
        def clock():
            if self.session.current is not None:
                self.watched.add(2)
            return 0

        def pick(_):
            self.clock.side_effect = clock
            return 0

        self.assertTrue(self.session.offer_from_series(self.previous, NEXT, self.read_rows, lambda _: True))
        self.assertEqual(self.session.choose_next(self.previous, self.sources, pick), PlaybackResult.CANCELLED)
        self.assertIsNone(self.session.callbacks)
        self.assertIsNone(self.session.current)
        self.assertEqual(self.session.choose_next(self.previous, self.sources, pick), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])
        self.assert_reads(3)
