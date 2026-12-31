"""Home and Search show fixed source stages without timing viewer decisions."""
from datetime import UTC, datetime
from unittest import TestCase
from unittest.mock import Mock

import test_skin_source_groups as groups
from test_native_series import row
from test_skin_discovery import MEDIA
from test_skin_source import EPISODE, FILE, local

from tools.skin_episodes import SeriesSnapshot


class SourceLoadingTests(TestCase):
    def setUp(self):
        self.flow = groups.SourceGroupTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.source = self.flow.video._source
        self.now = 0
        self.source._menu._clock = lambda: self.now
        self.loading = Mock()

    def request(self, **kwargs):
        options = {'group_prompt': None, 'show_loading': self.loading}
        return self.flow.request(**(options | kwargs))

    def test_home_time_includes_only_group_reads_even_with_one_scoped_retry(self):
        events = []

        def show(message):
            events.append(message)
            self.now += 5_000_000_000

        def reader(name, attempts):
            replies = iter(attempts)

            def read(identity):
                events.append(name)
                elapsed, path = next(replies)
                self.now += elapsed * 1_000_000
                if path is None:
                    return None
                return [local(identity, path)] if path else []

            return read

        self.flow.open()
        self.loading.side_effect = show
        self.flow.prompt.side_effect = [('retry', 0), 0]
        self.flow.check_return(self.request(retry_failed=True, local=reader('local', [(4, FILE)]),
                                            supplied=reader('supplied', [(6, None), (7, MEDIA)]),
                                            cloud=reader('cloud', [(90, '')])))
        self.assertEqual(events, ['Checking local media…', 'local', 'Checking supplied links…', 'supplied',
                                  'Checking RD Cloud…', 'cloud', 'Retrying supplied links…', 'supplied'])
        first, retry = self.flow.prompt.call_args_list
        self.assertEqual(first.args[0].wait, 'First match in 4 ms · Sources checked in 100 ms')
        self.assertEqual(retry.args[0].wait, 'Sources checked in 7 ms · Total including retry: 107 ms')
        self.assertEqual(self.now, 20_107_000_000)
        self.assertEqual((self.source.recorded, self.source.media_recorded), ((), (MEDIA,)))

    def test_search_cancel_before_slow_group_keeps_panel_and_allows_fresh_request(self):
        self.flow.open(402)
        nested = []

        def cancel(message):
            if message == 'Checking supplied links…':
                nested.append((self.flow.tabs.press('back').state, self.request()))
                self.flow.cancelled = True

        self.loading.side_effect = cancel
        self.assertEqual(self.request(), ('cancelled', None))
        self.assertEqual(nested, [('busy', ('busy', None))])
        self.assertEqual([name for name, _ in self.flow.reads], ['local'])
        self.flow.prompt.assert_not_called()
        self.assertIs(self.flow.tabs.active.panel, self.flow.panel)
        self.assertEqual(self.source.recorded, ())
        self.flow.cancelled = False
        self.loading.reset_mock(side_effect=True)
        self.flow.check_return(self.request(scope='local'))
        self.loading.assert_called_once_with('Checking local media…')

    def test_invalid_loading_failure_and_group_back_leave_readers_idle(self):
        self.flow.open()
        self.assertEqual(self.request(show_loading=True), ('invalid', None))
        self.assertEqual(self.request(group_prompt=lambda _: None), ('cancelled', None))
        self.loading.assert_not_called()
        self.loading.side_effect = RuntimeError('private source')
        self.assertEqual(self.request(), ('unavailable', None))
        self.loading.assert_called_once_with('Checking local media…')
        self.assertEqual(self.flow.reads, [])
        self.flow.prompt.assert_not_called()

    def test_unconfigured_groups_do_not_claim_to_be_loading(self):
        self.flow.open()
        self.flow.check_return(self.request(local=None, cloud=None))
        self.loading.assert_called_once_with('Checking supplied links…')
        self.assertEqual(self.source.media_recorded, (MEDIA,))

    def test_earlier_grant_withdrawn_during_second_update_stops_discovery(self):
        self.flow.open()
        grants = []

        def first(title):
            grants.append(local(title, FILE))
            return grants

        def withdraw(message):
            if message == 'Checking supplied links…':
                grants.clear()

        self.loading.side_effect = withdraw
        self.assertEqual(self.request(local=first), ('cancelled', None))
        self.assertEqual(self.loading.call_count, 2)
        self.assertEqual(self.flow.reads, [])
        self.flow.prompt.assert_not_called()
        self.assertEqual(self.source.recorded, ())

    def test_episode_withdrawal_during_loading_prevents_reader_access(self):
        self.flow.open(403)
        view = SeriesSnapshot(*self.flow.owner, datetime(2026, 12, 1, tzinfo=UTC),
                              [row(EPISODE, False, 44)])
        self.assertTrue(self.flow.tabs.active.choose_episode(self.flow.panel, lambda: view, lambda _: 0))
        self.flow.panel = self.flow.tabs.active.panel
        self.loading.side_effect = lambda _: view.series.clear()
        self.assertIsNone(self.request(scope='local')[1])
        self.loading.assert_called_once_with('Checking local media…')
        self.assertEqual(self.flow.reads, [])
        self.flow.prompt.assert_not_called()
