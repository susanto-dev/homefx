"""Bounded display pages preserve complete read validation and opaque references."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from widget_fixtures import WidgetDirectoryFixture
from resources.lib.trakt_auth import AuthError, TokenSet
from resources.lib.trakt_client import ApiError, Response
from resources.lib import trakt_client, trakt_views
from resources.lib.trakt_library import MemoryCache


class PagedTitleTests(WidgetDirectoryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.items = [{'type': 'movie', 'movie': {'ids': {'trakt': ident},
                      'title': 'Synthetic ' + str(ident), 'released': '2020-01-01'}}
                      for ident in range(1, 102)]
        self.results = [{'ids': {'trakt': ident}, 'title': 'Result ' + str(ident)}
                        for ident in range(400, 299, -1)]
        self.watched = []
        self.intercept = self.response
        self.library = self.reopen()
        self.ref = self.library.widget_sources()['items'][0]['ref']
        self.calls.clear()

    @staticmethod
    def paginated(path, rows):
        params = parse_qs(urlsplit(path).query)
        page, size = int(params['page'][0]), int(params['limit'][0])
        return Response(200, headers={'x-pagination-page': str(page),
            'x-pagination-page-count': str((len(rows) + size - 1) // size)},
            body=rows[(page - 1) * size:page * size])

    def response(self, path):
        if '/lists/' in path and '/items?' in path:
            return self.paginated(path, self.items)
        if path.startswith('/search/'):
            kind = urlsplit(path).path.rsplit('/', 1)[1]
            return self.paginated(path, [{'type': kind, kind: row} for row in self.results])
        if '/related?' in path:
            return self.paginated(path, self.results)
        if path == '/users/me/watched/movies':
            return Response(200, body=[{'plays': 1, 'movie': {'ids': {'trakt': ident}}}
                                       for ident in self.watched])
        if path.startswith('/sync/playback?'):
            return self.paginated(path, [])
        return None

    def test_all_pages_preserve_full_list_order_and_detail_identity(self):
        full = self.library.widget_list(self.ref)
        pages = [self.library.widget_list_page(self.ref, number) for number in range(1, 7)]
        self.assertEqual([len(result['items']) for result in pages], [20, 20, 20, 20, 20, 1])
        self.assertEqual([row for result in pages for row in result['items']], full['items'])
        self.assertTrue(all(result['page_count'] == 6 and result['total_items'] == 101
                            and result['page_size'] == 20 for result in pages))
        self.assertEqual([result['page'] for result in pages], list(range(1, 7)))
        row = pages[2]['items'][0]
        self.assertEqual(self.library.widget_details(self.ref, row['item_ref'])['items'], [row])
        self.assertEqual(len(self.library.widget_list(self.ref)['items']), 101)

    def test_detail_matches_all_identities_but_projects_only_the_saved_title_and_result(self):
        self.items[:0] = [{'type': 'person', 'person': {'ids': {'trakt': 101}}},
                          {'type': 'show', 'show': {'ids': {'trakt': 101}, 'title': 'Shared'}}]
        saved = self.library.widget_list(self.ref)['items'][-1]
        source = saved['item_ref']
        result = self.library.widget_discovery_page(self.ref, source, 'search', 6)['items'][-1]
        self.calls.clear()
        prefs = self.library._preferences
        with (patch.object(trakt_views, '_list_description', wraps=trakt_views._list_description) as project,
              patch.object(trakt_client, '_validate_title', wraps=trakt_client._validate_title) as validate,
              patch.object(prefs, 'widget_item_refs', wraps=prefs.widget_item_refs) as issue,
              patch.object(prefs, 'widget_discovery_refs', wraps=prefs.widget_discovery_refs) as discover):
            self.assertEqual(self.library.widget_details(self.ref, source)['items'], [saved])
            detail = self.library.widget_discovery_details(self.ref, source, 'search', result['result_ref'])
            self.assertEqual(detail['items'], [result])
        self.assertEqual(project.call_count, 2)
        self.assertEqual([call.args[0]['ids']['trakt'] for call in validate.call_args_list
                          if call.kwargs['project']], [300])
        members = [('show', 101)] + [('movie', i) for i in range(1, 102)]
        self.assertEqual([call.args[2] for call in issue.call_args_list], [members, members])
        self.assertEqual(discover.call_args.args[4], [('movie', i) for i in range(400, 299, -1)])
        self.assertEqual(self.calls, [])

    def test_ambiguous_source_or_result_never_opens_the_first_match(self):
        source = self.library.widget_list_page(self.ref, 1)['items'][0]['item_ref']
        result = self.library.widget_discovery_page(self.ref, source, 'related', 1)['items'][0]['result_ref']
        for name, target in [('widget_item_refs', source), ('widget_discovery_refs', result)]:
            with self.subTest(name=name), patch.object(self.library._preferences, name,
                                                       return_value=[target] * 101):
                with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                    self.library.widget_discovery_details(self.ref, source, 'related', result)

    def test_exact_boundary_empty_first_and_unavailable_later_page(self):
        for size, count in [(0, 1), (20, 1), (21, 2), (40, 2)]:
            with self.subTest(size=size):
                self.items = self.items[:size] if size == 0 else [
                    {'type': 'movie', 'movie': {'ids': {'trakt': ident}, 'title': 'Synthetic'}}
                    for ident in range(1, size + 1)]
                self.library = self.reopen()
                result = self.library.widget_list_page(self.ref, count)
                self.assertEqual(result['page_count'], count)
                self.assertEqual(result['total_items'], size)
                self.assertEqual(len(result['items']), size - (count - 1) * 20)
                with self.assertRaisesRegex(ApiError, '^Trakt request failed: page_unavailable$'):
                    self.library.widget_list_page(self.ref, count + 1)
                self.assertIsNone(self.library._generation)

    def test_invalid_pages_fail_before_any_account_or_source_reads(self):
        for page in (None, True, False, 0, -1, 501, 1.0, '1', [], {}):
            with self.subTest(page_type=type(page).__name__):
                with self.assertRaisesRegex(ApiError, '^Trakt request failed: invalid_page$'):
                    self.library.widget_list_page(self.ref, page)
                with self.assertRaisesRegex(ApiError, '^Trakt request failed: invalid_page$'):
                    self.library.widget_discovery_page(self.ref, 'a' * 64, 'search', page)
        self.assertEqual(self.calls, [])

    def test_page_capacity_rejects_oversized_complete_payload(self):
        rows = [{'kind': 'movie', 'trakt_id': n} for n in range(1, 10001)]
        result = {'items': rows, 'unsupported_count': 0}
        with patch.object(trakt_views, 'browse_list', return_value=result):
            page = self.library.widget_list_page(self.ref, 500)
            self.assertEqual([row['trakt_id'] for row in page['items']], list(range(9981, 10001)))
            self.assertEqual((page['page_count'], page['total_items']), (500, 10000))
            rows.append({'kind': 'movie', 'trakt_id': 10001})
            with self.assertRaisesRegex(ApiError, '^Trakt request failed: result_limit$'):
                self.library.widget_list_page(self.ref, 1)

    def test_only_visible_identities_receive_links_after_complete_reads(self):
        prefs = self.library._preferences
        with patch.object(prefs, 'widget_item_refs', wraps=prefs.widget_item_refs) as issue:
            last = self.library.widget_list_page(self.ref, 6)
            self.assertEqual(issue.call_args.args[2], [('movie', 101)])
            self.assertEqual(last['total_items'], 101)
        with patch.object(prefs, 'widget_discovery_refs', wraps=prefs.widget_discovery_refs) as issue:
            found = self.library.widget_discovery_page(self.ref, last['items'][0]['item_ref'], 'related', 2)
            self.assertEqual(issue.call_args.args[4], [('movie', n) for n in range(380, 360, -1)])
            self.assertEqual(found['total_items'], 101)

    def test_last_list_page_counts_only_titles_and_projects_only_its_visible_rows(self):
        self.items = [{'type': 'movie', 'movie': {'ids': {'trakt': ident}, 'title': f'Movie {ident}',
                       'released': '2025-01-01'}} for ident in range(1, 2001)]
        self.items[0] = {'type': 'person', 'person': {'ids': {'trakt': 1}}}
        self.items[-2] = {'type': 'episode', 'episode': {'ids': {'trakt': 2}}}
        with patch.object(trakt_views, '_stamp', wraps=trakt_views._stamp) as parse_date:
            result = self.library.widget_list_page(self.ref, 100)
            self.assertEqual(parse_date.call_count, 18)
        self.assertEqual(sum('/items?' in path for path in self.calls), 20)
        self.assertEqual((result['total_items'], result['page_count'], result['unsupported_count']),
                         (1998, 100, 2))
        self.assertEqual([row['trakt_id'] for row in result['items']], [*range(1982, 1999), 2000])
        self.items[-1] = self.items[1]
        with self.assertRaisesRegex(ApiError, 'invalid_metadata'):
            self.reopen().widget_list_page(self.ref, 1)

    def test_search_and_related_validate_all_titles_but_only_build_visible_rows(self):
        source = self.library.widget_list_page(self.ref, 1)['items'][0]
        for mode in ('search', 'related'):
            with self.subTest(mode=mode), patch.object(
                    trakt_client, '_validate_title', wraps=trakt_client._validate_title) as validate:
                page = self.library.widget_discovery_page(self.ref, source['item_ref'], mode, 2)
                projected = [call.args[0]['ids']['trakt'] for call in validate.call_args_list
                             if call.kwargs['project']]
                self.assertEqual(projected, list(range(380, 360, -1)))
                self.assertEqual((page['page_count'], page['total_items']), (6, 101))

    def test_duplicate_outside_visible_discovery_page_rejects_entire_response(self):
        source = self.library.widget_list_page(self.ref, 1)['items'][0]
        self.results[-1] = self.results[0]
        with self.assertRaises(ApiError):
            self.library.widget_discovery_page(self.ref, source['item_ref'], 'related', 1)
        self.assertIsNone(self.library._generation)

    def test_filtering_and_unsupported_counts_apply_before_display_paging(self):
        self.watched = list(range(1, 61))
        result = self.library.widget_list_page(self.ref, 2, movie_filter='unwatched')
        full = self.library.widget_list(self.ref, movie_filter='unwatched')
        self.assertEqual(result['items'], full['items'][20:40])
        self.assertEqual((result['total_items'], result['page_count']), (41, 3))
        self.assertTrue(all(row['watched'] is False for row in result['items']))
        self.items.append({'type': 'person', 'person': {'ids': {'trakt': 900}}})
        self.library = self.reopen()
        result = self.library.widget_list_page(self.ref, 6)
        self.assertEqual((len(result['items']), result['total_items'], result['unsupported_count']), (1, 101, 1))

    def test_single_list_movie_display_waits_for_progress_paging_and_current_membership(self):
        self.watched = list(range(1, 81))
        self.items.append({'type': 'person', 'person': {'ids': {'trakt': 1}}})
        displayed = []
        display = trakt_views._ListTitle.display

        def project(record):
            displayed.append(record.trakt_id)
            return display(record)

        with patch.object(trakt_views._ListTitle, 'display', project):
            page = self.library.widget_list_page(self.ref, 2, movie_filter='unwatched')
            self.assertEqual((page['total_items'], page['unsupported_count']), (21, 0))
            saved, = page['items']
            self.assertEqual(displayed, [saved['trakt_id']])
            displayed.clear()
            detail = self.library.widget_details(self.ref, saved['item_ref'], 'unwatched')
            self.assertEqual(detail['items'], [saved])
            self.assertEqual(displayed, [saved['trakt_id']])
            displayed.clear()
            self.watched.append(saved['trakt_id'])
            with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
                self.reopen().widget_details(self.ref, saved['item_ref'], 'unwatched')
            self.assertEqual(displayed, [])

    def test_movie_detail_checks_all_filtered_members_without_sorting_or_changing_cached_titles(self):
        original = deepcopy(self.items)
        self.watched = [1, 2]
        page = self.library.widget_list_page(self.ref, 5, movie_filter='unwatched')
        saved = page['items'][-1]
        expected = dict(saved)
        saved.update(title='Edited', watched=True)
        self.calls.clear()
        refs = self.library._preferences.widget_item_refs
        with patch.object(self.library._preferences, 'widget_item_refs', wraps=refs) as issue, \
                patch.object(trakt_views, 'widget_order', wraps=trakt_views.widget_order) as order:
            detail = self.library.widget_details(self.ref, saved['item_ref'], 'unwatched')
            self.assertEqual(detail['items'], [expected])
            self.assertCountEqual(issue.call_args.args[2], [('movie', i) for i in range(3, 102)])
            order.assert_not_called()
        plain = self.library.widget_list(self.ref)['items']
        self.assertTrue(all(row['watched'] is None and 'pause_checked' not in row for row in plain))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.items, original)
        self.watched.append(saved['trakt_id'])
        with self.assertRaisesRegex(ApiError, 'unavailable_selection'):
            self.reopen().widget_details(self.ref, saved['item_ref'], 'unwatched')

    def test_shows_validate_every_list_page_before_issuing_only_show_links(self):
        self.items[0] = {'type': 'show', 'show': {'ids': {'trakt': 2}, 'title': 'Series'}}
        refs = self.library._preferences.widget_item_refs
        with patch.object(self.library._preferences, 'widget_item_refs', wraps=refs) as issue:
            show, = self.library.widget_shows(self.ref)['items']
            self.assertEqual(issue.call_args.args[2], [('show', 2)])
            self.assertEqual(sum('/items?' in path for path in self.calls), 2)
            self.assertFalse(any('playback' in path or 'watched' in path for path in self.calls))
            self.items[-1]['movie']['title'] = ''
            with self.assertRaisesRegex(ApiError, 'invalid_metadata'):
                self.reopen().widget_shows(self.ref)
            self.assertEqual(issue.call_count, 1)
        self.assertEqual(self.library.widget_details(self.ref, show['item_ref'])['items'], [show])

    def test_oversized_list_still_validates_titles_beyond_the_cache_budget(self):
        self.library._cache = MemoryCache(max_bytes=1024)
        page = self.library.widget_list_page(self.ref, 1)
        self.assertEqual(page['total_items'], 101)
        self.items[-1] = self.items[0]
        self.calls.clear()
        with self.assertRaisesRegex(ApiError, 'invalid_metadata'):
            self.library.widget_list_page(self.ref, 1)
        self.assertEqual(sum('/items?' in path for path in self.calls), 2)

    def test_uncached_page_uses_one_discovery_for_the_complete_list(self):
        self.library._cache = MemoryCache(ttl=0)
        for mode in (None, 'all'):
            with self.subTest(mode=mode):
                self.calls.clear()
                page = self.library.widget_list_page(self.ref, 6, movie_filter=mode)
                self.assertEqual(page['total_items'], 101)
                self.assertEqual(sum(path.startswith('/users/me/lists?') for path in self.calls), 1)
                self.assertEqual(sum(path.startswith('/users/likes/lists?') for path in self.calls), 1)
                self.assertEqual(sum('/items?' in path for path in self.calls), 2)

    def test_switch_after_folder_resolution_does_not_read_replacement_account(self):
        for mode in (None, 'all'):
            with self.subTest(mode=mode):
                self.store.install(TokenSet('synthetic-a', 'synthetic-refresh', 10000))
                self.library = self.reopen()
                self.library.widget_sources()
                self.calls.clear()
                original = self.library._widget_context

                def switch(context=original):
                    view = context()
                    self.store.install(TokenSet('synthetic-b', 'synthetic-refresh', 10000))
                    return view

                with patch.object(self.library, '_widget_context', side_effect=switch):
                    with self.assertRaisesRegex(AuthError, 'session_changed'):
                        self.library.widget_list_page(self.ref, 1, movie_filter=mode)
                self.assertEqual(self.calls, [])
                self.assertIsNone(self.library._generation)

    def test_later_service_page_failure_rejects_even_first_display_page(self):
        original = self.response
        self.intercept = lambda path: (Response(503, body={}) if '/items?' in path
            and parse_qs(urlsplit(path).query)['page'] == ['2'] else original(path))
        with self.assertRaises(ApiError):
            self.library.widget_list_page(self.ref, 1)
        self.assertTrue(any('/items?' in path and 'page=2' in path for path in self.calls))
        self.assertIsNone(self.library._generation)

    def test_reopen_resolves_current_order_membership_and_page_count(self):
        old = self.library.widget_list_page(self.ref, 6)['items'][0]
        self.items.reverse()
        self.library = self.reopen()
        self.assertEqual(self.library.widget_list_page(self.ref, 1)['items'][0], old)
        self.assertEqual(self.library.widget_details(self.ref, old['item_ref'])['items'], [old])
        self.items = self.items[1:2]
        self.library = self.reopen()
        with self.assertRaisesRegex(ApiError, '^Trakt request failed: page_unavailable$'):
            self.library.widget_list_page(self.ref, 6)
        with self.assertRaisesRegex(ApiError, '^Trakt request failed: unavailable_selection$'):
            self.library.widget_details(self.ref, old['item_ref'])
        self.assertEqual(self.library.widget_list_page(self.ref, 1)['total_items'], 1)

    def test_discovery_pages_keep_relevance_and_do_not_store_query(self):
        title = 'Private synthetic + [title]?'
        self.items[0]['movie']['title'] = title
        source = self.library.widget_list_page(self.ref, 1)['items'][0]
        for mode in ('search', 'related'):
            with self.subTest(mode=mode):
                pages = [self.library.widget_discovery_page(self.ref, source['item_ref'], mode, page)
                         for page in range(1, 7)]
                self.assertEqual([row['trakt_id'] for result in pages for row in result['items']],
                                 list(range(400, 299, -1)))
                row = pages[1]['items'][0]
                self.assertEqual(self.library.widget_discovery_details(
                    self.ref, source['item_ref'], mode, row['result_ref'])['items'], [row])
                self.assertTrue(all(row['watched'] is None and not row['playable']
                                    for result in pages for row in result['items']))
        for file in Path(self.profile).rglob('*'):
            if file.is_file():
                self.assertNotIn(title.encode(), file.read_bytes())
        self.results = []
        self.library = self.reopen()
        self.assertEqual(self.library.widget_discovery_page(self.ref, source['item_ref'], 'search', 1)['items'], [])
        with self.assertRaisesRegex(ApiError, '^Trakt request failed: page_unavailable$'):
            self.library.widget_discovery_page(self.ref, source['item_ref'], 'search', 2)

    def test_account_and_selection_changes_during_read_never_yield_a_page(self):
        for change in ('account', 'selection'):
            with self.subTest(change=change):
                self.setUp()
                original = self.response
                def response(path):
                    if '/items?' in path:
                        if change == 'account':
                            self.store.install(TokenSet('synthetic-b', 'synthetic-refresh', 10000))
                        else:
                            self.preferences.save('synthetic-a', [])
                    return original(path)
                self.intercept = response
                with self.assertRaises((AuthError, ApiError)):
                    self.library.widget_list_page(self.ref, 1)
                self.assertIsNone(self.library._generation)

    def test_guard_after_slice_and_late_render_guard_reject_changed_selection(self):
        prefs = self.library._preferences
        original = prefs.widget_item_refs
        def changed(*args, **kwargs):
            refs = original(*args, **kwargs)
            self.preferences.save('synthetic-a', [])
            return refs
        with patch.object(prefs, 'widget_item_refs', side_effect=changed):
            with self.assertRaises((AuthError, ApiError)):
                self.library.widget_list_page(self.ref, 1)
        self.preferences.save('synthetic-a', ['trakt-list:1'])
        self.library = self.reopen()
        result = self.library.widget_list_page(self.ref, 1)
        self.preferences.clear_all()
        with self.assertRaises((AuthError, ApiError)):
            result['guard']()


if __name__ == '__main__':
    unittest.main()
