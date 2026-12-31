"""One guarded episode detail return from a tagged selected-show recording."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_trakt_episode_filter as episodes
import test_widget_tagged_local as lists
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_preferences import AccountPreferences
from tools import episode_origin
from tools.episode_origin import EpisodeOrigin
from tools.native_playback import EventResult


class EpisodeDetailReturnTests(TestCase):
    def setUp(self):
        self.case = lists.TaggedWidgetTests()
        self.data = episodes.EpisodeFilterTests()
        for fixture in (self.case, self.data):
            self.addCleanup(fixture.doCleanups)
            fixture.setUp()
        self.widget = self.case.widget
        self.library = self.data.library
        self.read = Mock(side_effect=self.library.widget_episode_details)
        self.season = Mock(side_effect=self.library.widget_episodes)

    def start(self, selection='aired_unwatched', *, number=3, deliver=True):
        self.route = self.data.ref, self.data.item, 1, selection
        view = self.library.widget_episodes(*self.route)
        index = next(i for i, row in enumerate(view['items']) if row['episode'] == number)
        self.row = view['items'][index]
        self.tags = self.case.start(EpisodeOrigin(self.route, view, index))
        self.stop = self.widget.capture('onPlayBackStopped', origins=self.tags)
        if deliver:
            self.assertEqual(self.stop(), EventResult.ACCEPTED)
        self.library.clear()
        self.data.calls.clear()

    def details(self, **options):
        defaults = dict(requested=True, read=self.read, origins=self.tags)
        return self.widget.take_episode_details(**dict(defaults, **options))

    def spent(self):
        self.assertIsNone(self.details())
        self.assertIsNone(self.widget.take_focus(self.season, origins=self.tags))
        self.season.assert_not_called()
        self.read.assert_called_once_with(*self.route[:3], self.row['episode'])
        self.case.record.assert_called_once()

    def test_filtered_episode_returns_after_progress_reorder_and_guard_expires_on_deselection(self):
        self.start(deliver=False)
        self.assertIsNone(self.details())
        self.assertEqual(self.stop(), EventResult.ACCEPTED)
        self.assertIsNone(self.details(requested=False))
        for tags in ((), self.tags * 2, (object(),)):
            self.assertIsNone(self.details(origins=tags))
        self.assertIsNone(self.widget.take_list_details(self.read, requested=True, origins=self.tags))
        self.assertIsNone(self.widget.take_continue_details(self.read, requested=True, origins=self.tags))
        self.read.assert_not_called()
        self.data.pauses.clear()
        detail = self.details()
        self.assertEqual(len(detail['items']), 1)
        row = detail['items'][0]
        self.assertEqual((row['trakt_id'], row['episode'], row['progress']), (103, 3, 0))
        self.assertTrue(row['aired_unwatched'])
        self.assertFalse(row.get('playable', False))
        self.assertIsNone(detail['guard']())
        self.spent()
        self.withdraw()
        with self.assertRaises(AuthError):
            detail['guard']()

    def withdraw(self):
        AccountPreferences(self.data.profile).save('synthetic-account', [])

    def test_completed_episode_is_not_returned_to_aired_unwatched(self):
        self.start()
        self.data.progress[2]['completed'] = True
        self.assertIsNone(self.details())
        self.spent()

    def test_same_completion_is_visible_in_all_with_fresh_watched_state(self):
        self.start('all')
        self.data.progress[2]['completed'] = True
        row, = self.details()['items']
        self.assertEqual((row['episode'], row['trakt_id'], row['progress']), (3, 103, 0))
        self.assertTrue(row['watched'])
        self.assertFalse(row['aired_unwatched'])
        self.spent()

    def test_replacement_at_same_coordinates_does_not_inherit_the_return(self):
        self.start('all')
        self.data.pauses.clear()
        self.data.episodes[2]['ids']['trakt'] = 999
        self.assertIsNone(self.details())
        self.spent()

    def test_unknown_watched_state_cannot_satisfy_original_filter(self):
        self.start()
        self.data.progress.clear()
        self.assertIsNone(self.details())
        self.spent()

    def test_deselection_before_read_keeps_original_route_private(self):
        self.start()
        self.withdraw()
        self.assertIsNone(self.details())
        self.read.assert_not_called()
        self.assertEqual(self.data.calls, [])

    def test_interrupted_detail_cannot_retry_or_open_the_full_season(self):
        self.start()
        nested = []

        def read(*args):
            nested.append(self.details())
            nested.append(self.widget.take_focus(self.season, origins=self.tags))
            detail = self.library.widget_episode_details(*args)
            self.withdraw()
            return detail

        self.read.side_effect = read
        self.assertIsNone(self.details())
        self.assertEqual(nested, [None, None])
        self.spent()

    def test_large_season_is_checked_once_but_only_one_identity_is_rechecked_for_display(self):
        self.data.episodes = [self.data.episode(n, '2026-11-01T00:00:00Z') for n in range(1, 501)]
        self.data.pauses.clear()
        self.start('all', number=500)
        with patch.object(episode_origin, '_identity', wraps=episode_origin._identity) as identities:
            row, = self.details()['items']
        self.assertEqual((row['trakt_id'], row['episode']), (600, 500))
        self.assertEqual({call.args[0]['episode'] for call in identities.call_args_list}, {500})
        self.assertEqual(identities.call_count, 4)
        self.assertEqual(self.data.calls.count('/shows/22/seasons/1?extended=full'), 1)
        self.assertEqual(sum(path.startswith('/shows/22/progress/') for path in self.data.calls), 1)
        self.assertEqual(sum(path.startswith('/sync/playback?') for path in self.data.calls), 1)
        self.spent()

    def test_unrelated_wrong_season_row_still_invalidates_the_entire_read(self):
        self.start()
        self.data.episodes.append(self.data.episode(8, '2026-11-20T00:00:00Z', season=2))
        self.assertIsNone(self.details())
        self.spent()
