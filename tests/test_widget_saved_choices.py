"""Select distinct movies and whole shows from one guarded list response."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_widget_tagged_local as lists
from tools import list_origin
from tools.list_origin import ListOrigin, SavedListChoices, ShowOrigin
from tools.widget_source import WidgetSource
from tools.widget_target import WidgetTarget


class SavedChoiceTests(TestCase):
    def setUp(self):
        case = self.case = lists.TaggedWidgetTests()
        self.addCleanup(case.doCleanups)
        case.setUp()

    def test_ten_choices_in_large_mixed_list_validate_each_canonical_identity_only_once(self):
        rows = []
        for index in range(2000):
            kind, number = ('movie', 'show')[index % 2], index // 2 + 1
            rows.append(dict(kind=kind, trakt_id=number, item_ref=f'{index:064x}',
                             id=f'trakt:{kind}:{number}', playable=False, watched=None))
        guard = Mock(return_value=None)
        view = dict(items=rows, unsupported_count=0, guard=guard)
        with patch.object(list_origin, '_identity', wraps=list_origin._identity) as identify:
            choices = SavedListChoices(self.case.ref, view)
            for index in range(1999, 1989, -1):
                selected = choices.select(index, requested=True)
                self.assertIs(type(selected), ShowOrigin if index % 2 else ListOrigin)
                self.assertEqual(selected._item[1], index // 2 + 1)
            self.assertEqual(identify.call_count, 2000)
        self.assertEqual(guard.call_count, 11)
        self.assertEqual(self.case.calls, [])

    def test_reordered_folder_focus_then_choose_same_numbered_show_without_recording_again(self):
        case = self.case
        tags = case.start()
        case.stop(tags)
        case.items[1]['show']['ids']['trakt'] = 10
        case.items.reverse()
        folder = case.widget.take_folder(case.refresh, requested=True, origins=tags)
        case.refresh.assert_called_once_with(case.ref)
        case.calls.clear()
        with patch.object(list_origin, '_identity', wraps=list_origin._identity) as identify:
            view, focus = folder.display()
            self.assertEqual(focus, 1)
            self.assertEqual([row['kind'] for row in view['items']], ['show', 'movie'])
            self.assertIsNone(folder.select(0, requested=False))
            show = folder.select(0, requested=True)
            movie = folder.select(1, requested=True)
            identify.assert_not_called()
        self.assertIs(type(show), ShowOrigin)
        self.assertEqual(movie.identity, case.movie.identity)
        source = WidgetSource(4, lambda: False, lambda: 4, account='synthetic-a')
        target = WidgetTarget(source, show)
        self.assertEqual((target.kind, target.trakt_id), ('show', 10))
        self.assertEqual(case.choose(show), 'invalid')
        case.local.assert_called_once()
        case.record.assert_called_once()
        self.assertEqual(case.calls, [])
        case.preferences.clear_all()
        self.assertIsNone(target.current())
        self.assertIsNone(folder.select(1, requested=True))

    def test_open_page_keeps_its_page_boundary(self):
        case = self.case
        view = case.reopen().widget_list_page(case.ref, 1)
        selected = SavedListChoices(case.ref, view).select(0, requested=True)
        tags = case.start(selected)
        case.stop(tags)
        self.assertIsNone(case.widget.take_folder(case.refresh, requested=True, origins=tags))
        case.refresh.assert_not_called()
        page = case.widget.take_list_page(case.reopen().widget_list_page, requested=True, origins=tags)
        self.assertIsNone(page.select(1, requested=True))
        self.assertEqual(page.select(0, requested=True).identity, selected.identity)

    def test_changed_neighbour_blocks_reuse_before_another_guard_can_undo_it(self):
        case = self.case
        guard = Mock(wraps=case.view['guard'])
        choices = SavedListChoices(case.ref, dict(case.view, guard=guard))
        case.view['items'][1]['item_ref'] = case.view['items'][0]['item_ref']
        self.assertIsNone(choices.select(0, requested=True))
        guard.assert_called_once()

    def test_nested_choice_and_guard_time_reorder_cannot_bind_a_row(self):
        case = self.case
        nested = []

        def reorder():
            nested.append(choices.select(0, requested=True))
            case.view['items'].reverse()

        guard = Mock(return_value=None)
        choices = SavedListChoices(case.ref, dict(case.view, guard=guard))
        guard.side_effect = reorder
        self.assertIsNone(choices.select(1, requested=True))
        self.assertEqual(nested, [None])

    def test_full_list_initial_validation_rejects_duplicate_even_after_last_visible_row(self):
        case = self.case
        case.view['items'].append(case.view['items'][0].copy())
        with self.assertRaisesRegex(ValueError, 'invalid_saved_list'):
            SavedListChoices(case.ref, case.view)
