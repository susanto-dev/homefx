"""From a refreshed saved list to an explicit season, episode and separate source."""
from unittest import TestCase
from unittest.mock import Mock

import test_trakt_episode_filter as episodes
import test_widget_returned_folder as returned
from tools.episode_origin import EpisodeOrigin
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult
from resources.lib.trakt_client import Response


class ReturnedShowTests(TestCase):
    def setUp(self):
        data = self.data = episodes.EpisodeFilterTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        flow = self.flow = returned.ReturnedFolderTests()
        flow.data, flow.account, flow.session = data, 'synthetic-account', data.library._session
        self.items = [dict(type='movie', movie=dict(ids=dict(trakt=i), title=f'Synthetic {i}'))
                      for i in range(1, 21)]
        self.items.extend([dict(type=kind, **{kind: dict(ids=dict(trakt=22), title='Synthetic')})
                           for kind in ('movie', 'show')])

        def api(method, path, headers, body=None):
            if '/items?' in path:
                data.calls.append(path)
                return Response(200, body=self.items)
            return data.api(method, path, headers, body)

        flow.session._api = api
        data.library.clear()
        initial = data.library.widget_list_page(data.ref, 2)
        self.movie = ListOrigin(data.ref, initial, 0)
        self.route = data.ref, initial['items'][1]['item_ref'], 1, 'aired_unwatched'
        self.episode = EpisodeOrigin(self.route, data.library.widget_episodes(*self.route), 0)
        flow.record(self.episode, 143, save=True)
        self.video, self.tags = flow.record(self.movie, 75, save=True)
        self.items[-2:] = reversed(self.items[-2:])
        data.library.clear()
        data.calls.clear()
        self.read = Mock(side_effect=data.library.widget_episodes)

    def page(self, browse=True):
        return self.video.take_list_page(self.data.library.widget_list_page, requested=True,
                                         origins=self.tags, browse=browse)

    def test_mixed_second_page_to_episode_resume_and_independent_filtered_focus(self):
        page = self.page()
        view, focus = page.display()
        self.assertEqual((view['page'], focus), (2, 1))
        self.assertEqual([row['kind'] for row in view['items']], ['show', 'movie'])
        self.assertEqual(len(self.data.calls), 4)
        self.data.calls.clear()
        child = page.open_season(0, 1, self.read, requested=True, episode_filter='aired_unwatched')
        self.read.assert_called_once_with(*self.route)
        self.assertEqual(len(self.data.calls), 3)
        self.data.calls.clear()
        self.assertEqual([row['episode'] for row in child.display()['items']], [3, 7, 2])
        self.assertIsNone(child.select(0, requested=False))
        selected = child.select(0, requested=True)
        self.assertEqual((selected._source, selected.identity), (self.route, self.episode.identity))
        replay, tags = self.flow.record(selected, 143)
        self.assertEqual(self.data.calls, [])
        self.assertEqual(replay.capture('onPlayBackStopped', origins=tags)(), EventResult.ACCEPTED)
        self.data.pauses.clear()
        self.data.library.clear()
        self.assertEqual(replay.take_focus(self.read, origins=tags), 2)
        self.assertEqual(len(self.data.calls), 7)
        self.data.calls.clear()
        self.assertEqual(page.display()[1], focus)
        self.assertEqual(page.select(focus, requested=True).identity, self.movie.identity)
        self.assertEqual(self.data.calls, [])

    def test_default_movie_only_page_never_reads_a_season(self):
        page = self.page(browse=False)
        self.assertIsNone(page.open_season(0, 1, self.read, requested=True))
        self.read.assert_not_called()

    def test_invalid_route_movie_or_cancel_do_not_disclose_a_show(self):
        page = self.page()
        self.assertIsNone(page.open_season(0, 1, self.read, requested=False))
        self.assertIsNone(page.open_season(1, 1, self.read, requested=True))
        self.assertIsNone(page.open_season(0, True, self.read, requested=True))
        self.assertIsNone(page.open_season(0, 1, self.read, requested=True, episode_filter='unknown'))
        self.read.assert_not_called()
        child = page.open_season(0, 1, self.read, requested=True)
        self.assertEqual(len(child.display()['items']), 7)
        self.assertIsNone(child.select(4, requested=True))
        self.assertIsNone(child.select(5, requested=True))
        self.assertEqual(child.select(1, requested=True).identity['episode'], 2)

    def test_wrong_show_and_reordered_siblings_cannot_substitute_an_episode(self):
        page = self.page()
        original = self.read(*self.route)
        wrong = [dict(row, show_id=99, show_trakt_id=99) for row in original['items']]
        self.assertIsNone(page.open_season(0, 1, lambda *_: dict(original, items=wrong), requested=True,
                                           episode_filter='aired_unwatched'))
        child = page.open_season(0, 1, self.read, requested=True, episode_filter='aired_unwatched')
        child.display()['items'].reverse()
        self.assertIsNone(child.select(0, requested=True))
        self.assertIsNone(child.display())
        self.assertEqual(page.display()[1], 1)

    def test_parent_reorder_during_nested_read_closes_both_views(self):
        page = self.page()
        view, _ = page.display()
        nested = []

        def read(*route):
            nested.append(page.open_season(0, 1, self.read, requested=True))
            view['items'].reverse()
            return self.read(*route)

        self.assertIsNone(page.open_season(0, 1, read, requested=True))
        self.assertEqual(nested, [None])
        self.read.assert_called_once()
        self.assertIsNone(page.display())

    def test_single_unwatched_episode_requires_selection_and_loses_access_with_parent(self):
        page = self.page()
        for progress in self.data.progress:
            progress['completed'] = progress['number'] != 3
        self.data.library.clear()
        self.data.calls.clear()
        child = page.open_season(0, 1, self.read, requested=True, episode_filter='aired_unwatched')
        self.assertEqual(len(self.data.calls), 7)
        self.assertEqual([row['episode'] for row in child.display()['items']], [3])
        self.assertIsNone(child.select(0, requested=False))
        episodes.AccountPreferences(self.data.profile).clear_all()
        self.assertIsNone(child.select(0, requested=True))
        self.assertIsNone(child.display())
        self.assertIsNone(page.display())
        self.read.assert_called_once()
