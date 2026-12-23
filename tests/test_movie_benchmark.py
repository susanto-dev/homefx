"""Check the combined movie workload across two paged lists and two pause pages."""
import unittest
from unittest.mock import patch

from tools import benchmark_movies as benchmark


# Both lists contain IDs 60 through 101. Of 160 distinct movies, 100 are
# released, 30 upcoming and 30 undated. Their watched counts are 20, 10, 10.
FILTER_ROWS = {
    'all': 160, 'watched': 40, 'unwatched': 120, 'upcoming': 30,
    'released_unwatched': 80, 'unfinished': 40, 'released_no_pause': 40,
    'undated_unwatched': 20,
}


class MovieWorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = benchmark.measure()

    def test_all_filters_share_the_same_complete_read_budget(self):
        for name, rows in FILTER_ROWS.items():
            with self.subTest(view=name):
                self.assertEqual(self.report[name], dict(rows=rows, gets=10, list_reads=4,
                                                         history_reads=1, pause_reads=2))

    def test_missing_last_pause_page_cannot_classify_movies_as_unpaused(self):
        # The failed pause snapshot stops the join before watched history.
        self.assertEqual(self.report['offline'], dict(rows=0, gets=9, list_reads=4,
                                                      history_reads=0, pause_reads=2))
        self.assertEqual(self.report['retry'], self.report['released_no_pause'])

    def test_only_named_aggregate_counters_are_reported(self):
        self.assertEqual(set(self.report), set(FILTER_ROWS) | {'offline', 'retry'})
        for sample in self.report.values():
            self.assertEqual(set(sample), {'rows', 'gets', 'list_reads', 'history_reads', 'pause_reads'})
            self.assertTrue(all(type(value) is int and value >= 0 for value in sample.values()))

    def test_wrong_movie_on_final_pause_page_cannot_pass_by_count(self):
        pause = benchmark.pause

        def misattribute(ident, reset=False):
            # Moving one partial pause between two released, unwatched movies
            # preserves all eight row counts and the number of provider reads.
            return pause(62 if ident == 21 else ident, reset=reset)

        with patch.object(benchmark, 'pause', misattribute), self.assertRaises(AssertionError):
            benchmark.measure()
