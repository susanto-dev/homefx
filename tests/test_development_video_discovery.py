"""Look up titles and explore related movies and show seasons."""
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from test_development_video import DevelopmentVideoTests, VideoScreen, video, routes


class DiscoveryTests(DevelopmentVideoTests):
    def test_explicit_movie_show_search_uses_literal_authenticated_get_without_directory_or_history(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        text = '  Synthetic + (Title): /?  '
        literal = r'Synthetic \+ \(Title\)\: \/\?'
        def response(host, method, path):
            endpoint = urlsplit(path).path
            if endpoint.startswith('/search/'):
                kind = endpoint.rsplit('/', 1)[-1]
                self.assertEqual(method, 'GET')
                self.assertEqual(parse_qs(urlsplit(path).query),
                    {'query': [literal], 'fields': ['title'], 'page': ['1'], 'limit': ['100']})
                return 200, [{'type': kind, kind: {'ids': {'trakt': 31},
                    'title': 'Search match', 'year': 2020}}]
            return None
        self.service.hook = response
        for action, kind in (('search_movies', 'movie'), ('search_shows', 'show')):
            with self.subTest(kind=kind):
                before = len(self.service.requests)
                success, screen = self.invoke('?action=' + action, search_text=text, search_answers=[0, -1])
                self.assertTrue(success)
                requests = self.service.requests[before:]
                self.assertTrue(any(urlsplit(path).path == '/search/' + kind for _, _, path, _ in requests))
                self.assertTrue(all(host == 'api.trakt.tv' and method == 'GET' for host, method, _, _ in requests))
                self.assertTrue(all(urlsplit(path).path in {'/users/settings', '/search/' + kind}
                                    for _, _, path, _ in requests))
                self.assertEqual(screen.ends, [])
                self.assertEqual(screen.rows, [])
                self.assertEqual(len(screen.details), 1)
                selectors = [event for event in screen.events if event[0] == 'search_select']
                self.assertEqual(len(selectors), 2)
                self.assertEqual(selectors[-1][-1], 0)
                self.assertIn('Search match', str(screen.details))
                self.assertNotIn(text.strip(), str(screen.events) + str(screen.details))
                self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(text.strip().encode(), path.read_bytes())
        self.assertEqual((self.program / 'sentinel').read_bytes(), b'synthetic unrelated profile')

    def test_search_account_change_during_result_selection_hides_stale_metadata(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.service.hook = lambda host, method, path: (200, [{'type': 'movie',
            'movie': {'ids': {'trakt': 31}, 'title': 'Stale private result'}}]) if path.startswith('/search/movie?') else None
        def disconnect(screen):
            self.assertTrue(self.invoke('?action=disconnect')[0])
        success, screen = self.invoke('?action=search_movies', search_text='Synthetic title',
                                      search_answers=[0], on_search_select=disconnect)
        self.assertFalse(success)
        self.assertEqual(screen.ends, [])
        self.assertEqual(screen.rows, [])
        self.assertEqual(len(screen.details), 1)
        self.assertNotIn('Stale private result', str(screen.details))
        self.assertIn('changed', screen.details[0][1])

    def test_movie_discovery_contexts_reopen_preserve_order_and_recheck_details(self):
        state, listing = self.discovery_fixture()
        start = len(self.service.requests)
        targets = []
        for mode, label in [('search', 'Search this title (Trakt)'),
                            ('related', 'Find related movies (Trakt)')]:
            target = self.discovery_action(listing, 'movie', label)
            targets.append(target)
            self.assertEqual(routes.parse(urlsplit(target).query)[1]['mode'], mode)
            for _ in range(2):
                success, results = self.invoke('?' + urlsplit(target).query)
                self.assertTrue(success)
                self.assertEqual([item.label for _, item, _ in results.rows],
                                 ['Zulu synthetic result', 'Alpha synthetic result'])
                self.assertTrue(all(not folder for _, _, folder in results.rows))
                self.assertTrue(all('playcount' not in item.tag.values for _, item, _ in results.rows))
            detail = results.rows[0][0]
            route, params = routes.parse(urlsplit(detail).query)
            self.assertEqual(route, 'trakt_discovery_details')
            self.assertEqual(set(params), {'ref', 'item', 'mode', 'result'})
            self.assertNotIn('Synthetic', detail)
            self.assertNotIn('query=', detail)
            for field in ('ref', 'item', 'result'):
                self.assertRegex(params[field], r'^[a-f0-9]{64}$')
            success, screen = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            self.assertIn('Zulu synthetic result', screen.details[-1][0])
            self.assertIn('Metadata only', screen.details[-1][1])
            self.assertIn('unknown', screen.details[-1][1])
            self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
            state['result'] = 'empty'
            self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
            success, empty = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            self.assertEqual(empty.rows, [])
            self.assertEqual(empty.ends[-1], (True, False))
            state['result'] = 'failed'
            success, failed = self.invoke('?' + urlsplit(target).query)
            self.assertFalse(success)
            self.assertEqual(failed.rows, [])
            self.assertEqual(failed.ends[-1], (False, False))
            state['result'] = 'content'
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.assertFalse(any('/sync/' in request[2] or '/watched' in request[2]
                             for request in self.service.requests[start:]))
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        for target in targets:
            self.assertFalse(self.invoke('?' + urlsplit(target).query)[0])
        self.assertEqual(len(self.service.requests), before)

    def test_show_title_search_is_metadata_only_and_deselection_invalidates_results(self):
        _, listing = self.discovery_fixture()
        show = next(item for _, item, _ in listing.rows if item.tag.values['type'] == 'tvshow')
        self.assertNotIn('Find related movies (Trakt)', [label for label, _ in show.actions])
        target = self.discovery_action(listing, 'show', 'Search this title (Trakt)')
        success, results = self.invoke('?' + urlsplit(target).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['type'] for _, item, _ in results.rows], ['tvshow', 'tvshow'])
        self.assertTrue(all(not folder for _, _, folder in results.rows))
        detail = results.rows[0][0]
        self.assertTrue(self.invoke('?' + urlsplit(detail).query)[0])
        discovery_route, params = routes.parse(urlsplit(target).query)
        invalid = routes.url(discovery_route, addon_id=video.ADDON_ID,
                             **dict(params, mode='related'))
        before_related = len([request for request in self.service.requests if '/related' in request[2]])
        self.assertFalse(self.invoke('?' + urlsplit(invalid).query)[0])
        self.assertEqual(len([request for request in self.service.requests if '/related' in request[2]]), before_related)
        with patch.object(VideoScreen, 'multiselect', return_value=[]):
            self.assertTrue(self.invoke('?action=choose')[0])
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(target).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertFalse(any('/search/' in request[2] or '/related' in request[2]
                             for request in self.service.requests[before:]))

    def test_discovered_show_browses_its_own_seasons_and_filtered_episodes(self):
        state, season_target, primary_detail = self.discovery_series_fixture()
        start = len(self.service.requests)
        self.assertTrue(self.invoke('?' + urlsplit(primary_detail).query)[0])
        self.assertFalse(any('/shows/' in row[2] for row in self.service.requests[start:]))
        for _ in range(2):
            success, seasons = self.invoke('?' + urlsplit(season_target).query)
            self.assertTrue(success)
            self.assertEqual([item.label for _, item, _ in seasons.rows], ['Season 1', 'Season 2'])
            self.assertTrue(all(item.tag.values['ids'][0]['tvshow.trakt'] == '31'
                                and item.tag.values['show_title'] == 'Alpha synthetic result'
                                for _, item, _ in seasons.rows))
        episodes_target = seasons.rows[0][0]
        route, scope = routes.parse(urlsplit(episodes_target).query)
        self.assertEqual(route, 'trakt_discovery_episodes')
        self.assertEqual(set(scope), {'ref', 'item', 'mode', 'result', 'season'})
        self.assertEqual(scope['season'], 1)
        self.assertNotEqual(scope['item'], scope['result'])
        self.assertTrue(all(len(scope[field]) == 64 for field in ('ref', 'item', 'result')))
        success, episodes = self.invoke('?' + urlsplit(episodes_target).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['episode'] for _, item, _ in episodes.rows], [1, 2, 3])
        self.assertTrue(all(item.tag.values['ids'][0]['tvshow.trakt'] == '31'
                            and not folder for _, item, folder in episodes.rows))
        command = next(command for label, command in episodes.rows[0][1].actions
                       if label == 'Aired unwatched episodes in this season')
        filtered_target = command[len('Container.Update('):-1]
        self.assertEqual(routes.parse(urlsplit(filtered_target).query)[0], 'trakt_discovery_episodes')
        self.assertEqual(len(parse_qs(urlsplit(filtered_target).query)), 7)
        success, filtered = self.invoke('?' + urlsplit(filtered_target).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['episode'] for _, item, _ in filtered.rows], [2])
        detail = filtered.rows[0][0]
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_discovery_episode_details')
        self.assertNotIn('filter', params)
        self.assertEqual(params['episode'], 2)
        self.assertEqual(len(parse_qs(urlsplit(detail).query)), 7)
        success, screen = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('Discovered episode 2', screen.details[-1][0])
        self.assertIn('Metadata only', screen.details[-1][1])
        self.assertEqual(screen.ends, [])
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.assertFalse(any('/shows/20/' in request[2] for request in self.service.requests[start:]))
        self.assertIn('/shows/31/seasons/1?extended=full', [row[2] for row in self.service.requests[start:]])
        state['corrupt'] = True
        success, invalid = self.invoke('?' + urlsplit(filtered_target).query)
        self.assertFalse(success)
        self.assertEqual(invalid.rows, [])
        self.assertEqual(invalid.ends[-1], (False, False))

    def test_discovered_series_revalidates_result_season_episode_and_disconnect(self):
        state, seasons, _ = self.discovery_series_fixture()
        success, rows = self.invoke('?' + urlsplit(seasons).query)
        self.assertTrue(success)
        episodes = rows.rows[0][0]
        success, rows = self.invoke('?' + urlsplit(episodes).query)
        self.assertTrue(success)
        detail = next(target for target, item, _ in rows.rows if item.tag.values['episode'] == 2)
        state['remove_episode'] = True
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        state['remove_episode'] = False
        state['seasons'] = [2]
        success, removed = self.invoke('?' + urlsplit(episodes).query)
        self.assertFalse(success)
        self.assertEqual(removed.rows, [])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        state.update(seasons=[1, 2], result='empty')
        before = len(self.service.requests)
        for target in (seasons, episodes, detail):
            self.assertFalse(self.invoke('?' + urlsplit(target).query)[0])
        self.assertFalse(any('/shows/31/' in request[2] for request in self.service.requests[before:]))
        state['result'] = 'content'
        original_item = VideoScreen.item
        def cancel_item(screen, label):
            item = original_item(screen, label)
            screen.abort = True
            return item
        with patch.object(VideoScreen, 'item', cancel_item):
            success, cancelled = self.invoke('?' + urlsplit(episodes).query)
        self.assertFalse(success)
        self.assertEqual(cancelled.rows, [])
        self.assertEqual(cancelled.ends[-1], (False, False))
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        for target in (seasons, episodes, detail):
            self.assertFalse(self.invoke('?' + urlsplit(target).query)[0])
        self.assertEqual(len(self.service.requests), before)
