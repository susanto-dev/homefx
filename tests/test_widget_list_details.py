"""One fresh guarded movie detail after a tagged recording from a saved list."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_paged_titles as pages
import test_widget_tagged_local as lists
from resources.lib import trakt_views
from resources.lib.trakt_preferences import PreferencesError
from tools.list_origin import ListOrigin
from tools.native_playback import EventResult


class ListDetailReturnTests(TestCase):
    def setUp(self):
        self.case = case = lists.TaggedWidgetTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.widget = case.widget
        self.row = case.view['items'][0]
        self.read = Mock(side_effect=lambda ref, item: case.reopen().widget_details(ref, item))

    def start(self, origin=None, *, deliver=True):
        self.tags = self.case.start(origin)
        self.stop = self.widget.capture('onPlayBackStopped', origins=self.tags)
        if deliver:
            self.assertEqual(self.stop(), EventResult.ACCEPTED)

    def details(self, **options):
        defaults = dict(requested=True, read=self.read, origins=self.tags)
        return self.widget.take_list_details(**dict(defaults, **options))

    def spent(self):
        self.assertIsNone(self.details())
        self.assertIsNone(self.widget.take_focus(self.case.refresh, origins=self.tags))
        self.case.refresh.assert_not_called()
        self.read.assert_called_once_with(self.case.ref, self.row['item_ref'])
        self.case.record.assert_called_once()

    def test_large_reordered_list_validates_every_member_and_projects_only_one_movie(self):
        case = self.case
        case.items = [{'type': 'movie', 'movie': {'ids': {'trakt': n}, 'title': f'Synthetic {n}'}}
                      for n in range(1, 2001)]

        def respond(path):
            if '/items?' in path:
                return pages.PagedTitleTests.paginated(path, case.items)
            return None

        case.intercept = respond
        view = case.reopen().widget_list(case.ref)
        self.row = view['items'][-1]
        self.start(ListOrigin(case.ref, view, 1999))
        case.items.reverse()
        case.items[0]['movie']['title'] = 'Updated movie'
        case.calls.clear()
        library = case.reopen()
        self.read.side_effect = library.widget_details
        preferences = library._preferences
        with (patch.object(trakt_views, '_list_description', wraps=trakt_views._list_description) as describe,
              patch.object(preferences, 'widget_item_refs', wraps=preferences.widget_item_refs) as issue):
            result = self.details()
        self.assertEqual(describe.call_count, 1)
        issue.assert_called_once()
        self.assertEqual(issue.call_args.args[2], [('movie', n) for n in range(2000, 0, -1)])
        self.assertEqual(sum('/items?' in call for call in case.calls), 20)
        self.assertEqual(result['items'], [dict(self.row, title='Updated movie')])
        self.assertFalse(result['items'][0]['playable'])
        self.assertIsNone(result['guard']())
        self.spent()
        case.preferences.clear_all()
        with self.assertRaises(PreferencesError):
            result['guard']()

    def test_only_explicit_matching_delivered_tag_spends_the_return(self):
        self.start(deliver=False)
        self.assertIsNone(self.details())
        self.assertEqual(self.stop(), EventResult.ACCEPTED)
        for tags in ((), (object(),), self.tags * 2):
            self.assertIsNone(self.details(origins=tags))
        self.assertIsNone(self.details(requested=False))
        self.assertIsNone(self.widget.take_continue_details(self.read, requested=True, origins=self.tags))
        self.read.assert_not_called()
        self.assertEqual(self.details()['items'], [self.row])
        self.spent()

    def test_removed_movie_never_returns_same_numbered_show_or_original_view(self):
        self.start()
        self.case.items.pop(0)
        self.case.items[0]['show']['ids']['trakt'] = self.row['trakt_id']
        self.assertIsNone(self.details())
        self.spent()

    def test_page_route_never_uses_unpaged_detail_reader_or_scans_adjacent_pages(self):
        case = self.case
        view = case.reopen().widget_list_page(case.ref, 1)
        self.start(ListOrigin(case.ref, view, 0))
        case.items.reverse()
        self.assertIsNone(self.details())
        self.read.assert_not_called()
        page = Mock(wraps=case.reopen().widget_list_page)
        self.assertEqual(self.widget.take_focus(page, origins=self.tags), 1)
        page.assert_called_once_with(case.ref, 1)

    def test_deselection_before_reopen_discloses_no_private_reference(self):
        self.start()
        self.case.preferences.clear_all()
        self.assertIsNone(self.details())
        self.read.assert_not_called()
        self.assertEqual(self.case.calls, [])

    def test_reentrant_return_and_late_withdrawal_do_not_expose_the_movie(self):
        self.start()
        nested = []

        def withdraw(ref, item):
            view = self.case.reopen().widget_details(ref, item)
            nested.append(self.details())
            nested.append(self.widget.take_focus(self.case.refresh, origins=self.tags))
            self.case.preferences.clear_all()
            return view

        self.read.side_effect = withdraw
        self.assertIsNone(self.details())
        self.assertEqual(nested, [None, None])
        self.spent()

    def test_reader_cannot_substitute_another_movie_with_the_same_reference(self):
        self.start()

        def substitute(ref, item):
            view = self.case.reopen().widget_details(ref, item)
            view['items'][0].update(trakt_id=91, id='trakt:movie:91')
            return view

        self.read.side_effect = substitute
        self.assertIsNone(self.details())
        self.spent()
