"""Paging, cancellation and recovery for saved lists and discovery."""
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from test_development_video import DevelopmentVideoTests, PagedFramedService, VideoScreen, video, routes


class PagingTests(DevelopmentVideoTests):
    def test_search_jump_to_last_match_uses_only_original_service_pages(self):
        self.service = PagedFramedService(self)
        self.assertTrue(self.invoke('?action=connect')[0])
        before = len(self.service.requests)
        success, screen = self.invoke('?action=search_movies', search_text='Synthetic query',
                                      search_answers=[21, 5, 0, 2, 0, -1])
        self.assertTrue(success)
        self.assertEqual(screen.rows, [])
        self.assertIn('Discovery synthetic 100', str(screen.details))
        dialogs = [event for event in screen.events if event[0] == 'search_select']
        self.assertEqual(dialogs[1][2][-1], 'Page 6 — 101–101')
        self.assertEqual(dialogs[-1][2], dialogs[0][2])
        paths = [urlsplit(req[2]) for req in self.service.requests[before:]]
        self.assertEqual([parse_qs(path.query)['page'] for path in paths
                          if path.path == '/search/movie'], [['1'], ['2']])
        self.assertNotIn('Synthetic query', str(screen.events) + str(screen.details))

    def test_last_page_shortcut_rechecks_current_list_and_can_return_to_first(self):
        first = self.paged_fixture()
        success, screen = self.invoke('?' + urlsplit(first).query)
        self.assertTrue(success)
        command = dict(screen.rows[-1][1].actions)['Last page']
        last = command[len('Container.Update('):-1]
        self.assertEqual(urlsplit(last).netloc, video.ADDON_ID)
        success, screen = self.invoke('?' + urlsplit(last).query)
        self.assertTrue(success)
        self.assertEqual(self.paged_titles(screen)[0][1].label, 'Paged synthetic 100')
        self.assertEqual(dict(screen.rows[0][1].actions)['First page'], 'Container.Update(' + first + ')')
        self.service.list_rows.pop()
        success, missing = self.invoke('?' + urlsplit(last).query)
        self.assertFalse(success)
        self.assertEqual(missing.rows, [])
        self.assertEqual(missing.ends[-1], (False, False))

    def test_paged_saved_list_walks_all_titles_and_keeps_legacy_widget_complete(self):
        first = self.paged_fixture()
        start = len(self.service.requests)
        target, previous, seen = first, None, []
        for page in range(1, 7):
            success, screen = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            titles = self.paged_titles(screen)
            self.assertEqual(len(titles), 20 if page < 6 else 1)
            self.assertTrue(any('Page ' + str(page) + ' of 6' in event[1]
                                for event in screen.events if event[0] == 'category'))
            seen.extend(item.tag.values['ids'][0]['trakt'] for _, item, _ in titles)
            navigation = {item.label: url for url, item, _ in screen.rows
                          if routes.parse(urlsplit(url).query)[0] == 'trakt_list_page'}
            if previous is not None:
                self.assertEqual(navigation['Previous page'], previous)
                self.assertTrue(self.invoke('?' + urlsplit(previous).query)[0])
            if page == 2:
                self.assertEqual(routes.parse(urlsplit(titles[0][0]).query)[0], 'trakt_seasons')
                self.assertTrue(titles[0][2])
                show_target = titles[0][0]
            if page < 6:
                previous, target = target, navigation['Next page']
            else:
                self.assertNotIn('Next page', navigation)
        expected = [str(row[row['type']]['ids']['trakt']) for row in self.service.list_rows]
        self.assertEqual(seen, expected)
        self.assertEqual(len(set(seen)), 101)
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.assertFalse(any('/sync/' in request[2] or '/watched/' in request[2]
                             for request in self.service.requests[start:]))
        success, seasons = self.invoke('?' + urlsplit(show_target).query)
        self.assertTrue(success)
        self.assertEqual(len(seasons.rows), 1)
        self.assertEqual(seasons.rows[0][1].label, 'Season 1')
        _, params = routes.parse(urlsplit(first).query)
        success, legacy = self.invoke('?' + urlsplit(routes.url(
            'trakt_list', addon_id=video.ADDON_ID, ref=params['ref'])).query)
        self.assertTrue(success)
        self.assertEqual(len(legacy.rows), 101)
        self.assertFalse(any(item.label in {'Previous page', 'Next page'} for _, item, _ in legacy.rows))
        self.service.list_rows = []
        success, removed_page = self.invoke('?' + urlsplit(target).query)
        self.assertFalse(success)
        self.assertEqual(removed_page.rows, [])
        self.assertEqual(removed_page.ends[-1], (False, False))
        success, empty = self.invoke('?' + urlsplit(first).query)
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.assertEqual(empty.ends[-1], (True, False))

    def test_paged_discovery_keeps_relevance_and_details_without_page_identity(self):
        first = self.paged_fixture()
        success, listing = self.invoke('?' + urlsplit(first).query)
        self.assertTrue(success)
        start = len(self.service.requests)
        for mode, label in [('search', 'Search this title (Trakt)'),
                            ('related', 'Find related movies (Trakt)')]:
            target = self.discovery_action(listing, 'movie', label)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_discovery_page')
            self.assertEqual(params['page'], 1)
            self.assertEqual(params['mode'], mode)
            success, results = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            titles = self.paged_titles(results)
            self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in titles],
                             [str(3100 - number) for number in range(20)])
            next_page = next(url for url, item, _ in results.rows if item.label == 'Next page')
            success, page_two = self.invoke('?' + urlsplit(next_page).query)
            self.assertTrue(success)
            titles = self.paged_titles(page_two)
            self.assertEqual([item.label for _, item, _ in titles],
                             ['Discovery synthetic ' + str(number).zfill(3) for number in range(20, 40)])
            detail = titles[0][0]
            route, detail_params = routes.parse(urlsplit(detail).query)
            self.assertEqual(route, 'trakt_discovery_details')
            self.assertNotIn('page', detail_params)
            self.assertTrue(all(not folder for _, _, folder in titles))
            self.assertTrue(self.invoke('?' + urlsplit(detail).query)[0])
            self.assertNotIn('synthetic', detail)
            self.assertNotIn('query=', detail)
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.assertFalse(any('/sync/' in request[2] or '/watched/' in request[2]
                             for request in self.service.requests[start:]))

    def test_paged_failures_cancellation_filter_and_old_selection_fail_closed(self):
        first = self.paged_fixture()
        self.service.fail_later_page = True
        success, failed = self.invoke('?' + urlsplit(first).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends[-1], (False, False))
        self.service.fail_later_page = False
        original_item = VideoScreen.item
        def cancel_item(screen, label):
            item = original_item(screen, label)
            screen.abort = True
            return item
        with patch.object(VideoScreen, 'item', cancel_item):
            success, cancelled = self.invoke('?' + urlsplit(first).query)
        self.assertFalse(success)
        self.assertEqual(cancelled.rows, [])
        self.assertEqual(cancelled.ends[-1], (False, False))
        _, params = routes.parse(urlsplit(first).query)
        filtered = routes.url('trakt_list_page', addon_id=video.ADDON_ID,
                              **dict(params, page=5, filter='all'))
        success, movies = self.invoke('?' + urlsplit(filtered).query)
        self.assertTrue(success)
        titles = self.paged_titles(movies)
        self.assertEqual(len(titles), 20)
        self.assertTrue(all(item.tag.values['type'] == 'movie' for _, item, _ in titles))
        self.assertTrue(all(routes.parse(urlsplit(url).query)[1]['filter'] == 'all'
                            for url, _, _ in movies.rows))
        detail = titles[0][0]
        self.assertTrue(self.invoke('?' + urlsplit(detail).query)[0])
        with patch.object(VideoScreen, 'multiselect', return_value=[]):
            self.assertTrue(self.invoke('?action=choose')[0])
        self.assertFalse(self.invoke('?' + urlsplit(first).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(first).query)[0])
        self.assertEqual(len(self.service.requests), before)
        self.service.account = 'b'
        self.connect_and_choose_lists()
        self.assertFalse(self.invoke('?' + urlsplit(first).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        success, new_sources = self.invoke('?route=trakt_browse_sources')
        self.assertTrue(success)
        self.assertNotEqual(new_sources.rows[0][0], first)
