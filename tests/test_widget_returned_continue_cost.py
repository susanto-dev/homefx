"""Reuse a full Continue folder's checked order when redrawing and choosing another pause."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from test_continue_origin_cost import full_feed
from tools import native_origin
from tools.widget_local import ReturnedFolder
from resources.lib.trakt_library import Library
from resources.lib.trakt_preferences import AccountPreferences


class ReturnedContinueCostTests(TestCase):
    def setUp(self):
        profile = self.enterContext(TemporaryDirectory())
        self.first, self.second = full_feed(), full_feed()
        library = Library(self.first, preferences=AccountPreferences(profile))
        source = library.widget_continue_sources()['items'][0]['ref']
        original = library.widget_continue(source)
        self.before = original['guard'] = Mock(wraps=original['guard'])
        self.origin = native_origin.ContinueOrigin(source, original, 0)
        self.second.responses['paused',][-1]['paused_at'] = '2019-12-31T23:59:59Z'
        self.view = Library(self.second, preferences=AccountPreferences(profile)).widget_continue(source)
        self.after = self.view['guard'] = Mock(wraps=self.view['guard'])
        self.owner = Mock(return_value=True)
        focus = self.origin.locate(source, self.view, final_check=self.owner)
        self.assertEqual(focus, 49)
        self.folder = ReturnedFolder(self.origin, self.view, focus, self.owner)
        for probe in self.before, self.after, self.owner:
            probe.reset_mock()
        self.first.calls.clear()
        self.second.calls.clear()

    def test_redraw_and_new_selection_keep_both_guards_and_index_only_the_chosen_row(self):
        with patch.object(native_origin, '_metadata', wraps=native_origin._metadata) as validate:
            view, focus = self.folder.display()
            self.assertEqual((len(view['items']), focus), (50, 49))
            self.assertEqual((self.after.call_count, self.before.call_count, self.owner.call_count), (2, 2, 2))
            validate.assert_not_called()
            selected = self.folder.select(0, requested=True)
            self.assertEqual(selected.identity, dict(kind='movie', trakt_id=view['items'][0]['trakt_id']))
            validate.assert_called_once()
        self.assertEqual((self.after.call_count, self.before.call_count, self.owner.call_count), (7, 6, 6))
        self.assertEqual((self.first.calls, self.second.calls), ([], []))

    def test_negative_or_noninteger_focus_cannot_refer_to_an_existing_pause(self):
        for invalid in (-1, 49.0, True, False):
            with self.subTest(index=invalid):
                folder = ReturnedFolder(self.origin, self.view, invalid, self.owner)
                self.assertIsNone(folder.display())
                self.assertIsNone(folder.select(0, requested=True))
        self.owner.assert_not_called()

    def test_sibling_changed_by_either_owner_probe_retires_that_display(self):
        row = self.view['items'][24]
        for step in (1, 2):
            with self.subTest(step=step), patch.dict(row):
                def withdraw():
                    row['playable'] = self.owner.call_count == step
                    return True

                self.owner.reset_mock()
                self.owner.side_effect = withdraw
                self.assertIsNone(self.folder.display())
                self.assertEqual(self.owner.call_count, step)

    def test_sibling_replaced_inside_new_choice_guard_blocks_the_selection(self):
        def replace():
            if self.after.call_count == 3:
                self.view['items'][-2] = dict(self.view['items'][0])

        self.after.side_effect = replace
        self.assertIsNone(self.folder.select(0, requested=True))
        self.assertEqual(self.after.call_count, 3)
        self.assertEqual((self.first.calls, self.second.calls), ([], []))
