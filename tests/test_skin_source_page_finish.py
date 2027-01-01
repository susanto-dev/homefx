"""Keep a compact personal source pass while finishing the skipped groups."""
from unittest import TestCase
from unittest.mock import Mock

import test_skin_compact_sources as compact


class SourcePageFinishTests(TestCase):
    def setUp(self):
        flow = self.flow = compact.CompactSourcesTests()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        self.ready = Mock(return_value=0)

    def request(self, *answers, **options):
        return self.flow.request(*answers, finish_on_page=True, ready_prompt=self.ready, **options)

    def test_home_finish_on_page_skips_rereading_local_for_the_last_supplied_link(self):
        flow = self.flow
        flow.case.open()
        self.assertEqual(flow.request(0, None, ready_prompt=self.ready), ('cancelled', None))
        self.assertIsNone(flow.views[-1].finish)
        flow.case.check_return(flow.request(3, 9))
        self.assertEqual(flow.calls, ['local', 'local', 'supplied', 'cloud'])
        self.assertEqual(flow.now, 20_104_000_000)

        flow.case.panel = flow.case.tabs.press('select').panel
        flow.now = 0
        flow.calls.clear()
        flow.views.clear()
        self.ready.reset_mock()
        flow.case.check_return(self.request(0, 'finish', 3, 9))
        self.ready.assert_called_once()
        self.assertEqual(flow.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual(flow.now, 20_100_000_000)
        self.assertEqual([menu.finish for menu in flow.views], ['Finish checking'] * 2 + [None, None])
        self.assertEqual(flow.source.media_recorded, (flow.links[-1]['fixture'],) * 2)

    def test_search_corrected_page_preserves_failed_local_result_and_needs_a_new_choice(self):
        flow = self.flow
        flow.case.open(402)
        result = self.request(0, ('range', 0), 'finish', None, retry_failed=True,
                              local=flow.reader('local', 4, None))
        self.assertEqual(result, ('cancelled', None))
        self.assertEqual(flow.calls, ['local', 'supplied', 'cloud'])
        root, first, corrected, combined = flow.views
        self.assertEqual(root.retries, ('Retry local media',))
        self.assertEqual((first.retries, corrected.retries), ((), ()))
        self.assertEqual(corrected.finish, 'Finish checking')
        self.assertIsNone(combined.finish)
        self.assertEqual(combined.retries, ('Retry local media', 'Retry RD Cloud'))
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), ()))

    def test_withdrawal_on_page_vetoes_finish_before_remaining_readers(self):
        flow = self.flow
        flow.case.open()

        def withdraw():
            flow.files[-1]['authorized'] = False
            return 'finish'

        self.assertEqual(self.request(0, withdraw), ('cancelled', None))
        self.assertEqual(flow.calls, ['local'])
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), ()))

    def test_back_scope_and_second_finish_never_broaden_the_pass(self):
        flow = self.flow
        flow.case.open()
        for answers, options, status, calls in (
                ((0, None), {}, 'cancelled', ['local']),
                ((0, 'finish'), dict(scope='local'), 'unavailable', ['local']),
                ((0, 'finish', 0, 'finish'), {}, 'unavailable', ['local', 'supplied', 'cloud'])):
            with self.subTest(answers=answers):
                flow.calls.clear()
                self.assertEqual(self.request(*answers, **options), (status, None))
                self.assertEqual(flow.calls, calls)
        self.assertEqual((flow.source.recorded, flow.source.media_recorded), ((), ()))

    def test_invalid_options_stop_before_readers(self):
        flow = self.flow
        flow.case.open()
        for options in (dict(finish_on_page=1, ready_prompt=self.ready), dict(finish_on_page=True),
                        dict(finish_on_page=True, compact=False, ready_prompt=self.ready)):
            self.assertEqual(flow.request(**options), ('invalid', None))
        self.assertEqual(flow.calls, [])
