"""Choose an independent recorded pause from the same fresh Video folder."""
from unittest import TestCase
from unittest.mock import Mock

import test_continue_tagged as mixed
import test_trakt_episode_filter as episodes
from test_widget_tagged_restart import NOW, STOP
from resources.lib.trakt_preferences import AccountPreferences
from tools.episode_origin import EpisodeOrigin
from tools.local_restart import LocalRestart
from tools.native_origin import ContinueOrigin
from tools.native_playback import EventResult
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal


class ReturnedFolderTests(TestCase):
    def open(self, *, season=False):
        data = self.data = episodes.EpisodeFilterTests() if season else mixed.TaggedContinueTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        if season:
            self.account = 'synthetic-account'
            self.session = data.library._session
            route = data.ref, data.item, 1, 'aired_unwatched'
            view = data.library.widget_episodes(*route)
            self.current, self.other = (EpisodeOrigin(route, view, index) for index in (0, 1))
            self.read = Mock(side_effect=data.library.widget_episodes)
            self.calls = data.calls
            data.library.clear()
        else:
            self.account = data.feed.account
            self.session = data.feed
            self.current, self.other = (ContinueOrigin(data.ref, data.view, index) for index in (0, 1))
            self.read = data.refresh
            self.calls = data.feed.calls
        self.calls.clear()
        self.record(self.other, 143, save=True)
        self.widget, self.tags = self.record(self.current, 75, save=True)
        self.assertEqual(self.calls, [])
        if season:
            data.pauses.clear()
        else:
            data.feed.responses[('paused',)][0]['paused_at'] = '2020-01-04T00:00:00Z'

    def record(self, origin, offset, *, save=False):
        generation = self.session.cache_key()
        restart = LocalRestart(self.data.profile, lambda: (self.account, self.session.cache_key()))
        path = f'/homefx-rehearsal/row{offset}.mkv'
        record = Mock(return_value=None)
        position = Mock(return_value=offset)
        fixture = LocalFixture(record, lambda: path, position, lambda: 900)
        video = WidgetLocal(generation, lambda: False, self.session.cache_key, local_fixture=fixture,
                            account=self.account, restart=restart)
        reader = Mock(return_value=[dict(identity=origin.identity, authorized=True,
                                         generation=generation, fixture=path)])
        self.assertEqual(video.discover(origin, requested=True, local=reader, picker=lambda *_: 0), 'accepted')
        reader.assert_called_once_with(origin.identity)
        tags = record.call_args.args[1],
        self.assertEqual(video.capture('onAVStarted', origins=tags, at_ns=0)(), EventResult.ACCEPTED)
        if save:
            self.assertEqual(video.sample(origins=tags), EventResult.ACCEPTED)
            self.assertEqual(video.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
            self.assertTrue(video.save_stop(edition='cut', at=STOP, origins=tags))
        else:
            prompt = Mock(return_value=0)
            self.assertEqual(video.resume(edition='cut', duration=900, as_of=NOW, prompt=prompt,
                                          origins=tags), ('resume', offset))
            prompt.assert_called_once()
            position.assert_not_called()
            self.assertTrue(video.observe_landing(1, origins=tags))
            position.assert_called_once()
        return video, tags

    def folder(self):
        return self.widget.take_folder(self.read, requested=True, origins=self.tags)

    def test_mixed_continue_reorders_then_selected_movie_resumes_independently(self):
        self.open()
        folder = self.folder()
        view, focus = folder.display()
        self.assertEqual((focus, view['items'][focus]['kind']), (1, 'episode'))
        self.assertEqual(len(self.calls), 6)
        self.read.assert_called_once_with(self.data.ref)
        self.calls.clear()
        self.assertIsNone(self.folder())
        self.assertIsNone(self.widget.take_focus(self.read, origins=self.tags))
        self.assertIsNone(folder.select(0, requested=False))
        for invalid in (True, -1, 2):
            self.assertIsNone(folder.select(invalid, requested=True))
        selected = folder.select(0, requested=True)
        self.assertEqual(selected.identity, self.other.identity)
        self.record(selected, 143)
        self.assertEqual(self.calls, [])

    def test_filtered_season_reorders_and_reopens_a_different_episode_on_the_original_route(self):
        self.open(season=True)
        folder = self.folder()
        view, focus = folder.display()
        self.assertEqual(view['items'][focus]['episode'], 3)
        self.assertNotEqual(focus, 0)
        self.assertEqual(len(self.calls), 7)
        self.read.assert_called_once_with(self.data.ref, self.data.item, 1, 'aired_unwatched')
        self.calls.clear()
        selected = folder.select(0, requested=True)
        self.assertEqual(selected.identity, self.other.identity)
        self.assertEqual(selected._source, self.current._source)
        self.record(selected, 143)
        self.assertEqual(self.calls, [])

    def test_reordered_neighbours_cannot_substitute_for_the_chosen_episode(self):
        self.open(season=True)
        folder = self.folder()
        view, focus = folder.display()
        self.assertEqual(focus, 2)
        view['items'][:2] = reversed(view['items'][:2])
        self.assertIsNone(folder.select(0, requested=True))
        self.assertIsNone(folder.display())

    def test_watched_episode_leaves_original_filter_even_if_its_number_stays_put(self):
        self.open(season=True)
        folder = self.folder()
        view, _ = folder.display()
        view['items'][0].update(watched=True, aired_unwatched=False)
        self.assertIsNone(folder.select(0, requested=True))
        self.read.assert_called_once()

    def test_withdrawn_continue_folder_cannot_reopen_a_pause(self):
        self.open()
        folder = self.folder()
        self.assertIsNotNone(folder.display())
        AccountPreferences(self.data.profile).clear_all()
        self.assertIsNone(folder.select(1, requested=True))
        self.assertIsNone(folder.display())
        self.read.assert_called_once()

    def test_removed_original_episode_leaves_no_automatic_substitute(self):
        self.open()
        self.data.feed.responses[('paused',)].pop()
        self.assertIsNone(self.folder())
        self.assertIsNone(self.widget.take_focus(self.read, origins=self.tags))
        self.read.assert_called_once()
