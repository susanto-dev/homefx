"""Choose, verify, replace and clear saved lists across account changes."""
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests, VideoScreen, video, routes


class ListSelectionTests(DevelopmentVideoTests):
    def test_widget_picker_reaches_saved_show_terminal_and_reopens_after_restart(self):
        self.invoke('?action=connect')
        self.invoke('?action=choose')
        start = len(self.service.requests)
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        self.assertEqual(len(self.service.requests), start)
        show_source = next(target for target, _, _ in menu.rows if 'route=trakt_show_sources' in target)
        success, lists = self.invoke('?' + urlsplit(show_source).query)
        self.assertTrue(success)
        success, shows = self.invoke('?' + urlsplit(lists.rows[0][0]).query)
        self.assertTrue(success)
        self.assertEqual(len(shows.rows), 1)
        success, views = self.invoke('?' + urlsplit(shows.rows[0][0]).query)
        self.assertTrue(success)
        self.assertEqual(len(views.rows), 5)
        self.assertFalse(any('/progress/' in row[2] or '/sync/playback' in row[2]
                             for row in self.service.requests[start:]))
        target = next(target for target, _, _ in views.rows if 'route=trakt_show_unwatched' in target)
        # Every invoke constructs a new runtime from the same persisted selection.
        for _ in range(2):
            success, episodes = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            self.assertEqual(len(episodes.rows), 1)
            self.assertEqual(episodes.rows[0][1].tag.values['episode'], 1)
            self.assertFalse(any(event[0] in {'confirm', 'open'} for event in episodes.events))
        progress = {routes.parse(urlsplit(url).query)[1]['view']: url
                    for url, _, _ in views.rows if 'route=trakt_show_progress' in url}
        self.assertEqual(set(progress), {'continue', 'next', 'upcoming'})
        for view, url in progress.items():
            for _ in range(2):
                success, rows = self.invoke('?' + urlsplit(url).query)
                self.assertTrue(success)
                self.assertEqual(len(rows.rows), 1 if view == 'next' else 0)
                if rows.rows:
                    self.assertEqual(rows.rows[0][1].tag.values['episode'], 1)
                    self.assertIn('route=trakt_episode_details', rows.rows[0][0])
                self.assertFalse(any(event[0] in {'confirm', 'open'} for event in rows.events))
        self.assertTrue(all(row[1] == 'GET' for row in self.service.requests[start:]))
        self.invoke('?action=disconnect')
        for stale_target in [target, *progress.values()]:
            success, stale = self.invoke('?' + urlsplit(stale_target).query)
            self.assertFalse(success)
            self.assertEqual(stale.rows, [])

    def test_abort_during_local_confirmation_does_not_open_storage(self):
        for action in ('probe', 'status'):
            self.assertFalse(self.invoke('?action=' + action, abort_on_consent=True)[0])
        self.assertEqual(self.paths, [])
        self.assertEqual(self.factories, [])
        self.assertFalse(self.profile.exists())

    def choose_with_warning(self, answer, *, confirm=True, during_confirmation=None, abort=False):
        def setup(screen):
            screen.answer = answer
            ask = screen.yesno

            def yesno(*args):
                # The first confirmation consents only to loading the choices.
                if any(event[0] == 'select' for event in screen.events):
                    if during_confirmation is not None:
                        during_confirmation()
                    screen.confirm = confirm
                    screen.abort = abort
                return ask(*args)

            screen.yesno = yesno

        start = len(self.service.requests)
        success, screen = self.invoke('?action=choose', setup_screen=setup)
        self.assertIs(success, not abort)
        if during_confirmation is None:
            self.assertEqual([(method, urlsplit(path).path) for _, method, path, _ in self.service.requests[start:]],
                             [('GET', '/users/settings'), ('GET', '/users/me/lists'), ('GET', '/users/likes/lists')])
        consent, *prompts = [event[2] for event in screen.events if event[0] == 'confirm']
        self.assertIn('Read your personal and liked Trakt lists', consent)
        self.assertNotRegex(str((prompts, screen.details)).lower(), r'synthetic|trakt-list|plugin://|[a-f0-9]{64}')
        if abort:
            self.assertEqual(screen.details, [])
            self.assertEqual(screen.ends, [(False, False)])
            return prompts, None
        return prompts, screen.details[-1][1]

    def test_duplicate_choice_labels_show_saved_order_without_renaming_titles(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        start = len(self.service.requests)
        name = '[B]Synthetic pair[/B]'
        display = '(B)Synthetic pair(/B)'

        def duplicates(host, method, path):
            if path.startswith('/users/me/lists?'):
                # A provider name can itself imitate a saved position.
                return 200, [{'ids': {'trakt': 1}, 'name': name}, {'ids': {'trakt': 3}, 'name': 'List 2 — ' + name}]
            if path.startswith('/users/likes/lists?'):
                return 200, [{'list': {'ids': {'trakt': 2}, 'name': name,
                                       'user': {'ids': {'slug': 'synthetic-owner'}}}}]

        self.service.hook = duplicates
        pickers = []
        select = VideoScreen.multiselect

        def capture(screen, title, labels, preselect):
            pickers.append((list(labels), list(preselect)))
            return select(screen, title, labels, preselect)

        with patch.object(VideoScreen, 'multiselect', capture):
            self.assertFalse(self.choose_with_warning([2, 0])[0])
            self.assertFalse(self.choose_with_warning(None)[0])
            prompts, _ = self.choose_with_warning([], confirm=False)
            self.assertEqual(len(prompts), 1)
        misleading = 'Personal — List 2 — ' + display
        unsaved = ['Personal — ' + display, misleading, 'Liked — ' + display]
        saved = ['List 2 — Personal — ' + display, misleading, 'List 1 — Liked — ' + display]
        self.assertEqual(pickers, [(unsaved, []), (saved, [0, 2]), (saved, [0, 2])])
        _, sources = self.invoke('?route=trakt_sources')
        self.assertEqual([item.label for _, item, _ in sources.rows],
                         ['List 1 — ' + display, 'List 2 — ' + display])
        for (url, _, _), owner in zip(sources.rows, ('synthetic-owner/lists/2', 'me/lists/1'), strict=True):
            self.assertNotRegex(url, r'Synthetic|Personal|Liked|List')
            ok, titles = self.invoke('?' + urlsplit(url).query)
            self.assertTrue(ok)
            self.assertEqual([item.label for _, item, _ in titles.rows], ['Synthetic movie', 'Synthetic show'])
            self.assertEqual(urlsplit(self.service.requests[-1][2]).path, '/users/' + owner + '/items')
        self.assertTrue(all(method == 'GET' and body is None for _, method, _, body in self.service.requests[start:]))

    def test_source_pickers_number_display_collisions_and_keep_urls_across_reorder_and_rename(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        names = ['[B]Straße films', 'Independent', 'Watch later']

        def lists(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': i}, 'name': name} for i, name in enumerate(names, 1)]
            if path.startswith('/users/likes/lists?'):
                return 200, []

        def folders(route, labels):
            start = len(self.service.requests)
            ok, screen = self.invoke('?route=' + route)
            self.assertTrue(ok)
            self.assertFalse(screen.details)
            self.assertEqual([item.label for _, item, _ in screen.rows], labels)
            self.assertTrue(all(folder for _, _, folder in screen.rows))
            urls = [url for url, _, _ in screen.rows]
            self.assertEqual(len(set(urls)), 3)
            self.assertNotRegex(repr(urls), r'films|Independent|Watch|List|trakt-list')
            self.assert_catalogue_reads(start)
            self.assertEqual([urlsplit(r[2]).path for r in self.service.requests[start:]],
                             ['/users/settings', '/users/me/lists', '/users/likes/lists'])
            return urls

        self.service.hook = lists
        self.choose_with_warning([0, 1, 2])
        routes = ('trakt_sources', 'trakt_browse_sources', 'trakt_movie_sources', 'trakt_show_sources')
        unique = ['(B)Straße films', 'Independent', 'Watch later']
        saved = {route: folders(route, unique) for route in routes}

        # Different names on Trakt, indistinguishable after Kodi escaping, folding and spacing.
        names[2] = '(b)STRASSE  films'
        self.choose_with_warning([2, 0, 1])
        for route in routes:
            with self.subTest(route=route):
                expected = ['List 1 — (b)STRASSE  films', 'List 2 — (B)Straße films', 'List 3 — Independent']
                self.assertEqual(folders(route, expected), [saved[route][i] for i in (2, 0, 1)])
        names[2] = 'Watch later'
        for route in routes:
            self.assertEqual(folders(route, [unique[i] for i in (2, 0, 1)]),
                             [saved[route][i] for i in (2, 0, 1)])
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Independent', path.read_bytes())

    def test_check_lists_requires_explicit_consent_before_storage_or_network(self):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        [(target, folder)] = [(url, folder) for url, item, folder in menu.rows
                              if item.label == 'Check saved lists (reads Trakt list names)']
        self.assertEqual((target, folder), ('plugin://' + video.ADDON_ID + '/?action=check_lists', False))
        for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
            ok, screen = self.invoke('?action=check_lists', **kwargs)
            self.assertFalse(ok)
            [(kind, _, prompt)] = screen.events
            self.assertEqual(kind, 'confirm')
            self.assertIn('Trakt', prompt)
            self.assertIn('No titles or watch history', prompt)
            self.assertEqual((screen.details, screen.ends), ([], [(False, False)]))
        self.assert_no_account_access()

    def test_check_lists_reports_saved_positions_without_saving_or_substituting_names(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        def directory(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': key}, 'name': 'Private collection'} for key in personal]
        self.service.hook = directory
        personal = [3601, 3602, 3603]

        def report():
            start = len(self.service.requests)
            with patch('resources.lib.trakt_preferences.AccountPreferences.save') as save:
                ok, screen = self.invoke('?action=check_lists')
                save.assert_not_called()
            self.assertTrue(ok)
            self.assert_search_list_reads(start)
            self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], [(False, False)]))
            self.assertFalse(any(event[0] in {'select', 'search_select'} for event in screen.events))
            self.assertNotRegex(repr((screen.details, screen.events)).lower(),
                                r'private collection|synthetic|360[1-4]|trakt-list|plugin://|[a-f0-9]{64}')
            self.assertNotIn(str(self.profile), repr(screen.details))
            [(_, message)] = screen.details
            return message

        self.assertIn('No saved lists. Use Choose personal or liked lists first.', report())
        self.choose_with_warning([2, 3, 0])
        saved = [url for url, _, _ in self.invoke('?route=trakt_sources')[1].rows]
        self.assertEqual(len(saved), 3)
        all_found = report()
        self.assertIn('Saved lists: 3\nFound: 3\nPersonal: 2\nLiked: 1', all_found)
        self.assertIn('All saved lists found', all_found)
        # The two missing personal lists share names with both a new and an unselected list.
        personal = [3602, 3604]
        missing = report()
        self.assertIn('Saved lists: 3\nFound: 1\nPersonal: 0\nLiked: 1', missing)
        self.assertIn('Missing saved positions: 1, 3', missing)
        self.assertIn('Keep your choices', missing)
        personal = [3603, 3602, 3601]
        self.assertEqual(report(), all_found)
        self.assertEqual([url for url, _, _ in self.invoke('?route=trakt_sources')[1].rows], saved)

    def test_check_lists_revalidates_locally_even_if_the_index_was_not_cached(self):
        self.connect_and_choose_lists()
        start = len(self.service.requests)
        with patch('resources.lib.trakt_library.MemoryCache.put', return_value=None):
            ok, screen = self.invoke('?action=check_lists')
        self.assertTrue(ok)
        self.assertIn('All saved lists found', screen.details[0][1])
        self.assert_search_list_reads(start)

    def test_check_lists_suppresses_positions_if_final_monitor_probe_changes_selection(self):
        self.connect_and_choose_lists()

        def setup(screen):
            initial_probe = screen.abortRequested

            def reorder():
                screen.abortRequested = initial_probe
                self.choose_with_warning([1])
                return False

            def after_close():
                # First poll checks shutdown after cleanup, second precedes display.
                def first_probe():
                    screen.abortRequested = reorder
                    return False
                screen.abortRequested = first_probe

            screen.on_close = after_close

        ok, screen = self.invoke('?action=check_lists', setup_screen=setup)
        self.assertFalse(ok)
        [(_, message)] = screen.details
        self.assertIn('changed', message)
        self.assertNotIn('Saved lists:', message)

    def test_check_lists_suppresses_counts_after_selection_change_or_disconnect(self):
        self.catalogue_fixture()
        for change in ('?action=choose', '?action=disconnect'):
            def configure(screen):
                screen.on_close = lambda: self.invoke(change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))
            ok, screen = self.invoke('?action=check_lists', setup_screen=configure)
            self.assertFalse(ok)
            self.assertEqual(screen.events.count(('close',)), 1)
            [(_, message)] = screen.details
            self.assertIn('changed', message)
            self.assertNotIn('Saved lists:', message)

    def test_check_lists_cancel_and_index_failure_never_report_partial_counts(self):
        self.catalogue_fixture()
        for cancel in (True, False):
            start = len(self.service.requests)
            ok, screen = self.invoke('?action=check_lists', setup_screen=self.interrupted_list_index(cancel))
            self.assertFalse(ok)
            self.assert_search_list_reads(start)
            self.assertEqual(screen.events.count(('close',)), 1)
            self.assertEqual(bool(screen.details), not cancel)
            self.assertNotRegex(repr(screen.details), r'private upstream|Synthetic|Saved lists:|Missing saved')

    def test_missing_list_cancellation_preserves_saved_widget_until_explicit_replacement(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        prompts, message = self.choose_with_warning([0, 1])
        self.assertFalse(prompts)
        self.assertIn('choices saved', message)
        _, sources = self.invoke('?route=trakt_sources')
        personal, liked = ['?' + urlsplit(url).query for url, _, _ in sources.rows]

        def missing(host, method, path):
            if path.startswith('/users/likes/lists?'):
                return 200, []

        original = self.service.hook
        for confirm in (False, 1, True):
            self.service.hook = missing
            prompts, message = self.choose_with_warning([0], confirm=confirm)
            [prompt] = prompts
            self.assertIn('Replace saved list choices?', prompt)
            self.assertIn('Previously saved: 2. Missing from this lookup: 1. New selection: 1.', prompt)
            self.assertIn('choices saved' if confirm is True else 'Cancelled', message)
            self.service.hook = original
            self.assertTrue(self.invoke(personal)[0])
            self.assertEqual(self.invoke(liked)[0], confirm is not True)

    def test_clear_needs_confirmation_but_cancel_and_normal_edit_do_not_prompt(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.assertFalse(self.choose_with_warning([0, 1])[0])
        self.assertFalse(self.choose_with_warning([1])[0])
        self.assertFalse(self.choose_with_warning(None)[0])
        _, sources = self.invoke('?route=trakt_sources')
        [(target, _, _)] = sources.rows
        query = '?' + urlsplit(target).query
        for confirm, abort in ((False, False), (True, True), (True, False)):
            prompts, message = self.choose_with_warning([], confirm=confirm, abort=abort)
            [prompt] = prompts
            self.assertIn('Clear all saved list choices?', prompt)
            self.assertIn('Previously saved: 1. Missing from this lookup: 0. New selection: 0.', prompt)
            saved = confirm and not abort
            if not abort:
                self.assertIn('choices saved' if saved else 'Cancelled', message)
            self.assertEqual(self.invoke(query)[0], not saved)

    def test_shutdown_during_account_check_after_clear_confirmation_keeps_rows(self):
        self.connect_and_choose_lists()
        original_clock = self.service.wall

        def setup(screen):
            screen.answer = []

            def clock():
                if sum(event[0] == 'confirm' for event in screen.events) == 2:
                    screen.abort = True
                return original_clock()

            wall.side_effect = clock

        with patch.object(self.service, 'wall') as wall:
            success, screen = self.invoke('?action=choose', setup_screen=setup)
        self.assertTrue(screen.abort)
        self.assertFalse(success)
        self.assertEqual(screen.details, [])
        _, sources = self.invoke('?route=trakt_sources')
        self.assertEqual(len(sources.rows), 2)

    def test_reorder_during_picker_skips_stale_choices_and_clear_prompt(self):
        self.connect_and_choose_lists()
        for callback, order in [('on_close', [1, 0]), ('on_select', [0, 1])]:
            with self.subTest(callback=callback):
                def setup(screen):
                    screen.answer = []
                    setattr(screen, callback, lambda: self.choose_with_warning(order))

                _, screen = self.invoke('?action=choose', setup_screen=setup)
                events = [event[0] for event in screen.events]
                self.assertEqual(events.count('select'), int(callback == 'on_select'))
                self.assertEqual(events.count('confirm'), 1)  # Read consent only.
                self.assertIn('changed', screen.details[0][1])

    def test_disconnect_in_final_confirmation_probe_skips_clear_prompt(self):
        self.connect_and_choose_lists()
        original = video._ListChoices.__init__

        def setup(adapter, library, dialog, cancelled):
            def disconnect():
                adapter._cancelled = cancelled
                self.invoke('?action=disconnect')
                return cancelled()

            original(adapter, library, dialog, disconnect)

        with patch.object(video._ListChoices, '__init__', setup):
            _, screen = self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', []))
        self.assertEqual([e[0] for e in screen.events].count('confirm'), 1)
        self.assertIn('changed', screen.details[0][1])

    def test_clear_cannot_overwrite_a_newer_choice_or_cross_account_replacement(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        self.choose_with_warning([0, 1])
        _, sources = self.invoke('?route=trakt_sources')
        personal, liked = ['?' + urlsplit(url).query for url, _, _ in sources.rows]

        def switch_account():
            self.invoke('?action=disconnect')
            self.service.account = 'b'
            self.invoke('?action=connect')
            self.choose_with_warning([0])

        for change in (lambda: self.choose_with_warning([1]), switch_account):
            prompts, message = self.choose_with_warning([], during_confirmation=change)
            self.assertEqual(len(prompts), 1)
            self.assertIn('changed', message)
            if change is switch_account:
                self.assertFalse(self.invoke(liked)[0])
                _, updated = self.invoke('?route=trakt_sources')
                [(url, _, _)] = updated.rows
                self.assertNotEqual('?' + urlsplit(url).query, personal)
            else:
                self.assertFalse(self.invoke(personal)[0])
                self.assertTrue(self.invoke(liked)[0])

    def test_real_factory_login_choice_widget_restart_and_disconnect(self):
        _, screen = self.invoke('?action=connect')
        self.assertIn('Connection: authorized.', screen.details[-1][1])
        self.assertTrue(self.invoke('?action=choose')[0])
        success, sources = self.invoke('?route=trakt_sources')
        self.assertTrue(success)
        self.assertEqual(len(sources.rows), 2)
        source = sources.rows[0][0]
        self.assertTrue(source.startswith('plugin://' + video.ADDON_ID + '/'))
        success, listing = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        self.assertTrue(listing.rows)
        self.assertFalse(any(event[0] in {'confirm', 'open'} for event in listing.events))
        for target, item, _ in listing.rows:
            self.assertTrue(target.startswith('plugin://' + video.ADDON_ID + '/'))
            self.assertTrue(item.art)
            self.assertTrue(all('plugin://plugin.video.homefx/?' not in command for _, command in item.actions))
        # Open show seasons and episodes through actual candidate-generated URLs.
        show = next(row[0] for row in listing.rows if 'trakt_seasons' in row[0])
        success, seasons = self.invoke('?' + urlsplit(show).query)
        self.assertTrue(success)
        self.assertTrue(seasons.rows)
        success, episodes = self.invoke('?' + urlsplit(seasons.rows[0][0]).query)
        self.assertTrue(success)
        self.assertTrue(episodes.rows)
        before = len(self.service.requests)
        _, disconnected = self.invoke('?action=disconnect')
        self.assertIn('Connection: disconnected.', disconnected.details[-1][1])
        self.assertEqual(len(self.service.requests), before)
        self.assertFalse(self.invoke('?' + urlsplit(source).query)[0])
        self.assertEqual(len(self.service.requests), before)
        self.assertEqual((self.program / 'sentinel').read_bytes(), b'synthetic unrelated profile')
        self.assertEqual(routes.url('trakt_sources'), 'plugin://plugin.video.homefx/?route=trakt_sources')
