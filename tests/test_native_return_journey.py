"""Find a Continue row again after a separate synthetic recording stops."""
import tempfile
import unittest

from test_continue_widget_library import FeedSession
from test_native_playback import FIXTURE, RecordingPlayer
from resources.lib.trakt_library import Library
from resources.lib.trakt_preferences import AccountPreferences
from tools.native_origin import ContinueOrigin
from tools.native_playback import EventResult, PlaybackResult
from tools.native_session import RecordingSession


class ContinueReturnJourneyTests(unittest.TestCase):
    def setUp(self):
        self.profile = self.new_profile()
        self.feed = FeedSession()
        self.player = RecordingPlayer()
        self.recording = RecordingSession(self.player, self.feed.generation, lambda: False, self.feed.cache_key)

    def new_profile(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return directory.name

    def continue_view(self, profile):
        library = Library(self.feed, preferences=AccountPreferences(profile))
        ref = library.widget_continue_sources()['items'][0]['ref']
        result = library.widget_continue(ref)
        self.assertTrue(all(row['playable'] is False for row in result['items']))
        return ref, result

    def record_and_stop(self, index):
        ref, result = self.continue_view(self.profile)
        self.assertEqual([row['kind'] for row in result['items']], ['episode', 'movie'])
        origin = ContinueOrigin(ref, result, index)
        self.assertEqual(self.player.items, [])
        calls = list(self.feed.calls)
        candidate = {'identity': origin.identity, 'fixture': FIXTURE, 'authorized': True}
        self.assertEqual(self.recording.choose(origin.identity, [candidate], lambda _: 0, origin=origin),
                         PlaybackResult.ACCEPTED)
        events = self.recording.callbacks
        self.assertEqual(events.callback('onAVStarted')(), EventResult.ACCEPTED)
        self.assertEqual(events.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.assertEqual(self.feed.calls, calls)
        return self.recording.current

    def check_return(self, previous, profile, expected):
        ref, fresh = self.continue_view(profile)
        calls = list(self.feed.calls)
        self.assertEqual(self.recording.return_index(previous, ref, fresh), expected)
        self.assertEqual(self.feed.calls, calls)
        self.assertEqual(self.player.items, [FIXTURE])

    def test_owner_probe_that_clears_preferences_after_startup_check_blocks_dispatch(self):
        ref, result = self.continue_view(self.profile)
        guard = result['guard']
        setup = checked = False

        def clock():
            nonlocal setup
            setup = True
            return 0

        def check_view():
            nonlocal checked
            guard()
            checked = setup

        def owner():
            nonlocal checked
            if checked:
                checked = False
                AccountPreferences(self.profile).clear_all()
            return self.feed.cache_key()

        result['guard'] = check_view
        origin = ContinueOrigin(ref, result, 0)
        calls = list(self.feed.calls)
        session = RecordingSession(self.player, self.feed.generation, lambda: False, owner, clock=clock)
        candidate = {'identity': origin.identity, 'fixture': FIXTURE, 'authorized': True}
        outcome = session.choose(origin.identity, [candidate], lambda _: 0, origin=origin)
        self.assertEqual(outcome, PlaybackResult.CANCELLED)
        self.assertIsNone(session.callbacks)
        self.assertEqual(self.feed.calls, calls)
        self.assertEqual(self.player.items, [])

    def test_episode_moves_after_a_more_recent_movie_pause(self):
        previous = self.record_and_stop(0)
        self.feed.responses[('paused',)][0]['paused_at'] = '2020-01-04T00:00:00Z'
        self.check_return(previous, self.profile, 1)

    def test_removed_episode_does_not_target_movie_now_in_its_place(self):
        previous = self.record_and_stop(0)
        self.feed.responses[('paused',)].pop()
        self.check_return(previous, self.profile, None)

    def test_same_movie_in_another_profile_cannot_receive_the_return(self):
        previous = self.record_and_stop(1)
        self.check_return(previous, self.new_profile(), None)
