"""Resume the same movie from one refreshed, bounded directory after a stop."""
from unittest import TestCase
from unittest.mock import Mock

import test_paged_titles as pages
import test_widget_tagged_restart as restart
from tools.list_origin import ListOrigin


class ReturnedPageTests(TestCase):
    def setUp(self):
        self.case = case = restart.TaggedRestartTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.read = Mock(side_effect=lambda ref, page: case.reopen().widget_list_page(ref, page))
        self.refresh = Mock()

    def open(self, total=41):
        case = self.case
        case.items = [{'type': 'movie', 'movie': {'ids': {'trakt': n}, 'title': f'Synthetic {n}'}}
                      for n in range(1, total + 1)]

        def respond(path):
            if '/items?' in path:
                return pages.PagedTitleTests.paginated(path, case.items)
            return None

        case.intercept = respond
        self.page = (total + 19) // 20
        view = case.reopen().widget_list_page(case.ref, self.page)
        self.origin = ListOrigin(case.ref, view, len(view['items']) - 1)
        self.first = restart.Recording(case, self.origin)
        case.write(self.first)
        case.calls.clear()

    def reopen(self, **options):
        defaults = dict(requested=True, read=self.read, origins=self.first.tags)
        return self.first.widget.take_list_page(**dict(defaults, **options))

    def spent(self):
        self.assertIsNone(self.reopen())
        self.assertIsNone(self.first.widget.take_focus(self.refresh, origins=self.first.tags))
        self.refresh.assert_not_called()
        self.read.assert_called_once_with(self.case.ref, self.page)

    def test_resume_from_refreshed_last_page_after_reorder_without_another_library_lookup(self):
        self.open(total=2000)
        self.case.items[-20:] = reversed(self.case.items[-20:])
        page = self.reopen()
        self.spent()
        view, index = page.display()
        self.assertEqual((view['page'], view['total_items'], len(view['items']), index), (100, 2000, 20, 0))
        self.assertEqual(view['items'][index]['trakt_id'], 2000)
        self.assertTrue(all(row['playable'] is False for row in view['items']))
        self.assertEqual(sum('/items?' in path for path in self.case.calls), 20)
        self.case.calls.clear()
        self.assertIsNone(page.select(index, requested=False))
        self.assertIsNone(page.select(False, requested=True))
        self.assertIsNone(page.select(19, requested=True))
        self.first.record.assert_called_once()
        selected = page.select(index, requested=True)
        self.assertEqual(selected.identity, self.origin.identity)
        self.assertEqual(selected._page, 100)
        second = restart.Recording(self.case, selected)
        self.assertEqual(second.decide(), ('resume', 75))
        self.assertTrue(second.land())
        self.case.write(second, at=restart.NOW, position=120)
        self.assertEqual(self.case.calls, [])
        self.assertEqual(second.restart.read(restart.ACCOUNT, 4, selected.identity,
                                             restart.FILE, 'cut').position, 120)
        self.case.items[-20:] = reversed(self.case.items[-20:])
        self.assertEqual(second.widget.take_focus(self.read, origins=second.tags), 19)
        self.assertEqual(self.read.call_count, 2)

    def test_moved_to_previous_page_never_follows_or_returns_a_neighbour(self):
        self.open()
        self.case.items.reverse()
        self.assertIsNone(self.reopen())
        self.spent()

    def test_lost_selection_after_display_blocks_both_reopen_and_source_binding(self):
        self.open()
        page = self.reopen()
        view, index = page.display()
        self.assertEqual((view['page'], index), (3, 0))
        self.case.preferences.clear_all()
        self.assertIsNone(page.select(index, requested=True))
        self.assertIsNone(page.display())
        self.spent()

    def test_stale_display_index_cannot_select_the_new_occupant(self):
        self.open(total=42)
        page = self.reopen()
        view, index = page.display()
        view['items'].reverse()
        self.assertIsNone(page.select(index, requested=True))
        self.assertIsNone(page.display())
        self.spent()

    def test_cancel_or_foreign_tag_leaves_original_focus_route_available(self):
        self.open()
        self.assertIsNone(self.reopen(requested=False))
        self.assertIsNone(self.reopen(origins=(object(),)))
        self.assertEqual(self.case.calls, [])
        self.assertEqual(self.first.widget.take_focus(self.read, origins=self.first.tags), 0)
        self.spent()

    def test_wrong_page_result_cannot_return_the_same_movie_from_another_route(self):
        self.open()
        self.case.items.reverse()
        self.read.side_effect = lambda ref, _: self.case.reopen().widget_list_page(ref, 1)
        self.assertIsNone(self.reopen())
        self.spent()

    def test_full_list_never_enters_page_shortcut(self):
        self.first = self.case.reopen_movie()
        self.case.write(self.first)
        self.assertIsNone(self.reopen())
        self.read.assert_not_called()
        self.assertEqual(self.first.widget.take_focus(self.case.reopen().widget_list, origins=self.first.tags), 0)
