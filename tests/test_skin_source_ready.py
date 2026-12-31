"""Optional early personal menu on Home and Search. All times are synthetic."""
from datetime import UTC, datetime
from unittest import TestCase
from unittest.mock import Mock

import test_skin_compact_sources as compact
from test_native_series import row
from test_skin_discovery import CLOUD, HOST
from test_skin_source import EPISODE, MOVIE, local
from tools.skin_episodes import SeriesSnapshot


class EarlySourceTests(TestCase):
    def setUp(self):
        flow = self.flow = compact.CompactSourcesTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.ready = Mock(return_value=0)

    def test_home_early_menu_skips_two_slower_groups_then_requires_range_and_file(self):
        flow = self.flow
        flow.case.open()
        loading = Mock()

        def choose_now(labels):
            self.assertEqual(labels, ('Choose available sources', 'Keep checking'))
            flow.now += 5_000_000_000
            return 0

        self.ready.side_effect = choose_now
        flow.case.check_return(flow.request(1, 9, ready_prompt=self.ready, retry_failed=True, show_loading=loading))
        self.ready.assert_called_once()
        self.assertEqual(flow.calls, ['local'])
        loading.assert_called_once_with('Checking local media…')
        self.assertEqual(flow.source.timing.first_selectable_ns, 4_000_000)
        self.assertEqual(flow.now, 15_004_000_000)
        self.assertEqual(flow.source.recorded, (flow.files[-1]['fixture'],))
        for menu in flow.views:
            self.assertEqual(menu.wait, 'Sources checked in 4 ms')
            self.assertEqual(menu.notices, ('Skipped supplied links', 'Skipped RD Cloud'))
            self.assertEqual(menu.retries, ())

    def test_keep_checking_waits_for_all_groups_once_and_allows_a_different_source(self):
        flow = self.flow
        flow.case.open()
        self.ready.return_value = 1
        flow.case.check_return(flow.request(3, 9, ready_prompt=self.ready))
        self.ready.assert_called_once()
        self.assertEqual(flow.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual(flow.source.timing.first_selectable_ns, 100_000_000)
        self.assertEqual(flow.source.media_recorded, (flow.links[-1]['fixture'],))

    def test_search_supplied_match_distinguishes_failed_local_from_unchecked_cloud(self):
        flow = self.flow
        flow.case.open(402)
        flow.links[0] = local(MOVIE, HOST)
        flow.case.check_return(flow.request(1, 8, ready_prompt=self.ready, retry_failed=True,
                                           local=flow.reader('local', 4, None)))
        self.assertEqual(flow.calls, ['local', 'supplied'])
        self.assertEqual(flow.views[0].retries, ('Retry local media',))
        self.assertEqual(flow.views[0].notices, ('Could not check local media', 'Skipped RD Cloud',
                                               'Supplied host links unavailable here (1)'))
        self.assertEqual(flow.source.media_recorded, (flow.links[-1]['fixture'],))

    def test_only_configured_readers_are_reported_as_skipped(self):
        flow = self.flow
        flow.case.open()
        for absent, notices in (
                ('supplied', ('Could not check supplied links', 'Skipped RD Cloud')),
                ('cloud', ('Skipped supplied links', 'Could not check RD Cloud'))):
            self.assertEqual(flow.request(None, ready_prompt=self.ready, retry_failed=True,
                                          **{absent: None}), ('cancelled', None))
            self.assertEqual(flow.views[-1].notices, notices)
            self.assertFalse(flow.views[-1].retries)
        self.assertEqual(flow.calls, ['local', 'local'])

    def test_only_unavailable_links_or_no_later_reader_never_offer_early_choice(self):
        flow = self.flow
        flow.case.open(402)
        links = [local(MOVIE, HOST), local(MOVIE, CLOUD)]
        self.assertEqual(flow.request(None, local=None, supplied=flow.reader('supplied', 6, links),
                                      ready_prompt=self.ready), ('cancelled', None))
        self.assertEqual(flow.calls, ['supplied', 'cloud'])
        self.assertEqual(flow.request(None, supplied=None, cloud=None, ready_prompt=self.ready), ('cancelled', None))
        self.ready.assert_not_called()

    def test_back_or_invalid_reply_cannot_read_more_or_select_then_fresh_request_works(self):
        flow = self.flow
        flow.case.open()
        for answer in (None, -1, False, 2):
            self.ready.return_value = answer
            self.assertEqual(flow.request(ready_prompt=self.ready), ('cancelled', None))
        self.assertEqual(flow.calls, ['local'] * 4)
        self.assertEqual(flow.views, [])
        self.assertEqual(flow.source.recorded, ())
        flow.case.check_return(flow.request(0, 0, scope='local', ready_prompt=self.ready))
        self.assertEqual(self.ready.call_count, 4)

    def test_retry_from_early_menu_reads_only_the_failed_group_and_drops_prior_results(self):
        flow = self.flow
        flow.case.open(402)
        attempts = iter((None, flow.files[:1]))

        def retry(title):
            return flow.reader('local', 4, next(attempts))(title)

        flow.case.check_return(flow.request(('retry', 0), 0, ready_prompt=self.ready,
                                           local=retry, retry_failed=True))
        self.ready.assert_called_once()
        self.assertEqual(flow.calls, ['local', 'supplied', 'local'])
        first, fresh = flow.views
        self.assertEqual(first.retries, ('Retry local media',))
        self.assertEqual((fresh.choices, fresh.notices, fresh.retries), (('Local file 1',), (), ()))
        self.assertEqual(fresh.wait, 'Sources checked in 4 ms · Total including retry: 14 ms')
        self.assertEqual(flow.source.recorded, (flow.files[0]['fixture'],))

    def test_withdrawn_grant_in_early_prompt_blocks_menu_and_later_groups(self):
        flow = self.flow
        flow.case.open()

        def withdraw(_):
            flow.files[-1]['authorized'] = False
            return 0

        self.assertEqual(flow.request(ready_prompt=withdraw), ('cancelled', None))
        self.assertEqual(flow.calls, ['local'])
        self.assertEqual(flow.views, [])
        self.assertEqual(flow.source.recorded, ())

    def test_search_episode_withdrawal_during_continue_stops_before_later_readers(self):
        flow = self.flow
        flow.case.open(403)
        view = SeriesSnapshot(*flow.case.owner, datetime(2026, 12, 1, tzinfo=UTC), [row(EPISODE, False, 44)])
        self.assertTrue(flow.case.tabs.active.choose_episode(flow.case.panel, lambda: view, lambda _: 0))
        flow.case.panel = flow.case.tabs.active.panel

        def withdraw(_):
            view.series.clear()
            return 1

        reader = flow.reader('local', 4, [local(EPISODE, flow.files[0]['fixture'])])
        self.assertEqual(flow.request(ready_prompt=withdraw, local=reader), ('cancelled', None))
        self.assertEqual(flow.calls, ['local'])
        self.assertEqual(flow.views, [])
        self.assertEqual(flow.source.recorded, ())
