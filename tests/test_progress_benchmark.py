"""Regression budgets for the synthetic progress directory workload."""
import unittest

from tools import benchmark_progress


CALENDARS = {'calendar', 'calendar_selected'}
ACCOUNT_CONTINUE = {'continue_mixed', 'continue_movies', 'continue_episodes'}
# Rendered tiles across ten distinct shows at noon UTC and the next midnight.
WINDOW_ROWS = {
    'selected_recent_7': (20, 30),
    'selected_recent_30': (40, 50),
    'selected_upcoming_7': (40, 20),
    'selected_today': (30, 10),
}


class ProgressWorkloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = benchmark_progress.measure()

    def test_reopen_respects_feed_scope_and_request_budgets(self):
        for feed, rows, budget, lists, history, calendar in [
                ('continue', 5, 12, 0, 5, 0), ('calendar', 12, 2, 0, 0, 1),
                ('calendar_selected', 10, 6, 2, 0, 1),
                ('next', 10, 36, 2, 10, 0), ('selected_next', 10, 36, 2, 10, 0),
                ('selected_continue', 5, 36, 2, 10, 0), ('selected_upcoming', 10, 36, 2, 10, 0),
                ('selected_unwatched', 110, 36, 2, 10, 0)]:
            for phase in ('first', 'reopen'):
                with self.subTest(feed=feed, phase=phase):
                    sample = self.report[feed][phase]
                    self.assertEqual(sample['rows'], rows)
                    self.assertLessEqual(sample['gets'], budget)
                    self.assertEqual(sample['list_reads'], lists)
                    self.assertEqual(sample['history_reads'], history)
                    self.assertEqual(sample['calendar_reads'], calendar)

    def test_selected_guard_work_stays_bounded_on_fresh_opens_and_direct_pages(self):
        def check(sample):
            self.assertGreater(sample['preference_transactions'], 0)
            self.assertLessEqual(sample['preference_transactions'], 99)
            self.assertGreater(sample['session_checks'], 0)
            self.assertLessEqual(sample['session_checks'], 346)

        for feed in ('next', 'selected_next', 'selected_continue', 'selected_upcoming',
                     'selected_unwatched', 'dashboard_all', 'dashboard_started', *WINDOW_ROWS):
            for phase in ('first', 'reopen'):
                with self.subTest(feed=feed, phase=phase):
                    check(self.report[feed][phase])
        for name in ('first_page', 'last_page', 'retry', 'offline', 'reselected'):
            with self.subTest(name=name):
                check(self.report[name])

    def test_continue_views_fetch_only_matching_details_and_history(self):
        for feed, rows, total, movies, episodes, shows, transactions, checks in [
                ('continue_mixed', 8, 17, 3, 6, 5, 27, 119),
                ('continue_movies', 2, 6, 3, 0, 0, 16, 53),
                ('continue_episodes', 6, 13, 0, 6, 5, 23, 95)]:
            expected = dict(rows=rows, gets=total, movie_detail_reads=movies,
                            preference_transactions=transactions, session_checks=checks,
                            episode_detail_reads=episodes, movie_history_reads=int(movies > 0),
                            history_reads=shows, pause_reads=1, calendar_reads=0, list_reads=0)
            for phase in ('first', 'reopen', 'retry'):
                with self.subTest(feed=feed, phase=phase):
                    self.assertEqual(self.report[feed][phase], expected)

    def test_continue_outage_is_isolated_to_views_using_the_failed_metadata(self):
        for kind, unaffected in [('movie', 'continue_episodes'), ('episode', 'continue_movies')]:
            for feed in ACCOUNT_CONTINUE:
                with self.subTest(kind=kind, feed=feed):
                    baseline = self.report[feed]['first']
                    sample = self.report[feed][kind + '_offline']
                    if feed == unaffected:
                        self.assertEqual(sample, baseline)
                    else:
                        self.assertEqual(sample['rows'], 0)
                        self.assertGreater(sample[kind + '_detail_reads'], 0)
                        self.assertLessEqual(sample['gets'], baseline['gets'])

    def test_calendar_reads_are_isolated_from_history_and_list_failures(self):
        for feed in CALENDARS:
            with self.subTest(feed=feed):
                samples = self.report[feed]
                first = samples['first']
                self.assertEqual(first, samples['reopen'])
                self.assertEqual(first, samples['retry'])
                for sample in samples.values():
                    for counter in ('movie_history_reads', 'history_reads', 'movie_detail_reads',
                                    'episode_detail_reads', 'pause_reads'):
                        self.assertEqual(sample[counter], 0)
                offline = samples['calendar_offline']
                self.assertEqual(offline['calendar_reads'], 1)
                self.assertEqual(offline['rows'], 0)
                failed_list = samples['list_offline']
                if feed == 'calendar':
                    self.assertEqual(failed_list, first)
                else:
                    self.assertEqual(failed_list['list_reads'], 2)
                    self.assertEqual(failed_list['rows'], 0)
                    self.assertEqual(failed_list['calendar_reads'], 0)

    def check_show_reads(self, feed, first, reopen):
        for phase, rows in [('first', first), ('reopen', reopen)]:
            with self.subTest(feed=feed, phase=phase):
                sample = self.report[feed][phase]
                self.assertEqual(sample['rows'], rows)
                self.assertLessEqual(sample['gets'], 36)
                self.assertEqual(sample['list_reads'], 2)
                self.assertEqual(sample['history_reads'], 10)
                self.assertEqual(sample['pause_reads'], 1)
                for counter in ('calendar_reads', 'movie_history_reads', 'movie_detail_reads',
                                'episode_detail_reads'):
                    self.assertEqual(sample[counter], 0, counter)

    def test_dashboard_filter_reuses_pause_snapshot_and_checks_all_ten_shows(self):
        self.check_show_reads('dashboard_all', 10, 10)
        self.check_show_reads('dashboard_started', 7, 7)

    def test_saved_windows_roll_over_without_extra_reads_at_utc_midnight(self):
        for feed, (first, midnight) in WINDOW_ROWS.items():
            self.check_show_reads(feed, first, midnight)

    def test_direct_pages_keep_full_join_and_exclude_navigation_rows(self):
        self.assertEqual(self.report['selected_next'], self.report['next'])
        for page, count in [('first_page', 20), ('last_page', 10)]:
            with self.subTest(page=page):
                self.assertEqual(self.report[page], dict(self.report['selected_unwatched']['first'], rows=count))

    def test_late_failure_discards_all_rows_and_retry_restores_feed(self):
        self.assertEqual(self.report['offline']['history_reads'], 10)
        self.assertEqual(self.report['offline']['rows'], 0)
        self.assertEqual(self.report['retry'], self.report['next']['first'])

    def test_selection_change_during_staging_blocks_old_view(self):
        self.assertEqual(self.report['stale']['rows'], 0)
        reduced = self.report['reselected']
        self.assertEqual(reduced['list_reads'], 1)
        self.assertEqual(reduced['history_reads'], 7)
        self.assertEqual(reduced['rows'], 7)
        self.assertLess(reduced['gets'], self.report['next']['first']['gets'])

    def test_output_contains_only_known_aggregate_counts(self):
        folders = CALENDARS | WINDOW_ROWS.keys() | {'continue', 'next', 'selected_continue', 'selected_next',
                   'selected_upcoming', 'selected_unwatched', 'dashboard_all', 'dashboard_started'}
        self.assertEqual(set(self.report), folders | ACCOUNT_CONTINUE | {'offline', 'retry', 'stale', 'reselected',
                                                     'first_page', 'last_page'})
        for name, entry in self.report.items():
            if name in folders | ACCOUNT_CONTINUE:
                phases = {'first', 'reopen'}
                if name in ACCOUNT_CONTINUE:
                    phases.update({'movie_offline', 'episode_offline', 'retry'})
                if name in CALENDARS:
                    phases.update({'list_offline', 'calendar_offline', 'retry'})
                self.assertEqual(set(entry), phases)
                samples = entry.values()
            else:
                samples = [entry]
            for sample in samples:
                self.assertEqual(set(sample), {'gets', 'rows', 'list_reads', 'movie_history_reads',
                                               'movie_detail_reads', 'episode_detail_reads',
                                               'preference_transactions', 'session_checks',
                                               'history_reads', 'calendar_reads', 'pause_reads'})
                self.assertTrue(all(type(value) is int and value >= 0 for value in sample.values()))
