"""Open a synthetic saved Continue feed before and after one tagged recording."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from test_continue_widget_library import FeedSession
from test_native_playback import FIXTURE
from resources.lib.trakt_library import Library
from resources.lib.trakt_preferences import AccountPreferences
from tools.native_origin import ContinueOrigin
from tools.native_playback import EventResult
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal


class TaggedContinueTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.profile = directory.name
        self.feed = FeedSession()
        library = self.reopen()
        self.ref = library.widget_continue_sources()['items'][0]['ref']
        self.view = library.widget_continue(self.ref)
        self.assertEqual([row['kind'] for row in self.view['items']], ['episode', 'movie'])
        self.feed.calls.clear()
        self.record = Mock(return_value=None)
        self.local = Mock(side_effect=lambda title: [
            dict(identity=title, generation=1, fixture=FIXTURE, authorized=True)])
        self.pick = Mock(return_value=0)
        fixture = LocalFixture(self.record, lambda: FIXTURE, lambda: 12, lambda: 900)
        self.widget = WidgetLocal(1, lambda: False, self.feed.cache_key, local_fixture=fixture)
        self.refresh = Mock(side_effect=lambda ref: self.reopen().widget_continue(ref))

    def reopen(self):
        return Library(self.feed, preferences=AccountPreferences(self.profile))

    def start(self, index):
        origin = ContinueOrigin(self.ref, self.view, index)
        status = self.widget.discover(origin, requested=True, local=self.local, picker=self.pick)
        self.assertEqual(status, 'accepted')
        self.local.assert_called_once_with(origin.identity)
        self.pick.assert_called_once_with((('local', 'local', 0),), (), False)
        tags = (self.record.call_args.args[1],)
        self.record.assert_called_once_with(FIXTURE, tags[0])
        self.assertEqual(self.widget.capture('onAVStarted', origins=tags, at_ns=0)(), EventResult.ACCEPTED)
        self.assertEqual(self.widget.sample(origins=tags, at_ns=0), EventResult.ACCEPTED)
        self.assertEqual(self.feed.calls, [])
        self.assertTrue(all(row['playable'] is False for row in self.view['items']))
        return tags

    def test_reopen_once_after_delivery_locates_episode_below_newer_movie(self):
        tags = self.start(0)
        stop = self.widget.capture('onPlayBackStopped', origins=tags)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.feed.responses[('paused',)][0]['paused_at'] = '2020-01-04T00:00:00Z'
        self.assertEqual(self.widget.take_focus(self.refresh, origins=tags), 1)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_called_once_with(self.ref)
        self.assertCountEqual(self.feed.calls, [('settings',), ('paused',), ('watched_movies',),
                                               ('movie_details', 1), ('show_progress', 20, False),
                                               ('episode_details', 20, 1, 1)])

    def test_removed_movie_does_not_restore_a_neighbour(self):
        tags = self.start(1)
        self.assertEqual(self.widget.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
        self.feed.responses[('paused',)].pop(0)
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_called_once_with(self.ref)
        self.assertNotIn(('movie_details', 1), self.feed.calls)

    def test_disconnect_after_delivery_prevents_a_fresh_feed_read(self):
        tags = self.start(1)
        self.assertEqual(self.widget.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
        self.feed.disconnect()
        self.assertIsNone(self.widget.take_focus(self.refresh, origins=tags))
        self.refresh.assert_not_called()
        self.assertEqual(self.feed.calls, [])

    def test_cleared_preferences_before_discovery_keep_the_title_private(self):
        origin = ContinueOrigin(self.ref, self.view, 0)
        AccountPreferences(self.profile).clear_all()
        self.widget.discover(origin, requested=True, local=self.local, picker=self.pick)
        self.local.assert_not_called()
        self.pick.assert_not_called()
        self.record.assert_not_called()
        self.assertEqual(self.feed.calls, [])
