"""Reopen just one read-only Continue detail after a tagged fixture stops."""
from functools import partial
from unittest import TestCase
from unittest.mock import Mock

import test_continue_tagged as mixed
import test_widget_tagged_local as lists
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_preferences import AccountPreferences, PreferencesError
from tools.native_playback import EventResult


class ContinueDetailReturnTests(TestCase):
    def setUp(self):
        case = self.case = mixed.TaggedContinueTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.feed, self.widget = case.feed, case.widget
        self.read = Mock(side_effect=lambda ref, item: case.reopen().widget_continue_details(ref, item))

    def start(self, index, *, deliver=True):
        self.tags = self.case.start(index)
        self.original = self.case.view['items'][index]
        self.stop = self.widget.capture('onPlayBackStopped', origins=self.tags)
        if deliver:
            self.assertEqual(self.stop(), EventResult.ACCEPTED)

    def details(self, **options):
        defaults = dict(requested=True, read=self.read, origins=self.tags)
        return self.widget.take_continue_details(**dict(defaults, **options))

    def spent(self):
        self.assertIsNone(self.details())
        self.assertIsNone(self.widget.take_focus(self.case.refresh, origins=self.tags))
        self.case.refresh.assert_not_called()
        self.read.assert_called_once_with(self.case.ref, self.original['item_ref'])
        self.case.record.assert_called_once()

    def test_reordered_episode_uses_latest_pause_and_only_its_own_enrichment(self):
        self.start(0, deliver=False)
        self.assertIsNone(self.details())
        self.assertEqual(self.stop(), EventResult.ACCEPTED)
        for tags in ((), (object(),), self.tags * 2):
            self.assertIsNone(self.details(origins=tags))
        self.assertIsNone(self.details(requested=False))
        self.read.assert_not_called()
        movie, episode = self.feed.responses[('paused',)]
        movie['paused_at'] = '2020-01-04T00:00:00Z'
        episode['progress'] = 53
        result = self.details()
        self.assertEqual(result['items'], [dict(self.original, progress=53)])
        self.assertIsNone(result['guard']())
        self.assertFalse(result['items'][0]['playable'])
        self.assertNotIn('resume', result['items'][0])
        self.spent()
        self.assertEqual(self.feed.calls, [('settings',), ('paused',), ('show_progress', 20, False),
                                           ('episode_details', 20, 1, 1)])
        AccountPreferences(self.case.profile).clear_all()
        with self.assertRaises(PreferencesError):
            result['guard']()

    def test_movie_return_avoids_unrelated_episode_outage(self):
        self.start(1)

        def offline(key):
            if key[0] == 'show_progress':
                raise ApiError('transport')

        self.feed.hook = offline
        self.assertEqual(self.details()['items'], [self.original])
        self.spent()
        self.assertEqual(self.feed.calls, [('settings',), ('paused',), ('watched_movies',), ('movie_details', 1)])

    def test_episodes_only_folder_keeps_its_own_reference(self):
        library = self.case.reopen()
        self.case.ref = library.widget_continue_sources()['items'][2]['ref']
        self.case.view = library.widget_continue(self.case.ref, 'continue_episodes')
        self.feed.calls.clear()
        self.start(0)
        self.read.side_effect = partial(self.case.reopen().widget_continue_details, feed='continue_episodes')
        self.assertEqual(self.details()['items'], [self.original])
        self.spent()
        self.assertEqual(len(self.feed.calls), 4)

    def test_removed_episode_stops_at_pause_check_and_never_reopens_the_folder(self):
        self.start(0)
        self.feed.responses[('paused',)].pop(1)
        self.assertIsNone(self.details())
        self.spent()
        self.assertEqual(self.feed.calls, [('settings',), ('paused',)])

    def test_watched_movie_does_not_return_cached_details(self):
        self.start(1)
        self.feed.responses[('watched_movies',)] = (1,)
        self.assertIsNone(self.details())
        self.spent()

    def test_withdrawal_before_refresh_shares_no_reference(self):
        self.start(1)
        AccountPreferences(self.case.profile).clear_all()
        self.assertIsNone(self.details())
        self.read.assert_not_called()
        self.assertEqual(self.feed.calls, [])

    def test_unexpected_full_folder_is_not_a_detail_even_when_first_row_matches(self):
        self.start(0)
        self.read.side_effect = lambda ref, _: self.case.reopen().widget_continue(ref)
        self.assertIsNone(self.details())
        self.spent()

    def test_reentrant_return_cannot_consume_the_outer_request_or_substitute_a_neighbour(self):
        self.start(0)
        nested = []

        def substitute(ref, item):
            nested.append(self.widget.take_focus(self.case.refresh, origins=self.tags))
            nested.append(self.details())
            return self.case.reopen().widget_continue_details(ref, self.case.view['items'][1]['item_ref'])

        self.read.side_effect = substitute
        self.assertIsNone(self.details())
        self.assertEqual(nested, [None, None])
        self.spent()

    def test_wrong_route_never_spends_a_saved_list_return(self):
        case = lists.TaggedWidgetTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        tags = case.start()
        case.stop(tags)
        self.assertIsNone(case.widget.take_continue_details(self.read, requested=True, origins=tags))
        self.read.assert_not_called()
        self.assertEqual(case.widget.take_focus(case.refresh, origins=tags), 0)
