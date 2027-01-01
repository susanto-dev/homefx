"""Move the first guarded Continue return into a folder without a second identity index."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from test_continue_origin_cost import full_feed
from test_native_playback import FIXTURE
from tools import native_origin
from tools.source_handoff import LocalFixture
from tools.widget_local import WidgetLocal
from resources.lib.playback_events import EventResult
from resources.lib.trakt_library import Library
from resources.lib.trakt_preferences import AccountPreferences


class ContinueHandoffTests(TestCase):
    def setUp(self):
        profile = self.enterContext(TemporaryDirectory())
        self.original, self.fresh = full_feed(), full_feed()
        library = Library(self.original, preferences=AccountPreferences(profile))
        self.ref = library.widget_continue_sources()['items'][0]['ref']
        first = library.widget_continue(self.ref)
        self.before = first['guard'] = Mock(wraps=first['guard'])
        origin = native_origin.ContinueOrigin(self.ref, first, 0)
        record = Mock(return_value=None)
        fixture = LocalFixture(record, lambda: FIXTURE, lambda: 12, lambda: 900)
        self.widget = WidgetLocal(1, lambda: False, self.original.cache_key, local_fixture=fixture)
        source = dict(identity=origin.identity, authorized=True, generation=1, fixture=FIXTURE)
        self.assertEqual(self.widget.discover(origin, requested=True, local=lambda _: [source],
                                              picker=lambda *_: 0), 'accepted')
        self.tags = (record.call_args.args[1],)
        for event in ('onAVStarted', 'onPlayBackStopped'):
            self.assertEqual(self.widget.capture(event, origins=self.tags)(), EventResult.ACCEPTED)
        self.fresh.responses['paused',][-1]['paused_at'] = '2019-12-31T23:59:59Z'
        self.view = Library(self.fresh, preferences=AccountPreferences(profile)).widget_continue(self.ref)
        self.after = self.view['guard'] = Mock(wraps=self.view['guard'])
        self.read = Mock(return_value=self.view)
        self.original.calls.clear()
        self.fresh.calls.clear()
        self.before.reset_mock()

    def take(self):
        return self.widget.take_folder(self.read, requested=True, origins=self.tags)

    def test_first_return_to_last_position_indexes_50_pauses_once(self):
        with patch.object(native_origin, '_metadata', wraps=native_origin._metadata) as validate:
            folder = self.take()
            self.assertEqual(validate.call_count, 50)
            self.assertEqual((self.before.call_count, self.after.call_count), (3, 2))
            self.assertEqual(folder.display()[1], 49)
            self.assertIsNone(self.take())
            self.assertEqual(validate.call_count, 50)
        self.read.assert_called_once_with(self.ref)
        self.assertEqual((self.original.calls, self.fresh.calls), ([], []))

    def assert_changed_handoff(self, change):
        adapter = self.widget._menu.local_adapter._adapter
        locate = adapter.return_index

        def changed(*args, **kwargs):
            found = locate(*args, **kwargs)
            change()
            return found

        with patch.object(adapter, 'return_index', changed):
            self.assertIsNone(self.take())
        self.assertIsNone(self.take())
        self.read.assert_called_once_with(self.ref)

    def test_neighbour_reordered_after_lookup_does_not_become_a_new_valid_folder(self):
        def reorder():
            self.view['items'][:2] = reversed(self.view['items'][:2])

        self.assert_changed_handoff(reorder)

    def test_replacing_the_guard_after_lookup_blocks_handoff_even_for_equal_rows(self):
        self.assert_changed_handoff(lambda: self.view.update(guard=lambda: None))

    def test_cleared_view_after_lookup_leaves_no_folder_or_retry(self):
        self.assert_changed_handoff(self.view.clear)
