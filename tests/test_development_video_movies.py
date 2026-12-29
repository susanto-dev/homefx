"""Movie progress across selected lists and individual widgets."""
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests, PagedFramedService, video, routes

FIND = 'Find in this group…'


class MovieFixture(DevelopmentVideoTests):
    def combined_movie_views(self):
        self.connect_and_choose_lists()
        start = len(self.service.requests)
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        source = next(url for url, item, folder in menu.rows
                      if folder and item.label == 'Movies across selected lists (reads Trakt history)')
        self.assertEqual(urlsplit(source).netloc, video.ADDON_ID)
        self.assertEqual(routes.parse(urlsplit(source).query), ('trakt_combined_sources', {}))
        success, choices = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        views, pages = {}, {}
        refs = set()
        for target, item, folder in choices.rows:
            self.assertTrue(folder)
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_combined_movies')
            self.assertEqual(set(params), {'ref', 'filter'})
            self.assertRegex(params['ref'], r'^[a-f0-9]{64}$')
            refs.add(params['ref'])
            views[params['filter']] = '?' + urlsplit(target).query
            command = dict(item.actions)['Open paged list']
            page = command[len('Container.Update('):-1]
            self.assertEqual(urlsplit(page).netloc, video.ADDON_ID)
            self.assertEqual(routes.parse(urlsplit(page).query), ('trakt_combined_page', dict(params, page=1)))
            pages[params['filter']] = page
        self.assertEqual(set(views), {'all', 'unwatched', 'released_unwatched', 'unfinished', 'upcoming',
                                      'watched', 'released_no_pause', 'undated_unwatched'})
        self.assertEqual(len(refs), 1)
        self.assertTrue(all(request[2] == '/users/settings' for request in self.service.requests[start:]))
        return views, pages

    def movie_history(self):
        entries = [{'type': 'movie', 'movie': {'ids': {'trakt': ident}, 'title': f'[B]Movie {ident}',
                                                'released': date}}
                   for ident, date in enumerate(('2019-01-01', '2021-01-01', '2020-01-01', None, '2099-01-01'), 1)]
        entries.append({'type': 'person', 'person': {'ids': {'trakt': 12}}})

        def respond(host, method, path):
            if '/items?' in path:
                return 200, entries
            if path.startswith('/sync/playback?'):
                return 200, [{'type': 'movie', 'movie': {'ids': {'trakt': ident}},
                              'progress': 42, 'paused_at': '2022-01-01T00:00:00Z'} for ident in (1, 2)]
            if path == '/users/me/watched/movies':
                return 200, [{'movie': {'ids': {'trakt': 1}}, 'plays': 1}]
        self.service.hook = respond
        return entries

    def assert_single_snapshot(self, screen, start, pages=1):
        paths = ['/users/settings', '/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100']
        for source in ('me/lists/1', 'synthetic-owner/lists/2'):
            paths.extend(f'/users/{source}/items?extended=full&page={page}&limit=100'
                         for page in range(1, pages + 1))
        paths.extend(['/sync/playback?page=1&limit=100', '/users/me/watched/movies'])
        self.assertEqual(self.service.requests[start:], [('api.trakt.tv', 'GET', path, None) for path in paths])
        self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], [(False, False)]))
        return [e for e in screen.events if e[0] == 'search_select']


class MovieProgressTests(MovieFixture):
    def test_overlapping_movie_groups_share_one_order_including_date_ties(self):
        stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rows = []
        for ident in range(60, 0, -1):
            status = ('unknown_date', 'upcoming', 'aired')[ident % 3]
            watched = ident % 5 == 0
            aired = status == 'aired' and not watched
            paused = aired and ident % 2 == 0
            rows.append(dict(kind='movie', id=f'trakt:movie:{ident}', playable=False,
                             watched=watched, pause_checked=True, aired_unwatched=aired,
                             release_status=status, release_at=None if status == 'unknown_date' else stamp,
                             progress=42 if paused else 0, last_played=stamp if paused else None))
        expected = [(key, name, video.trakt_views.movie_filter(rows, key))
                    for key, name in routes.MOVIE_FILTERS.items()]
        with patch.object(video.trakt_views, 'widget_order', wraps=video.trakt_views.widget_order) as order:
            self.assertEqual(video._MovieProgress._groups(rows), expected)
            self.assertEqual(order.call_count, 1)

    def test_compare_movies_preserves_all_widget_filters_and_reads_history_once(self):
        views, _ = self.combined_movie_views()
        self.movie_history()
        expected = []
        for target in views.values():
            ok, widget = self.invoke(target)
            self.assertTrue(ok)
            expected.append(tuple(item.label for _, item, _ in widget.rows))
        self.assertEqual([len(group) for group in expected], [5, 4, 2, 1, 1, 1, 1, 1])
        start = len(self.service.requests)
        answers = [index for group in range(8) for index in (group, 0, -1)] + [-1]
        ok, screen = self.invoke('?action=compare_movies', search_answers=answers)
        self.assertTrue(ok)
        picks = self.assert_single_snapshot(screen, start)
        self.assertIn('unsupported entries skipped', picks[0][1])
        self.assertEqual(picks[0][2], tuple(f'{name} ({len(rows)})'
                                           for name, rows in zip(routes.MOVIE_FILTERS.values(), expected, strict=True)))
        self.assertEqual([e[2] for e in picks[1::3]], [titles + (FIND,) for titles in expected])
        self.assertEqual([e[-1] for e in picks[3::3]], list(range(8)))
        _, _, _, paused, upcoming, watched, unpaused, undated = [' '.join(pair) for pair in screen.details]
        self.assertIn('Unfinished progress: 42%', paused)
        self.assertIn('Upcoming 2099-01-01 UTC', upcoming)
        self.assertIn('Watch status: watched', watched)
        self.assertIn('(B)Movie 3', unpaused)
        self.assertIn('Released 2020-01-01 UTC', unpaused)
        self.assertIn('Date unknown', undated)
        self.assertIn('Watch status: unwatched', undated)
        self.assertNotIn('Unfinished progress', watched + unpaused + undated)
        self.assertNotRegex(repr(screen.details), r'plugin://|synthetic-owner|\[B\]|[a-f0-9]{64}')
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Movie 3', path.read_bytes())

    def test_shutdown_during_group_guard_skips_empty_progress_dialog(self):
        self.service = PagedFramedService(self)
        self.connect_and_choose_lists()
        original = self.service.wall

        def select(screen):
            def shutdown():
                screen.abort = True
                return original()
            clock.side_effect = shutdown

        with patch.object(self.service, 'wall', side_effect=original) as clock:
            ok, screen = self.invoke('?action=compare_movies', search_answers=[5], on_search_select=select)
        self.assertTrue(screen.abort)
        self.assertFalse(ok)
        self.assertEqual(screen.details, [])

    def test_compare_movies_jumps_to_last_page_and_back_without_rereads(self):
        self.service = PagedFramedService(self)
        views, _ = self.combined_movie_views()
        start = len(self.service.requests)
        ok, widget = self.invoke(views['all'])
        self.assertTrue(ok)
        reads = self.service.requests[start:]
        titles = tuple(item.label for _, item, _ in widget.rows)
        self.assertEqual(len(titles), 100)
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=compare_movies', search_answers=[0, 21, 4, 19, 20, 21, -1, 5, -1])
        self.assertTrue(ok)
        self.assertEqual(self.service.requests[start:], reads)
        _, first, jump, last, back, previous, again, groups, after_empty = [
            e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(first[2], titles[:20] + ('Next page', 'Go to page…', FIND))
        self.assertEqual(jump[2][-1], 'Page 5 — 81–100')
        self.assertEqual(last[2], titles[-20:] + ('Previous page', 'Go to page…', FIND))
        self.assertEqual(back[2:], (last[2], 19))
        self.assertEqual(previous[2][:20], titles[60:80])
        self.assertEqual(again[2], last[2])
        self.assertEqual(after_empty[2:], (groups[2], 5))
        self.assertIn(titles[-1], ' '.join(screen.details[0]))
        self.assertIn('No movies in this group', screen.details[1][1])

    def test_compare_movies_invalid_jump_and_stale_selection_stop_before_page_or_details(self):
        self.service = PagedFramedService(self)
        self.combined_movie_views()
        for answers, change in (([0, 21, True], None), ([0, 21, 5], None),
                                ([0, 21, 4], 'choose'), ([0, 1], 'disconnect')):
            def interrupt(screen):
                if sum(e[0] == 'search_select' for e in screen.events) == len(answers) and change:
                    self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
            ok, screen = self.invoke('?action=compare_movies', search_answers=answers, on_search_select=interrupt)
            self.assertFalse(ok)
            self.assertEqual(sum(e[0] == 'search_select' for e in screen.events), len(answers))
            self.assertNotIn('Paged synthetic', repr(screen.details))
            if change:
                self.assertIn('changed', screen.details[0][1])

    def test_compare_movies_failed_or_cancelled_history_hides_all_counts(self):
        self.combined_movie_views()
        for cancel in (False, True):
            def configure(screen):
                def interrupt(host, method, path):
                    if path == '/users/me/watched/movies':
                        screen.cancel = cancel
                        return (200, []) if cancel else (503, {'message': 'private failure'})
                self.service.hook = interrupt
            ok, screen = self.invoke('?action=compare_movies', setup_screen=configure)
            self.assertFalse(ok)
            self.assertEqual(self.service.requests[-1][2], '/users/me/watched/movies')
            self.assertEqual(screen.events.count(('close',)), 1)
            self.assertFalse(any(e[0] == 'search_select' for e in screen.events))
            self.assertEqual(bool(screen.details), not cancel)
            self.assertNotRegex(repr(screen.details), r'Synthetic movie|private failure|Unwatched movies')

    def test_progress_filters_match_on_single_and_combined_pages_and_recheck_details(self):
        views, pages = self.combined_movie_views()
        _, sources = self.invoke('?route=trakt_movie_sources')
        _, choices = self.invoke('?' + urlsplit(sources.rows[0][0]).query)
        single = {routes.parse(urlsplit(url).query)[1]['filter']: (url, item) for url, item, _ in choices.rows}
        watched, pauses = [1], []
        entries = [{'type': 'movie', 'movie': {'ids': {'trakt': i}, 'title': f'Movie {i}',
                                                'released': None if i == 3 else '2020-01-01'}}
                   for i in (1, 2, 3)]
        def respond(host, method, path):
            if '/items?' in path:
                return 200, entries
            if path.startswith('/sync/playback?'):
                return 200, pauses
            if path == '/users/me/watched/movies':
                return 200, [{'movie': {'ids': {'trakt': ident}}, 'plays': 1} for ident in watched]
        self.service.hook = respond
        start = len(self.service.requests)
        saved = []
        for mode, ident in [('watched', 1), ('released_no_pause', 2), ('undated_unwatched', 3)]:
            url, item = single[mode]
            page = dict(item.actions)['Open paged list'][len('Container.Update('):-1]
            for scope in [(url, page), (views[mode], pages[mode])]:
                links = []
                for target in scope:
                    success, movies = self.invoke('?' + urlsplit(target).query)
                    self.assertTrue(success)
                    [(detail, tile, folder)] = movies.rows
                    self.assertFalse(folder)
                    self.assertEqual(tile.label, f'Movie {ident}')
                    self.assertEqual(tile.tag.values['playcount'], int(ident == 1))
                    self.assertEqual(routes.parse(urlsplit(detail).query)[1]['filter'], mode)
                    links.append(detail)
                self.assertEqual(links[0], links[1])
                saved.append(links[0])
                self.assertTrue(self.invoke('?' + urlsplit(links[0]).query)[0])
        watched.clear()
        pauses.append({'type': 'movie', 'movie': {'ids': {'trakt': 2}}, 'progress': 40,
                       'paused_at': '2021-01-01T00:00:00Z'})
        entries[2]['movie']['released'] = '2020-01-01'
        for detail in saved:
            success, screen = self.invoke('?' + urlsplit(detail).query)
            self.assertFalse(success)
            self.assertNotIn('Movie ', repr(screen.details))
        self.assertTrue(all(method == 'GET' for _, method, _, _ in self.service.requests[start:]))

    def test_combined_movies_share_one_history_read_and_recheck_saved_details(self):
        views, _ = self.combined_movie_views()
        watched = [10]
        def respond(host, method, path):
            if path.startswith('/users/synthetic-owner/lists/2/items?'):
                return 200, [{'type': 'movie', 'movie': {'ids': {'trakt': 10}, 'title': 'Synthetic movie'}},
                             {'type': 'movie', 'movie': {'ids': {'trakt': 12}, 'title': 'Liked only',
                                                        'released': '2020-01-01'}}]
            if path.startswith('/sync/playback?'):
                return 200, [{'type': 'movie', 'movie': {'ids': {'trakt': 12}}, 'progress': 42,
                              'paused_at': '2021-05-01T00:00:00Z'}]
            if path == '/users/me/watched/movies':
                return 200, [{'movie': {'ids': {'trakt': ident}}, 'plays': 1} for ident in watched]
            return None
        self.service.hook = respond
        start = len(self.service.requests)
        success, movies = self.invoke(views['all'])
        self.assertTrue(success)
        paths = [urlsplit(req[2]).path for req in self.service.requests[start:]]
        for path in ('/users/me/lists/1/items', '/users/synthetic-owner/lists/2/items',
                     '/sync/playback', '/users/me/watched/movies'):
            self.assertEqual(paths.count(path), 1)
        self.assertEqual([(item.tag.values['ids'][0]['trakt'], item.tag.values['playcount'], folder)
                          for _, item, folder in movies.rows], [('12', 0, False), ('10', 1, False)])
        self.assertFalse(any(event[0] in {'confirm', 'open'} for event in movies.events))
        success, unfinished = self.invoke(views['unfinished'])
        self.assertTrue(success)
        [(detail, item, _)] = unfinished.rows
        self.assertIn('42%', item.tag.values['plot'])
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_combined_details')
        self.assertEqual(params['filter'], 'unfinished')
        self.assertNotIn('Liked', detail)
        success, info = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('42%', info.details[-1][1])
        watched.append(12)
        success, stale = self.invoke('?' + urlsplit(detail).query)
        self.assertFalse(success)
        self.assertNotIn('Liked only', str(stale.details))
        success, empty = self.invoke(views['unfinished'])
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.assertEqual(empty.ends, [(True, False)])
        self.assertTrue(all(req[1] == 'GET' for req in self.service.requests[start:]))

    def test_combined_movie_page_requires_complete_lists_and_recovers_after_failure(self):
        self.service = PagedFramedService(self)
        views, pages = self.combined_movie_views()
        page = pages['released_unwatched']
        success, first = self.invoke('?' + urlsplit(page).query)
        self.assertTrue(success)
        self.assertEqual(len(first.rows), 21)
        success, movies = self.invoke(views['released_unwatched'])
        self.assertTrue(success)
        self.assertEqual(len(movies.rows), 100)
        command = dict(movies.rows[0][1].actions)['Open paged list']
        self.assertEqual(command, 'Container.Update(' + page + ')')
        self.service.fail_later_page = True
        before = len(self.service.requests)
        success, failed = self.invoke('?' + urlsplit(page).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends, [(False, False)])
        self.assertFalse(any('/watched/' in req[2] or '/sync/' in req[2]
                             for req in self.service.requests[before:]))
        self.service.fail_later_page = False
        self.service.elapsed += 120
        success, recovered = self.invoke('?' + urlsplit(page).query)
        self.assertTrue(success)
        self.assertEqual([url for url, _, _ in recovered.rows[:-1]],
                         [url for url, _, _ in movies.rows[:20]])
        self.assertEqual(recovered.rows[-1][1].label, 'Next page')

    def test_movie_progress_route_runs_in_own_video_profile_without_playback(self):
        self.connect_and_choose_lists()
        original = self.service.respond
        def respond(host, method, path, body, headers):
            if path == '/users/me/watched/movies':
                return 200, []
            return original(host, method, path, body, headers)
        self.service.respond = respond
        start = len(self.service.requests)
        success, sources = self.invoke('?route=trakt_movie_sources')
        self.assertTrue(success)
        success, choices = self.invoke('?' + urlsplit(sources.rows[0][0]).query)
        self.assertTrue(success)
        self.assertEqual(len(choices.rows), 8)
        self.assertFalse(any('/watched/' in row[2] or '/sync/playback' in row[2]
                             for row in self.service.requests[start:]))
        success, movies = self.invoke('?' + urlsplit(choices.rows[0][0]).query)
        self.assertTrue(success)
        self.assertEqual(len(movies.rows), 1)
        self.assertEqual(movies.rows[0][1].tag.values['playcount'], 0)
        self.assertIn('filter=all', movies.rows[0][0])
        self.assertTrue(all(row[1] == 'GET' for row in self.service.requests[start:]))
        self.assertFalse(any(event[0] in {'confirm', 'open'} for event in movies.events))
        # A fresh invocation resolves the saved account-bound route, not an old in-memory result.
        self.assertTrue(self.invoke('?' + urlsplit(choices.rows[0][0]).query)[0])


class MovieFindTests(MovieFixture):
    """Search only the loaded group, without refreshing history or saving a query."""

    def test_find_literal_title_in_unwatched_group_preserves_order_and_detail(self):
        self.connect_and_choose_lists()
        rows = self.movie_history()
        for index in (0, 1, 2):
            rows[index]['movie']['title'] = f'Straße [CR] + {index}'
        start = len(self.service.requests)
        # Movie 0 is watched. Movie 1 has a pause. Movie 2 has none.
        ok, screen = self.invoke('?action=compare_movies', search_text='  STRASSE [cr] +  ',
                                 search_answers=[1, 4, 1, 0, -1, -1, -1])
        self.assertTrue(ok)
        groups, page, matches, second, first, back, restored = self.assert_single_snapshot(screen, start)
        labels = ('Straße (CR) + 1', 'Straße (CR) + 2', 'Change search…')
        self.assertEqual(matches[1:], ('Matching movies — page 1', labels, 0))
        self.assertEqual(second[2:], (matches[2], 1))
        self.assertEqual(first, matches)
        self.assertEqual(back[1:], (page[1], page[2], 4))
        self.assertEqual(restored[2:], (groups[2], 1))
        unpaused, paused = [body for _, body in screen.details]
        self.assertEqual(unpaused.splitlines()[0], matches[2][1])
        self.assertIn('Watch status: unwatched', unpaused)
        self.assertNotIn('Unfinished progress', unpaused)
        self.assertIn('Unfinished progress: 42%', paused)
        self.assertNotIn('STRASSE', repr((screen.events, screen.details)))
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'strasse', path.read_bytes().lower())

    def test_find_returns_to_the_original_page_after_opening_a_later_match(self):
        self.service = PagedFramedService(self)
        self.connect_and_choose_lists()
        start = len(self.service.requests)
        # From group page two, jump to the final page of matches and inspect its last title.
        ok, screen = self.invoke('?action=compare_movies', search_text='paged',
                                 search_answers=[0, 20, 23, 21, 4, 19, -1, -1, -1])
        self.assertTrue(ok)
        _, first, second, results, jump, last, detail, back, _ = self.assert_single_snapshot(screen, start, pages=2)
        self.assertEqual(second[2][-1], FIND)
        self.assertEqual(results[2], first[2][:-1] + ('Change search…',))
        self.assertEqual(jump[2][-1], 'Page 5 — 81–100')
        self.assertEqual(last[2][19:], ('Paged synthetic 100', 'Previous page', 'Go to page…', 'Change search…'))
        self.assertEqual(detail[2:], (last[2], 19))
        self.assertIn(last[2][19], screen.details[0][1])
        self.assertEqual(back[1:], (second[1], second[2], 23))

    def test_find_blank_or_no_match_restores_focus_and_rejects_invalid_input(self):
        self.connect_and_choose_lists()
        self.movie_history()
        for query in ('', '  ', '.*', '2021', 'private\ntext', 'x' * 129):
            with self.subTest(query=query):
                start = len(self.service.requests)
                ok, screen = self.invoke('?action=compare_movies', search_text=query, search_answers=[0, 5, -1, -1, -1])
                picks = self.assert_single_snapshot(screen, start)
                prompt, = [e[1] for e in screen.events if e[0] == 'input']
                self.assertIn('local', prompt)
                if '\n' in query or len(query) > 128:
                    self.assertFalse(ok)
                    self.assertEqual(len(picks), 2)
                    self.assertNotIn(query, repr(screen.details))
                    continue
                self.assertTrue(ok)
                _, page, *miss, back, _ = picks
                self.assertEqual(back[1:], (page[1], page[2], 5))
                self.assertEqual(screen.details, [])
                if query.strip():
                    self.assertIn('No matching movies', miss[0][2][0])
                    self.assertEqual(miss[0][2][1], 'Change search…')
                else:
                    self.assertEqual(miss, [])

    def test_find_interrupted_keyboard_never_shows_matches(self):
        self.connect_and_choose_lists()
        self.movie_history()
        for change in ('abort', 'choose', 'disconnect'):
            with self.subTest(change=change):
                def interrupt(screen):
                    if change == 'abort':
                        screen.abort = True
                    else:
                        self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

                ok, screen = self.invoke('?action=compare_movies', search_text='movie',
                                         search_answers=[0, 5], on_search_input=interrupt)
                self.assertFalse(ok)
                self.assertEqual([e[0] for e in screen.events if e[0] in ('input', 'search_select')],
                                 ['search_select', 'search_select', 'input'])
                if change == 'abort':
                    self.assertEqual(screen.details, [])
                else:
                    self.assertIn('changed', screen.details[0][1])

    def test_change_search_after_miss_and_later_page_reuses_full_group(self):
        self.service = PagedFramedService(self)
        self.connect_and_choose_lists()
        start = len(self.service.requests)
        replacements = iter(('PaGeD', '  ', 'sYnThEtIc 00'))

        def replace_input(screen):
            screen.input = lambda heading: next(replacements)

        # Original group page 2, miss, 100 matches, last page, cancel a
        # change, then find across the whole group and inspect one title.
        ok, screen = self.invoke('?action=compare_movies', search_text='Private absent title',
                                 search_answers=[0, 20, 23, 1, 21, 4, 22, 22, 0, -1, -1, -1],
                                 on_search_input=replace_input)
        self.assertTrue(ok)
        picks = self.assert_single_snapshot(screen, start, pages=2)
        _, _, parent, miss, _, _, last, cancelled, fresh, detail, back, _ = picks
        self.assertIn('No matching movies', miss[2][0])
        self.assertEqual(cancelled[1:], (last[1], last[2], 22))
        self.assertEqual(cancelled[2][-1], 'Change search…')
        self.assertEqual(fresh[1], 'Matching movies — page 1')
        self.assertEqual(fresh[3], 0)
        self.assertIn('Paged synthetic 001', fresh[2])
        self.assertEqual(fresh, detail)
        self.assertIn(fresh[2][0], screen.details[0][1])
        self.assertEqual(back[1:], (parent[1], parent[2], 23))
        for query in ('Private absent title', 'PaGeD', 'sYnThEtIc 00'):
            self.assertNotIn(query, repr((screen.events, screen.details)))
            for path in self.profile.rglob('*'):
                if path.is_file():
                    self.assertNotIn(query.encode(), path.read_bytes())
