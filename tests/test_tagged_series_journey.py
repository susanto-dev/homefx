"""Exercise saved Next against full read-only series views, including a late correction."""
from unittest import TestCase
from unittest.mock import Mock

from test_widget_tagged_restart import ACCOUNT, FILE, NOW
from widget_fixtures import WidgetDirectoryFixture
from resources.lib.trakt_client import Response
from tools.episode_origin import EpisodeOrigin
from tools.local_restart import LocalRestart
from tools.native_playback import EventResult
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal
from tools.widget_local_review import WidgetLocalReview
from tools.widget_next import WidgetNext, WidgetSeries


SECOND = '/homefx-rehearsal/second.mkv'


class TaggedSeriesJourney(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.watched = False
        self.incomplete = False
        self.intercept = self.series_api
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.show = self.library.widget_list(self.ref)['items'][1]['item_ref']
        self.origin = self.episode(1)
        self.reads = []
        self.position = 0
        self.record = Mock(return_value=None)
        fixture = LocalFixture(self.record, lambda: self.record.call_args.args[0],
                               lambda: self.position, lambda: 100)
        restart = LocalRestart(self.profile, lambda: (ACCOUNT, 4))
        self.widget = WidgetLocal(4, lambda: False, lambda: 4, local_fixture=fixture,
                                  account=ACCOUNT, restart=restart)
        self.outcome = Mock(side_effect=self.complete)
        self.review = WidgetLocalReview(self.widget, exclusive=lambda: True, unmodified=lambda *_: True,
                                        outcome=self.outcome)
        self.following = WidgetNext(self.origin, 4, dict(self.origin.identity, season=2), 201, self.read_series)
        self.prompt = Mock(return_value=True)

    def complete(self, *_):
        self.watched = True
        return "scrobble"

    def series_api(self, path):
        if path == '/shows/20/seasons?extended=full':
            return Response(200, body=[dict(number=s, ids=dict(trakt=s), episode_count=1) for s in (2, 1)])
        for season in (1, 2):
            if path == f'/shows/20/seasons/{season}?extended=full':
                rows = [dict(season=season, number=1, ids=dict(trakt=100 * season + 1),
                             title='Synthetic', first_aired='2020-01-01T00:00:00Z')]
                return Response(200, body=[] if season == 2 and self.incomplete else rows)
        if path.startswith('/shows/20/progress/watched?'):
            return Response(200, body=dict(seasons=[
                dict(number=s, episodes=[dict(number=1, completed=s == 1 and self.watched)]) for s in (1, 2)]))
        if path.startswith('/sync/playback?'):
            return Response(200, body=[])

    def episode(self, season):
        route = self.ref, self.show, season, 'all'
        return EpisodeOrigin(route, self.reopen().widget_episodes(*route), 0)

    def read_series(self, show):
        start = len(self.calls)
        try:
            rows = self.reopen().series_view(show, now=NOW)
            return WidgetSeries(4, NOW, rows, lambda: None)
        finally:
            self.reads.append(self.calls[start:])

    @staticmethod
    def grants(identity, path):
        return [dict(identity=identity, generation=4, authorized=True, fixture=path)]

    def offer(self):
        status = self.widget.discover(self.origin, requested=True, local=lambda title: self.grants(title, FILE),
                                      picker=lambda *_: 0)
        self.assertEqual(status, 'accepted')
        self.tags = (self.record.call_args.args[1],)
        self.assertEqual(self.widget.capture('onAVStarted', origins=self.tags, at_ns=0)(), EventResult.ACCEPTED)
        self.assertEqual(self.review.report(origins=self.tags), ('recorded', None))
        for position in (0, 95):
            self.position = position
            self.assertEqual(self.widget.sample(origins=self.tags, at_ns=position * 10**9), EventResult.ACCEPTED)
        self.assertEqual(self.widget.capture('onPlayBackEnded', origins=self.tags)(), EventResult.ACCEPTED)
        status, _, approved = self.review.review_and_offer(self.following, self.prompt, origins=self.tags)
        self.assertEqual(status, 'watched')
        self.outcome.assert_called_once()
        self.record.assert_called_once()
        return approved

    def choose(self, picker):
        return self.review.choose_next(self.episode(2), requested=True, local=lambda title: self.grants(title, SECOND),
                                       picker=picker, origins=self.tags)

    def test_two_season_reloads_observe_both_seasons_and_verify_each_watch_snapshot(self):
        self.assertTrue(self.offer())
        self.assertEqual(self.choose(lambda _: 0), 'accepted')
        self.assertEqual(self.record.call_args.args[0], SECOND)
        self.assertEqual(len(self.reads), 3)
        for paths in self.reads:
            self.assertEqual(len(paths), 6)
            self.assertIn('/shows/20/seasons/1?extended=full', paths)
            self.assertIn('/shows/20/seasons/2?extended=full', paths)
            self.assertTrue(any(path.startswith('/shows/20/progress/watched?') for path in paths))

    def test_history_correction_during_picker_prevents_cross_season_dispatch(self):
        self.assertTrue(self.offer())

        def correct(_):
            self.watched = False
            return 0

        self.assertNotEqual(self.choose(correct), 'accepted')
        self.assertFalse(self.watched)
        self.record.assert_called_once()
        self.outcome.assert_called_once()

    def test_truncated_season_does_not_turn_a_filtered_page_into_a_next_offer(self):
        self.incomplete = True
        self.assertFalse(self.offer())
        self.prompt.assert_not_called()
        self.assertEqual(len(self.reads), 1)
