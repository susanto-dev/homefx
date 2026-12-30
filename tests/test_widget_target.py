"""One dialog at a time across Video playback and account action rehearsals."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from widget_fixtures import WidgetDirectoryFixture
from tools.list_origin import ListOrigin
from tools.widget_history import WidgetHistory
from tools.widget_lists import WidgetLists
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget


class WidgetTargetTests(WidgetDirectoryFixture, TestCase):
    def setUp(self):
        super().setUp()
        ref = self.library.widget_sources()['items'][0]['ref']
        self.origin = ListOrigin(ref, self.library.widget_list(ref), 0)
        self.generation = 4
        self.source = WidgetSource(4, lambda: self.abort, lambda: self.generation, account='fixture')
        self.target = WidgetTarget(self.source, self.origin)

    def test_switch_in_the_last_view_check_retires_target_even_if_account_returns(self):
        guard = self.origin._guard

        def switch():
            guard()
            self.generation += 1

        self.origin._guard = switch
        callback = Mock()
        with self.assertRaises(ValueError):
            self.target.guard(callback)()
        self.generation = 4
        self.origin._guard = guard
        self.assertIsNone(self.target.current())
        callback.assert_not_called()
        self.assertEqual(WidgetTarget(self.source, self.origin).current(), ('fixture', 4))

    def test_replaced_cancellation_probe_vetoes_private_callback(self):
        self.check_replaced_probe('_cancelled', True)

    def test_replaced_generation_probe_vetoes_private_callback(self):
        self.check_replaced_probe('_current', 5)

    def check_replaced_probe(self, field, value):
        guard = self.origin._guard
        callback = Mock()

        def replace():
            if probe.call_count == 2:
                setattr(self.source, field, lambda: value)
            return guard()

        self.origin._guard = probe = Mock(side_effect=replace)
        with self.assertRaisesRegex(ValueError, '^stale$'):
            self.target.guard(callback)()
        callback.assert_not_called()

    def test_last_view_poll_can_cancel_before_disclosure(self):
        guard = self.origin._guard
        entered = []
        callback = self.target.guard(lambda: entered.append(probe.call_count))

        def cancel():
            guard()
            if entered and probe.call_count == entered[0]:
                self.abort = True

        self.origin._guard = probe = Mock(side_effect=cancel)
        callback()
        probe.reset_mock()
        with self.assertRaisesRegex(ValueError, '^stale$'):
            callback()
        self.assertEqual(len(entered), 1)

    def test_last_view_poll_cannot_transfer_a_target_to_a_matching_menu(self):
        replacement = WidgetSource(4, lambda: False, lambda: 4, account='fixture')
        original = self.source._menu
        guard = self.origin._guard

        def swap():
            guard()
            self.source._menu = replacement._menu

        self.origin._guard = swap
        self.assertIsNone(self.target.current())
        self.source._menu = original
        self.origin._guard = guard
        self.assertIsNone(self.target.current())

    def test_source_picker_blocks_both_private_journals_without_disk_or_reader_access(self):
        with TemporaryDirectory() as folder:
            callback = Mock()
            history = WidgetHistory(folder, self.target, sole_reporter=lambda: True, read=callback, record=callback)
            lists = WidgetLists(folder, WidgetTarget(self.source, self.origin), read_lists=callback,
                                read_membership=callback, record=callback)
            nested = []

            def pick(*_):
                nested.extend((history.check(), lists.check()))
                return -1

            choice = dict(identity=self.origin.identity, authorized=True, generation=4,
                          fixture='/homefx-rehearsal/one.mkv')
            self.source.discover(self.origin, requested=True, scope='local', local=lambda _: [choice],
                                 supplied=None, cloud=None, picker=pick)
            self.assertEqual(nested, ['busy', 'busy'])
            self.assertEqual(list(Path(folder).iterdir()), [])
            callback.assert_not_called()
            self.assertFalse(self.source.recorded)
