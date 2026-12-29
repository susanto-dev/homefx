"""Find paused titles and revisit account-wide Continue folders."""
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests, routes


class ContinueTests(DevelopmentVideoTests):
    def continue_fixture(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        original = self.service.respond
        episode = {'ids': {'trakt': 201}, 'season': 1, 'number': 1, 'title': 'Synthetic episode',
                   'first_aired': '2019-01-01T00:00:00Z'}
        paused = [{'type': 'episode', 'show': {'ids': {'trakt': 20}}, 'episode': episode,
                   'paused_at': '2020-02-01T00:00:00Z', 'progress': 35},
                  {'type': 'movie', 'movie': {'ids': {'trakt': 201}},
                   'paused_at': '2020-01-01T00:00:00Z', 'progress': 50}]
        def respond(host, method, path, body, headers):
            if path.startswith('/sync/playback?'):
                return 200, paused
            if path == '/users/me/watched/movies':
                return 200, []
            if path == '/movies/201?extended=full':
                return 200, {'ids': {'trakt': 201}, 'title': 'Synthetic movie', 'released': '2019-01-01'}
            if path.startswith('/shows/20/progress/watched?'):
                return 200, {'seasons': []}
            if path == '/shows/20/seasons?extended=full':
                return 200, [{'number': 1, 'ids': {'trakt': 100}, 'episode_count': 1}]
            if path == '/shows/20/seasons/1?extended=full':
                return 200, [episode]
            if path == '/shows/20/seasons/1/episodes/1?extended=full':
                return 200, episode
            return original(host, method, path, body, headers)
        self.service.respond = respond
        return paused

    def test_find_continue_requires_scope_and_valid_input_before_access(self):
        (self.install / 'resources/development.json').unlink()
        _, picker = self.invoke('?route=trakt_widget_menu')
        self.assertFalse(any('find_continue' in url for url, _, _ in picker.rows))
        for answer, text in ((-1, 'private'), (False, 'private'), (3, 'private'),
                             (0, ''), (1, '   '), (2, 'x' * 129), (0, 'private\x00query')):
            with self.subTest(answer=answer, text=text):
                ok, screen = self.invoke('?action=find_continue', search_answers=[answer], search_text=text)
                self.assertFalse(ok)
                scope = screen.events[0]
                self.assertIn('account-wide Trakt history', scope[1])
                self.assertEqual(scope[2], ('Movies and episodes', 'Movies only', 'Episodes only'))
                expected = ['search_select']
                if type(answer) is int and 0 <= answer < 3:
                    expected.append('input')
                    self.assertIn('local', screen.events[1][1])
                self.assertEqual([event[0] for event in screen.events], expected)
                self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], []))
                if answer == -1 or not text.strip():
                    self.assertEqual(screen.details, [])
        self.assert_no_account_access()

    def assert_continue_reads(self, start, scope, *, movie_watched=False):
        paths = ['/users/settings', '/sync/playback?page=1&limit=100']
        if scope != 2:
            paths.append('/users/me/watched/movies')
        if scope != 1:
            paths.extend(['/shows/20/progress/watched?hidden=false&specials=false',
                          '/shows/20/seasons/1/episodes/1?extended=full'])
        if scope != 2 and not movie_watched:
            paths.append('/movies/201?extended=full')
        self.assertEqual(self.service.requests[start:], [('api.trakt.tv', 'GET', path, None) for path in paths])

    def test_find_continue_scopes_preserve_latest_order_progress_and_back_focus(self):
        paused = self.continue_fixture()
        # Same numeric ID in the two namespaces, with the newer pause returned last.
        paused[1]['paused_at'] = '2020-02-29T22:15:00-03:00'
        movie, episode = 'Movie — Synthetic movie', 'Episode — S1E1 — Synthetic episode'
        for scope, labels in enumerate(((movie, episode), (movie,), (episode,))):
            with self.subTest(scope=scope):
                start = len(self.service.requests)
                select = len(labels) - 1
                ok, screen = self.invoke('?action=find_continue', search_text='   sYnThEtIC ',
                                         search_answers=[scope, select, -1])
                self.assertTrue(ok)
                self.assert_continue_reads(start, scope)
                self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], []))
                _, before, after = [e for e in screen.events if e[0] == 'search_select']
                self.assertEqual(before[2], labels + ('Change search',))
                self.assertEqual(after[2:], (before[2], select))
                [(_, detail)] = screen.details
                self.assertIn(labels[select], detail)
                if labels[select] == episode:
                    self.assertIn('Watch status: unknown', detail)
                    self.assertIn('Unfinished progress: 35%.', detail)
                else:
                    self.assertIn('Watch status: unwatched', detail)
                    self.assertIn('Unfinished progress: 50%.', detail)
                    self.assertIn('Last paused: 2020-03-01 01:15 UTC', detail)
                self.assertIn('Metadata only', detail)
                self.assertNotRegex(repr((screen.events, screen.details)), r'sYnThEtIC|plugin://|synthetic-access')

    def test_series_name_matches_locally_and_disambiguates_same_named_episodes(self):
        paused = self.continue_fixture()
        paused[0]['show']['title'] = '[B]Orchard Harbour'
        paused[0]['episode']['title'] = 'Pilot'
        other = dict(paused[0], show={'ids': {'trakt': 21}, 'title': 'River City'},
                     episode=dict(paused[0]['episode'], ids={'trakt': 202}))
        paused.append(other)
        original = self.service.respond

        def respond(host, method, path, body, headers):
            if path.startswith('/shows/21/progress/watched?'):
                return 200, {'seasons': []}
            if path == '/shows/21/seasons/1/episodes/1?extended=full':
                return 200, other['episode']
            return original(host, method, path, body, headers)

        self.service.respond = respond
        start = len(self.service.requests)
        ok, search = self.invoke('?action=find_continue', search_answers=[2, 0, -1], search_text='oRCHarD')
        self.assertTrue(ok)
        first = '(B)Orchard Harbour — S1E1 — Pilot'
        self.assertEqual([e[2] for e in search.events if e[0] == 'search_select'][1:], [('Episode — ' + first, 'Change search')] * 2)
        self.assertIn(first, search.details[0][1])
        self.assertEqual(len(self.service.requests) - start, 6)
        self.assertNotIn('orchard', repr(self.service.requests[start:]).casefold())

        _, sources = self.invoke('?route=trakt_continue_sources')
        _, listing = self.invoke('?' + urlsplit(sources.rows[-1][0]).query)
        self.assertEqual([item.label for _, item, _ in listing.rows], [first, 'River City — S1E1 — Pilot'])
        for (target, item, _), name in zip(listing.rows, ('(B)Orchard Harbour', 'River City'), strict=True):
            self.assertEqual(item.tag.values['show_title'], name)
            self.assertNotIn('Pilot', target)
            start = len(self.service.requests)
            ok, info = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(ok)
            self.assertEqual(info.details[0][0], item.label)
            self.assertEqual(len(self.service.requests) - start, 4)

    def test_find_continue_excludes_watched_movie_without_hiding_same_id_episode(self):
        self.continue_fixture()
        self.service.hook = lambda host, method, path: (
            (200, [{'movie': {'ids': {'trakt': 201}}, 'plays': 1}]) if path == '/users/me/watched/movies' else None)
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=find_continue', search_text='synthetic', search_answers=[0, -1])
        self.assertTrue(ok)
        self.assert_continue_reads(start, 0, movie_watched=True)
        _, results = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(results[2], ('Episode — S1E1 — Synthetic episode', 'Change search'))
        self.assertEqual(screen.details, [])

    def test_find_continue_literal_escaped_private_match_and_empty_states(self):
        paused = self.continue_fixture()
        paused[0]['episode']['title'] = '[B]Straße+Moon'
        paused[0]['progress'] = 99.99
        query = 'STRASSE+Mo'
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=find_continue', search_text=query, search_answers=[0, 0, -1])
        self.assertTrue(ok)
        self.assert_continue_reads(start, 0)
        results = [event[2] for event in screen.events if event[0] == 'search_select']
        self.assertEqual(results[1], ('Episode — S1E1 — (B)Straße+Moon', 'Change search'))
        self.assertIn('Unfinished progress: 99.99%.', screen.details[0][1])
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(query.lower().encode(), path.read_bytes().lower())
        paused.clear()
        ok, screen = self.invoke('?action=find_continue', search_text='Private absent title', search_answers=[0])
        self.assertTrue(ok)
        self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 1)
        self.assertIn('No eligible pauses', screen.details[0][1])
        self.assertNotIn('Private absent title', repr((screen.events, screen.details)))

    def test_change_continue_search_reuses_scope_and_resets_focus_after_miss(self):
        self.continue_fixture()
        start = len(self.service.requests)
        queries = iter(['Private absent title', 'sYNTHetic', 'mOviE'])

        def change(screen):
            screen.input = lambda heading: next(queries)

        ok, screen = self.invoke('?action=find_continue', search_answers=[0, 0, 1, 2, -1], on_search_select=change)
        self.assertTrue(ok)
        self.assert_continue_reads(start, 0)
        _, miss, both, back, movie = [e for e in screen.events if e[0] == 'search_select']
        self.assertIn('No matching titles', miss[1])
        self.assertEqual(miss[2:], (('Change search',), 0))
        self.assertEqual(both[3], 0)
        self.assertEqual(back[2:], (both[2], 1))
        self.assertIn('Synthetic movie', screen.details[0][1])
        self.assertEqual(movie[2:], (('Movie — Synthetic movie', 'Change search'), 0))
        for query in ('Private absent title', 'sYNTHetic', 'mOviE'):
            self.assertNotIn(query, repr((screen.events, screen.details)))
            for path in self.profile.rglob('*'):
                if path.is_file():
                    self.assertNotIn(query.encode(), path.read_bytes())

    def test_change_continue_search_checks_account_and_abort_during_replacement_input(self):
        self.continue_fixture()
        for case in ('blank', 'invalid', 'abort', 'disconnect'):
            def configure(screen):
                if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                    def replacement(heading):
                        if case == 'abort':
                            screen.abort = True
                        elif case == 'disconnect':
                            self.assertTrue(self.invoke('?action=disconnect')[0])
                        return {'blank': '  ', 'invalid': 'x' * 129}.get(case, 'Synthetic')
                    screen.input = replacement

            start = len(self.service.requests)
            ok, screen = self.invoke('?action=find_continue', search_text='absent', search_answers=[1, 0],
                                     on_search_select=configure)
            self.assertFalse(ok)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 2)
            self.assertNotIn('Synthetic movie', repr((screen.events, screen.details)))
            if case == 'disconnect':
                self.assertIn('changed', screen.details[0][1])
            else:
                self.assert_continue_reads(start, 1)
                if case != 'invalid':
                    self.assertEqual(screen.details, [])

    def test_disconnect_from_monitor_after_requery_prevents_results_and_details(self):
        for stage in ('results', 'details'):
            with self.subTest(stage=stage):
                self.continue_fixture()
                disconnected = []

                def configure(screen):
                    def disconnect():
                        screen.abortRequested = lambda: False
                        disconnected.append(self.invoke('?action=disconnect')[0])
                        return False

                    def replacement(heading):
                        if stage == 'results':
                            # The first poll follows the keyboard. Disconnect
                            # on the next poll before the results picker.
                            screen.abortRequested = lambda: setattr(screen, 'abortRequested', disconnect) or False
                        return 'movie'

                    count = sum(e[0] == 'search_select' for e in screen.events)
                    if count == 2:
                        screen.input = replacement
                    if count == 3 and stage == 'details':
                        screen.abortRequested = disconnect

                ok, screen = self.invoke('?action=find_continue', search_text='absent',
                                         search_answers=[1, 0, 0, -1], on_search_select=configure)
                self.assertFalse(ok)
                self.assertEqual(disconnected, [True])
                self.assertNotIn('Synthetic movie', repr(screen.details))
                if stage == 'results':
                    self.assertNotIn('Synthetic movie', repr(screen.events))
                self.assertIn('changed', screen.details[0][1])

    def test_find_continue_suppresses_stale_invalid_or_aborted_metadata(self):
        self.continue_fixture()
        for case, choice in (('invalid', True), ('range', 3), ('abort', 0), ('disconnect', 1)):
            def change(screen):
                if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                    if case == 'abort':
                        screen.abort = True
                    elif case == 'disconnect':
                        self.assertTrue(self.invoke('?action=disconnect')[0])
            ok, screen = self.invoke('?action=find_continue', search_text='synthetic',
                                     search_answers=[0, choice], on_search_select=change)
            self.assertFalse(ok)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 2)
            self.assertNotRegex(repr(screen.details), r'Synthetic|Unfinished progress|S1E1')
            if case == 'abort':
                self.assertEqual(screen.details, [])
            if case == 'disconnect':
                self.assertIn('changed', screen.details[0][1])

    def test_find_continue_last_detail_failure_or_cancel_discards_all_matches(self):
        self.continue_fixture()
        for cancel in (True, False):
            def configure(screen):
                def interrupt(host, method, path):
                    if path == '/movies/201?extended=full':
                        if cancel:
                            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)
                        else:
                            return 503, {'error': 'private upstream failure'}
                self.service.hook = interrupt
            start = len(self.service.requests)
            ok, screen = self.invoke('?action=find_continue', search_text='synthetic',
                                     search_answers=[0], setup_screen=configure)
            self.assertFalse(ok)
            self.assert_continue_reads(start, 0)
            self.assertEqual(screen.events.count(('close',)), 1)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 1)
            self.assertEqual(bool(screen.details), not cancel)
            self.assertNotRegex(repr((screen.events, screen.details)), r'private upstream|Synthetic episode')

    def test_account_continue_split_feeds_scope_history_and_recheck_nested_links(self):
        paused = self.continue_fixture()
        start = len(self.service.requests)
        success, sources = self.invoke('?route=trakt_continue_sources')
        self.assertTrue(success)
        self.assertEqual(len(sources.rows), 3)
        self.assertTrue(all(req[2] == '/users/settings' for req in self.service.requests[start:]))
        for (target, _, folder), kind in zip(sources.rows[1:], ('movie', 'episode'), strict=True):
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_continue')
            self.assertEqual(params['feed'], 'continue_' + kind + 's')
            before = len(self.service.requests)
            success, listing = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            [(detail, item, folder)] = listing.rows
            self.assertFalse(folder)
            self.assertEqual(item.tag.values['type'], kind)
            self.assertIn('Container.Update(' + target + ')', dict(item.actions).values())
            success, info = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            expected = 'S1E1 — Synthetic episode' if kind == 'episode' else 'Synthetic movie'
            self.assertEqual(item.label, expected)
            self.assertEqual(info.details[-1][0], expected)
            paths = [req[2] for req in self.service.requests[before:]]
            self.assertEqual(sum(path.startswith('/sync/playback?') for path in paths), 2)
            if kind == 'movie':
                self.assertFalse(any(path.startswith('/shows/') for path in paths))
                self.assertEqual(len(item.actions), 1)
                continue
            self.assertFalse(any('/movies' in path for path in paths))
            command = dict(item.actions)['Browse seasons (reads Trakt history)']
            seasons = command[len('Container.Update('):-1]
            success, listing = self.invoke('?' + urlsplit(seasons).query)
            self.assertTrue(success)
            episodes = listing.rows[0][0]
            success, listing = self.invoke('?' + urlsplit(episodes).query)
            self.assertTrue(success)
            terminal, tile, _ = listing.rows[0]
            self.assertIn('Container.Update(' + target + ')', dict(tile.actions).values())
            self.assertTrue(self.invoke('?' + urlsplit(terminal).query)[0])
            paused.pop(0)
            for saved in (detail, seasons, episodes, terminal):
                success, stale = self.invoke('?' + urlsplit(saved).query)
                self.assertFalse(success)
                self.assertEqual(stale.rows, [])
                self.assertNotIn('Synthetic', str(stale.details))
        self.assertTrue(all(req[1] == 'GET' and '/lists' not in req[2] for req in self.service.requests[start:]))

    def test_account_continue_route_needs_no_saved_list_and_revalidates_details(self):
        self.invoke('?action=connect')
        original = self.service.respond
        paused = [True]
        def respond(host, method, path, body, headers):
            if path.startswith('/sync/playback?'):
                return 200, ([{'type': 'movie', 'progress': 35,
                    'paused_at': '2020-01-02T00:00:00Z',
                    'movie': {'ids': {'trakt': 10}, 'title': 'Synthetic movie'}}] if paused[0] else [])
            if path == '/users/me/watched/movies':
                return 200, []
            if path == '/movies/10?extended=full':
                return 200, {'ids': {'trakt': 10}, 'title': 'Synthetic movie', 'released': '2019-01-01'}
            return original(host, method, path, body, headers)
        self.service.respond = respond
        start = len(self.service.requests)
        success, sources = self.invoke('?route=trakt_continue_sources')
        self.assertTrue(success)
        self.assertEqual(len(sources.rows), 3)
        self.assertFalse(any('/sync/' in r[2] or '/watched/' in r[2] for r in self.service.requests[start:]))
        feed = sources.rows[0][0]
        for _ in range(2):
            success, rows = self.invoke('?' + urlsplit(feed).query)
            self.assertTrue(success)
            self.assertEqual(len(rows.rows), 1)
            self.assertEqual(rows.rows[0][1].tag.values['type'], 'movie')
        detail = rows.rows[0][0]
        self.assertIn('route=trakt_continue_details', detail)
        success, screen = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertTrue(screen.details)
        self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
        self.assertEqual(sum(event[0] == 'open' for event in screen.events), 1)
        self.assertEqual(sum(event[0] == 'close' for event in screen.events), 1)
        self.assertFalse(any('/lists' in r[2] for r in self.service.requests[start:]))
        self.assertTrue(all(r[1] == 'GET' for r in self.service.requests[start:]))
        paused[0] = False
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        success, empty = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(feed).query)[0])
        self.assertEqual(len(self.service.requests), before)
