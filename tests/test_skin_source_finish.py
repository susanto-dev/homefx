"""Finish skipped fixture reads from the same Home or Search source menu."""
from datetime import UTC, datetime
from unittest import TestCase
from unittest.mock import Mock

import test_skin_compact_sources as compact
from test_native_series import row
from test_skin_source import EPISODE, local
from tools.skin_episodes import SeriesSnapshot
from tools.source_discovery import DiscoveryTiming


class FinishSourceTests(TestCase):
    def setUp(self):
        flow = self.flow = compact.CompactSourcesTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.ready = Mock(return_value=0)

    def test_home_finish_reads_each_group_once_and_keeps_first_selectable_time(self):
        flow = self.flow
        flow.case.open()
        loading = []
        flow.case.check_return(flow.request('finish', 3, 9, ready_prompt=self.ready,
                                           show_loading=loading.append, retry_failed=True))
        self.ready.assert_called_once()
        self.assertEqual(flow.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual(loading, ['Checking local media…', 'Checking supplied links…', 'Checking RD Cloud…'])
        self.assertEqual(flow.source.timing, DiscoveryTiming(4_000_000, 4_000_000, 4_000_000, 100_000_000))
        self.assertEqual(flow.now, 15_100_000_000)
        early, combined, last = flow.views
        self.assertEqual((early.finish, early.wait, early.retries), ('Finish checking', 'Sources checked in 4 ms', ()))
        self.assertEqual(early.choices, combined.choices[:2])
        self.assertEqual(combined.wait, 'First match in 4 ms · Sources checked in 100 ms')
        self.assertEqual(combined.notices, ('Could not check RD Cloud',))
        self.assertEqual(combined.retries, ('Retry RD Cloud',))
        self.assertIsNone(combined.finish)
        self.assertIsNone(last.finish)
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), (flow.links[-1]['fixture'],)))

    def test_back_and_reopen_for_same_result_takes_one_extra_read(self):
        flow = self.flow
        flow.case.open()
        self.assertEqual(flow.request(None, ready_prompt=self.ready), ('cancelled', None))
        flow.case.check_return(flow.request(3, 9))
        self.assertEqual(flow.calls, ['local', 'local', 'supplied', 'cloud'])
        self.assertEqual(flow.now, 15_104_000_000)
        self.assertEqual(flow.source.media_recorded, (flow.links[-1]['fixture'],))

    def test_search_finish_preserves_earlier_failure_and_does_not_retry_it(self):
        flow = self.flow
        flow.case.open(402)
        self.assertEqual(flow.request('finish', None, ready_prompt=self.ready, compact=False, retry_failed=True,
                                      local=flow.reader('local', 4, None)), ('cancelled', None))
        self.assertEqual(flow.calls, ['local', 'supplied', 'cloud'])
        early, combined = flow.views
        self.assertEqual(early.finish, 'Finish checking')
        self.assertEqual(early.retries, ('Retry local media',))
        self.assertEqual(combined.retries, ('Retry local media', 'Retry RD Cloud'))
        self.assertEqual(combined.choices, early.choices)
        self.assertEqual(flow.source.timing, DiscoveryTiming(10_000_000, 10_000_000, 10_000_000, 100_000_000))
        self.assertIs(flow.case.tabs.active.panel, flow.case.panel)
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), ()))

    def test_failed_later_read_requires_explicit_retry_and_fresh_source_choice(self):
        flow = self.flow
        flow.case.open(402)
        attempts = iter((None, flow.links[:1]))

        def supplied(title):
            return flow.reader('supplied', 6, next(attempts))(title)

        flow.case.check_return(flow.request('finish', ('retry', 0), 0, ready_prompt=self.ready,
                                           retry_failed=True, supplied=supplied, cloud=None))
        self.assertEqual(flow.calls, ['local', 'supplied', 'supplied'])
        early, combined, retry = flow.views
        self.assertEqual(early.notices, ('Skipped supplied links', 'Could not check RD Cloud'))
        self.assertEqual(combined.retries, ('Retry supplied links',))
        self.assertEqual((retry.choices, retry.finish, retry.retries), (('Supplied link 1',), None, ()))
        self.assertEqual(retry.wait, 'Sources checked in 6 ms · Total including retry: 16 ms')
        self.assertEqual(flow.source.media_recorded, (flow.links[0]['fixture'],))

    def test_cancel_on_resumed_loading_keeps_original_panel_and_blocks_nested_requests(self):
        flow = self.flow
        flow.case.open()
        nested = []

        def cancel(message):
            if message == 'Checking supplied links…':
                nested.append((flow.case.tabs.press('back').state, flow.case.request()))
                flow.case.cancelled = True

        self.assertEqual(flow.request('finish', ready_prompt=self.ready, show_loading=cancel), ('cancelled', None))
        self.assertEqual(nested, [('busy', ('busy', None))])
        self.assertIs(flow.case.tabs.active.panel, flow.case.panel)
        self.assertEqual(flow.calls, ['local'])
        self.assertEqual(len(flow.views), 1)
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), ()))

    def test_finish_is_one_shot_and_cannot_broaden_scoped_or_range_choices(self):
        flow = self.flow
        flow.case.open()
        for replies, options, reads in (
                (('finish', 'finish'), {}, ['local', 'supplied', 'cloud']),
                (('finish',), {'scope': 'local'}, ['local']),
                ((0, 'finish'), {}, ['local'])):
            flow.calls.clear()
            self.assertEqual(flow.request(*replies, ready_prompt=self.ready, **options), ('unavailable', None))
            self.assertIsNone(flow.views[-1].finish)
            self.assertEqual(flow.calls, reads)
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), ()))

    def test_grant_withdrawn_during_later_read_vetoes_combined_menu(self):
        flow = self.flow
        flow.case.open()

        def withdraw(title):
            flow.files[-1]['authorized'] = False
            return flow.reader('supplied', 6, flow.links)(title)

        self.assertEqual(flow.request('finish', ready_prompt=self.ready, supplied=withdraw), ('cancelled', None))
        self.assertEqual(flow.calls, ['local', 'supplied'])
        self.assertEqual(len(flow.views), 1)
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), ()))

    def test_search_episode_changed_during_early_menu_stops_before_next_reader(self):
        flow = self.flow
        flow.case.open(403)
        view = SeriesSnapshot(*flow.case.owner, datetime(2026, 12, 1, tzinfo=UTC), [row(EPISODE, False, 44)])
        self.assertTrue(flow.case.tabs.active.choose_episode(flow.case.panel, lambda: view, lambda _: 0))
        flow.case.panel = flow.case.tabs.active.panel
        flow.files = [local(EPISODE, flow.files[0]['fixture'])]

        def withdraw():
            view.series.clear()
            return 'finish'

        self.assertEqual(flow.request(withdraw, ready_prompt=self.ready), ('cancelled', None))
        self.assertEqual(flow.calls, ['local'])
        self.assertEqual(len(flow.views), 1)
        self.assertEqual(flow.source.recorded, ())
