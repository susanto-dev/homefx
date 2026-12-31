"""Guard a saved list movie across synthetic Development Video refreshes."""
import unittest
from unittest.mock import Mock, patch

from widget_fixtures import WidgetDirectoryFixture
from resources.lib.trakt_auth import TokenSet
from tools.list_origin import ListOrigin, ShowOrigin, _identity
from tools.native_origin import _reference


class ListOriginTests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.view = self.library.widget_list(self.ref)

    def test_owner_check_cannot_reenter_or_mask_a_deselected_library_row(self):
        origin = ListOrigin(self.ref, self.view, 0)
        self.calls.clear()
        nested = []

        def withdraw():
            nested.append(origin.valid())
            self.preferences.save('synthetic-a', [])
            return True

        self.assertFalse(origin.valid(final_check=withdraw))
        self.assertEqual(nested, [False])
        self.assertFalse(origin.valid())
        self.assertEqual(self.calls, [])

    def test_renamed_movie_reordered_with_same_numbered_show(self):
        original = ListOrigin(self.ref, self.view, 0)
        original.identity.clear()
        self.assertEqual(original.identity, dict(kind='movie', trakt_id=10))
        self.assertNotIn(self.ref, repr(original))
        self.items[0]['movie']['title'] = 'Updated'
        self.items[1]['show']['ids']['trakt'] = 10
        self.items.reverse()
        refreshed = self.reopen().widget_list(self.ref)
        self.calls.clear()
        self.assertEqual(original.locate(self.ref, refreshed, final_check=lambda: True), 1)
        self.assertFalse(self.calls)
        self.items.pop()
        self.assertIsNone(original.locate(self.ref, self.reopen().widget_list(self.ref)))

    def test_full_row_validates_canonical_ids_and_references_once_without_skipping_access_checks(self):
        items = [dict(kind='movie', trakt_id=i, id=f'trakt:movie:{i}', playable=False,
                      watched=None, item_ref=f'{i:064x}') for i in range(1, 10001)]
        guard = Mock(return_value=None)
        owner = Mock(return_value=True)
        view = dict(items=items, unsupported_count=0, guard=guard)
        original = ListOrigin(self.ref, view, len(items) - 1)
        items.reverse()
        guard.reset_mock()
        references = titles = 0

        def validate(ref):
            nonlocal references
            references += 1
            return _reference(ref)

        def identify(item):
            nonlocal titles
            titles += 1
            return _identity(item)

        with patch('tools.list_origin._reference', validate), patch('tools.list_origin._identity', identify):
            self.assertEqual(original.locate(self.ref, view, final_check=owner), 0)
        self.assertEqual((references, titles), (len(items), len(items)))
        self.assertEqual(guard.call_count, 5)  # Two pairs plus the local library veto.
        self.assertEqual(owner.call_count, 2)

    def test_withdrawal_during_last_owner_probe_vetoes_return_without_another_read(self):
        origin = ListOrigin(self.ref, self.view, 0)
        fresh = self.reopen().widget_list(self.ref)
        self.calls.clear()

        def confirm():
            if check.call_count == 2:
                self.preferences.save('synthetic-a', [])
            return True

        check = Mock(side_effect=confirm)
        self.assertIsNone(origin.locate(self.ref, fresh, final_check=check))
        self.assertEqual(check.call_count, 2)
        self.assertFalse(origin.valid())
        self.assertEqual(self.calls, [])

    def test_last_owner_probe_cannot_change_an_unselected_card_or_page(self):
        view = self.reopen().widget_list_page(self.ref, 1)
        original = ShowOrigin(self.ref, view, 1)

        class Alias(str):
            pass

        for change in (dict(playable=0), dict(watched=False), dict(trakt_id=10.0),
                       dict(item_ref=Alias(view['items'][0]['item_ref'])), dict(id='trakt:movie:11'),
                       dict(id=Alias(view['items'][0]['id'])), dict(kind=Alias('movie')),
                       dict(item_ref=view['items'][1]['item_ref'])):
            with self.subTest(change=change):
                fresh = dict(view, items=[item.copy() for item in view['items']])

                def check():
                    if owner.call_count == 2:
                        fresh['items'][0].update(change)
                    return True

                owner = Mock(side_effect=check)
                self.assertIsNone(original.locate(self.ref, fresh, final_check=owner))
        fresh = dict(view, items=view['items'].copy())

        def trim():
            fresh['items'].pop()
            fresh['total_items'] = 1

        fresh['guard'] = trim
        self.assertIsNone(ListOrigin(self.ref, view, 0).locate(self.ref, fresh))

    def test_replacement_rows_require_exact_ids_even_when_the_numbers_match(self):
        movie, show = self.view['items']
        pair = [dict(movie, trakt_id=1, id='trakt:movie:1'), dict(show, trakt_id=1, id='trakt:show:1')]
        view = dict(self.view, items=pair)
        original = ShowOrigin(self.ref, view, 1)
        for number, expected in ((1, 1), (True, None), (1.0, None)):
            with self.subTest(number=number):
                fresh = dict(view)

                def replace():
                    fresh['items'] = [dict(pair[0], trakt_id=number), dict(pair[1], title='Renamed')]

                fresh['guard'] = replace
                self.assertEqual(original.locate(self.ref, fresh, final_check=lambda: True), expected)
        duplicate = dict(pair[0], item_ref='c' * 64)
        self.assertIsNone(original.locate(self.ref, dict(view, items=pair + [duplicate])))

    def test_only_original_page_even_when_movie_moves(self):
        self.items.extend({'type': 'movie', 'movie': {'ids': {'trakt': i}, 'title': str(i)}}
                          for i in range(100, 119))
        first = self.reopen().widget_list_page(self.ref, 1)
        original = ListOrigin(self.ref, first, 0)
        self.assertEqual(original.locate(self.ref, self.reopen().widget_list_page(self.ref, 1)), 0)
        self.assertIsNone(original.locate(self.ref, self.reopen().widget_list(self.ref)))
        self.assertIsNone(ListOrigin(self.ref, self.view, 0).locate(self.ref, first))
        self.items.reverse()
        for page in (1, 2):
            self.assertIsNone(original.locate(self.ref, self.reopen().widget_list_page(self.ref, page)))

    def test_profile_switch_rejects_original_even_with_unchanged_rows(self):
        original = ListOrigin(self.ref, self.view, 0)
        self.store.install(TokenSet('synthetic-b', 'synthetic-refresh', 10000))
        replacement = self.reopen()
        replacement.select_lists(['trakt-list:1'])
        ref = replacement.widget_sources()['items'][0]['ref']
        self.assertNotEqual(ref, self.ref)
        self.assertIsNone(original.locate(ref, replacement.widget_list(ref)))
        self.assertFalse(original.valid())
        self.assertIsNone(original.locate(self.ref, self.view))

    def test_deselection_during_owner_probe_revokes_focus(self):
        original = ListOrigin(self.ref, self.view, 0)
        fresh = self.reopen().widget_list(self.ref)

        def deselect():
            self.reopen().select_lists([])
            return True

        self.assertIsNone(original.locate(self.ref, fresh, final_check=deselect))
        self.assertFalse(original.valid())

    def test_no_show_playback_or_ambiguous_or_filtered_views(self):
        movie, show = self.view['items']
        for index in (1, -1, False, 2):
            with self.assertRaisesRegex(ValueError, '^invalid_list_origin$'):
                ListOrigin(self.ref, self.view, index)
        original = ListOrigin(self.ref, self.view, 0)
        self.assertIsNone(original.locate('e' * 64, self.view))
        self.assertIsNone(original.locate(self.ref, dict(self.view, items=[dict(movie, item_ref='c' * 64)])))
        for items in ([movie, dict(show, item_ref=movie['item_ref'])],
                      [movie, dict(movie, item_ref='d' * 64)], [dict(movie, playable=0)],
                      [dict(movie, watched=False)], [dict(movie, id='trakt:movie:11')],
                      [dict(movie, trakt_id=True)], [dict(movie, item_ref='x' * 64)]):
            view = dict(self.view, items=items)
            with self.assertRaisesRegex(ValueError, '^invalid_list_origin$'):
                ListOrigin(self.ref, view, 0)
            self.assertIsNone(original.locate(self.ref, view))

    def test_reentry_fails_closed_without_changing_the_outer_choice(self):
        original = ListOrigin(self.ref, self.view, 0)
        nested = []

        def guard():
            nested.append((original.valid(), original.locate(self.ref, self.view)))

        fresh = dict(self.view, guard=guard)
        self.assertEqual(original.locate(self.ref, fresh), 0)
        self.assertEqual(nested, [(False, None)])

    def test_no_position_after_guard_or_final_check_changes(self):
        original = ListOrigin(self.ref, self.view, 0)
        fresh = dict(self.view, guard=Mock(side_effect=ValueError('private')))
        self.assertIsNone(original.locate(self.ref, fresh))
        self.assertIsNone(original.locate(self.ref, self.view, final_check=lambda: 1))
        for check in (Mock(side_effect=[True, False]), Mock(side_effect=RuntimeError('private'))):
            self.assertIsNone(original.locate(self.ref, self.view, final_check=check))

        def reorder():
            self.view['items'].reverse()
            return True

        self.assertIsNone(original.locate(self.ref, self.view, final_check=reorder))

    def test_inconsistent_paging_and_mutation_during_initial_guard(self):
        view = self.reopen().widget_list_page(self.ref, 1)
        for change in (dict(page=True), dict(page_count=2), dict(page_size=10), dict(total_items=1)):
            with self.assertRaisesRegex(ValueError, '^invalid_list_origin$'):
                ListOrigin(self.ref, dict(view, **change), 0)
        view['guard'] = view['items'].reverse
        with self.assertRaisesRegex(ValueError, '^invalid_list_origin$'):
            ListOrigin(self.ref, view, 0)
