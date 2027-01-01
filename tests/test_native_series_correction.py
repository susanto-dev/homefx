"""A fresh correction can rule out Next before computing dashboard progress."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_native_series_offer as offer
from test_native_next import NEXT
from test_native_playback import EPISODE, FIXTURE
from test_native_selection import source
from test_native_series import row

from tools.native_playback import PlaybackResult
from tools.native_series import reconcile_snapshot, trakt_views


class NextCorrectionTests(TestCase):
    def setUp(self):
        self.case = offer.SeriesOfferTests()
        self.case.setUp()
        self.case.finish()
        self.session = self.case.session
        self.previous = self.case.previous
        self.series = offer.rows() + [
            row(dict(EPISODE, season=1, episode=n), True, n + 100) for n in range(1, 4999)]
        self.read = Mock(return_value=self.series)

    def test_undo_during_source_choice_keeps_final_read_but_skips_dashboard(self):
        candidates = [source(f'/homefx-rehearsal/file_{n}.mkv', NEXT) for n in range(20)]

        def pick(labels):
            if len(labels) == 2:
                return 1
            self.series[0].update(watched=False, aired_unwatched=True)
            return 9

        picker = Mock(side_effect=pick)
        with patch.object(trakt_views, 'show_progress', wraps=trakt_views.show_progress) as dashboard:
            self.assertTrue(self.session.offer_from_series(self.previous, NEXT, self.read, lambda _: True))
            result = self.session.choose_next(self.previous, candidates, picker, compact=True)
        self.assertEqual(result, PlaybackResult.CANCELLED)
        self.assertEqual(picker.call_count, 2)
        self.assertEqual(self.read.call_count, 4)
        self.assertEqual(self.case.player.items, [FIXTURE])
        self.assertEqual(dashboard.call_count, 3)

    def test_missing_completion_after_approval_prevents_source_menu(self):
        def approve(_):
            self.series.pop(0)
            return True

        with patch.object(trakt_views, 'show_progress', wraps=trakt_views.show_progress) as dashboard:
            self.assertFalse(self.session.offer_from_series(self.previous, NEXT, self.read, approve))
        picker = Mock()
        self.assertEqual(self.session.choose_next(self.previous, self.case.candidates, picker),
                         PlaybackResult.ALREADY_ATTEMPTED)
        picker.assert_not_called()
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual(dashboard.call_count, 1)

    def test_matching_pair_still_requires_unique_coordinates_through_last_row(self):
        self.series[-1] = dict(self.series[0], trakt_id=9000)
        prompt = Mock(return_value=True)
        self.assertFalse(self.session.offer_from_series(self.previous, NEXT, self.read, prompt))
        prompt.assert_not_called()
        self.read.assert_called_once()

    def test_incomplete_rows_and_non_integer_coordinates_cannot_supply_completion(self):
        class InvalidNumber:
            def __eq__(self, other):
                raise AssertionError('unexpected coordinate comparison')

        for key in ('season', 'episode', 'kind', 'trakt_id', 'watched', 'release_status', 'aired_unwatched'):
            with self.subTest(missing=key):
                rows = offer.rows()
                del rows[0][key]
                self.assertIsNone(reconcile_snapshot(EPISODE, NEXT, 4, rows))
        for key in ('season', 'episode'):
            with self.subTest(invalid=key):
                rows = offer.rows()
                rows[0][key] = InvalidNumber()
                self.assertIsNone(reconcile_snapshot(EPISODE, NEXT, 4, rows))
