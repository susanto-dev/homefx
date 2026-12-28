"""Controlled local media rehearsal with a recorder instead of Kodi."""
from copy import copy
import unittest

from tools.native_playback import EventResult, NativePlayback, PlaybackResult
from tools.native_session import RecordingSession

MOVIE = {'kind': 'movie', 'trakt_id': 42}
EPISODE = {'kind': 'episode', 'show_trakt_id': 21, 'season': 2, 'episode': 3}
FIXTURE = '/homefx-rehearsal/clip_1.mkv'


class RecordingPlayer:
    def __init__(self):
        self.items = []
        self.on_play = None

    def play(self, *, item):
        self.items.append(item)
        if self.on_play:
            return self.on_play()


class LocalDispatchTests(unittest.TestCase):
    def setUp(self):
        self.player = RecordingPlayer()
        self.cancelled, self.generation, self.now = False, 4, 100

    def selection(self, identity=MOVIE, fixture=FIXTURE):
        return NativePlayback(self.player, 8, 4, lambda: self.cancelled, lambda: self.generation,
                              confirmed=identity, fixture=fixture, clock=lambda: self.now)

    def test_movie_waits_for_correlated_start_and_stop(self):
        selection = self.selection()
        self.assertEqual(selection.observe(8, 4, 1, 'av_started'), EventResult.STALE)
        self.assertEqual(selection.dispatch(MOVIE), PlaybackResult.ACCEPTED)
        self.assertEqual(self.player.items, [FIXTURE])
        for attempt, generation in ((7, 4), (8, 3)):
            self.assertEqual(selection.observe(attempt, generation, 1, 'av_started'), EventResult.STALE)
        self.assertEqual(selection.snapshot().state, 'waiting')
        self.assertEqual(selection.observe(8, 4, 1, 'av_started'), EventResult.ACCEPTED)
        self.assertEqual(selection.observe(8, 4, 2, 'stopped'), EventResult.ACCEPTED)
        self.assertEqual(selection.snapshot().state, 'stopped')
        self.assertIsNone(selection.snapshot().watched)

    def test_copy_cannot_issue_another_play_against_the_same_observer(self):
        playback = self.selection()
        with self.assertRaisesRegex(TypeError, '^noncopyable_playback$'):
            copy(playback)
        self.assertEqual(playback.dispatch(MOVIE), PlaybackResult.ACCEPTED)
        self.assertEqual(playback.observe(8, 4, 1, 'stopped'), EventResult.ACCEPTED)
        self.assertEqual(playback.dispatch(MOVIE), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_episode_can_start_before_lost_acknowledgement_without_replay(self):
        selection = self.selection(EPISODE, '/homefx-rehearsal/b.mp4')
        during = []

        def lost_response():
            during.append(selection.dispatch(EPISODE))
            during.append(selection.observe(8, 4, 1, 'av_started'))
            raise TimeoutError('private detail')

        self.player.on_play = lost_response
        self.assertEqual(selection.dispatch(EPISODE), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(during, [PlaybackResult.ALREADY_ATTEMPTED, EventResult.ACCEPTED])
        self.assertEqual(selection.snapshot().state, 'playing')
        self.assertEqual(selection.dispatch(EPISODE), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, ['/homefx-rehearsal/b.mp4'])

    def test_unavailable_play_cannot_accept_callbacks_or_reserve_the_recorder(self):
        session = RecordingSession(self.player, 4, lambda: False, lambda: 4)
        candidates = [dict(identity=MOVIE, fixture=FIXTURE, authorized=True)]
        self.player.play = None
        self.assertEqual(session.choose(MOVIE, candidates, lambda _: 0), PlaybackResult.STATE_UNAVAILABLE)
        self.assertIsNone(session.callbacks)
        self.assertEqual(self.player.items, [])
        del self.player.play
        self.assertEqual(session.choose(MOVIE, candidates, lambda _: 0), PlaybackResult.ACCEPTED)
        self.assertEqual(self.player.items, [FIXTURE])
        self.assertEqual(session.callbacks.callback('onAVStarted')(), EventResult.ACCEPTED)

    def test_fixture_requires_one_synthetic_local_file(self):
        for path in (None, 'plugin://example', 'https://example.invalid/private', '/private/file.mkv',
                     '/homefx-rehearsal/../clip.mkv', FIXTURE + '|Cookie=x', FIXTURE + '?token=x'):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, '^invalid_local_fixture$'):
                self.selection(fixture=path)
        self.assertEqual(self.player.items, [])

    def test_confirmation_is_detached_and_specific_to_the_episode(self):
        confirmed = dict(EPISODE)
        selection = self.selection(confirmed)
        confirmed['episode'] += 1
        self.assertEqual(selection.dispatch(confirmed), PlaybackResult.INVALID_INPUT)
        self.assertEqual(selection.dispatch(EPISODE), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.selection().dispatch(dict(MOVIE, path=FIXTURE)), PlaybackResult.INVALID_INPUT)
        self.assertEqual(self.player.items, [])

    def test_invalidated_selection_never_reaches_player(self):
        for attr, value, expected in (('cancelled', True, PlaybackResult.CANCELLED),
                                      ('cancelled', None, PlaybackResult.STATE_UNAVAILABLE),
                                      ('generation', 5, PlaybackResult.SESSION_CHANGED),
                                      ('now', 130, PlaybackResult.EXPIRED)):
            with self.subTest(attr=attr, value=value):
                selection = self.selection()
                original = getattr(self, attr)
                setattr(self, attr, value)
                self.assertEqual(selection.dispatch(MOVIE), expected)
                setattr(self, attr, original)
                self.assertEqual(selection.observe(8, 4, 1, 'av_started'), EventResult.STALE)
                self.assertEqual(selection.dispatch(MOVIE), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [])

    def test_generation_change_inside_dispatch_invalidates_late_start(self):
        selection = self.selection()
        self.player.on_play = lambda: setattr(self, 'generation', 5)
        self.assertEqual(selection.dispatch(MOVIE), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(selection.observe(8, 4, 1, 'av_started'), EventResult.TERMINAL)
        self.assertEqual(selection.snapshot().state, 'session_changed')
        self.assertEqual(self.player.items, [FIXTURE])

    def test_cancellation_during_final_owner_probe_spends_choice_without_dispatch(self):
        def owner():
            if checking:
                self.cancelled = True
            return self.generation

        def ready():
            nonlocal checking
            checking = True
            return True

        checking = False
        selection = NativePlayback(self.player, 8, 4, lambda: self.cancelled, owner,
                                   confirmed=MOVIE, fixture=FIXTURE)
        self.assertEqual(selection.dispatch(MOVIE, final_check=ready), PlaybackResult.CANCELLED)
        self.assertEqual(selection.dispatch(MOVIE), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(selection.observe(8, 4, 1, 'av_started'), EventResult.STALE)
        self.assertEqual(self.player.items, [])

    def test_cancellation_during_last_acknowledgement_check_cannot_undo_play(self):
        checks = []

        def owner():
            if self.player.items:
                checks.append(self.generation)
                # The observer checks ownership first, then dispatch checks it last.
                self.cancelled = len(checks) >= 2
            return self.generation

        selection = NativePlayback(self.player, 8, 4, lambda: self.cancelled, owner,
                                   confirmed=MOVIE, fixture=FIXTURE)
        self.assertEqual(selection.dispatch(MOVIE), PlaybackResult.START_UNCERTAIN)
        self.assertEqual(selection.dispatch(MOVIE), PlaybackResult.ALREADY_ATTEMPTED)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_view_check_consuming_the_startup_budget_blocks_dispatch(self):
        for seconds, expected_checks in ((30, 1), (16, 2), (15, 2)):
            with self.subTest(seconds=seconds):
                selection = self.selection()
                started = self.now

                def slow_view(cost=seconds):
                    self.now += cost
                    return True

                self.assertEqual(selection.dispatch(MOVIE, final_check=slow_view), PlaybackResult.EXPIRED)
                self.assertEqual(self.now - started, expected_checks * seconds)
                self.assertEqual(selection.dispatch(MOVIE), PlaybackResult.ALREADY_ATTEMPTED)
                self.assertEqual(self.player.items, [])

    def test_account_replacement_on_last_clock_read_blocks_dispatch(self):
        reads = []

        def clock():
            reads.append(self.now)
            if len(reads) == 3:
                self.generation += 1
            return self.now

        selection = NativePlayback(self.player, 8, 4, lambda: False, lambda: self.generation,
                                   confirmed=MOVIE, fixture=FIXTURE, clock=clock)
        self.assertEqual(selection.dispatch(MOVIE), PlaybackResult.SESSION_CHANGED)
        self.assertEqual(self.player.items, [])
