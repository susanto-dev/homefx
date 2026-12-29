"""Choose saved lists, find them by name and search within one list."""
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests, PagedFramedService, video, routes


class ListChoiceTests(DevelopmentVideoTests):
    def interrupt_choice(self, callback):
        self.connect_and_choose_lists()

        def interrupt(screen):
            screen.answer = []
            setattr(screen, callback, lambda: self.invoke('?action=disconnect'))

        _, screen = self.invoke('?action=choose', setup_screen=interrupt)
        self.assertIn('changed', screen.details[0][1])
        self.assertEqual(screen.events.count(('close',)), 1)
        return [event[0] for event in screen.events]

    def test_disconnect_during_progress_cleanup_never_opens_old_list_picker(self):
        events = self.interrupt_choice('on_close')
        self.assertNotIn('select', events)

    def test_disconnect_in_picker_skips_clear_confirmation_for_old_account(self):
        events = self.interrupt_choice('on_select')
        self.assertIn('select', events)
        self.assertEqual(events.count('confirm'), 1)  # Only the initial read consent.


class ListSearchTests(DevelopmentVideoTests):
    def test_search_menu_and_input_cancellation_need_no_config_profile_or_network(self):
        (self.install / 'resources/development.json').unlink()
        success, menu = self.invoke()
        self.assertTrue(success)
        actions = {item.label: (target, folder) for target, item, folder in menu.rows
                   if item.label.startswith(('Search ', 'Find '))}
        self.assertEqual(actions, {
            'Find in Continue watching (reads Trakt history)': (
                'plugin://' + video.ADDON_ID + '/?action=find_continue', False),
            'Find saved list by name (local match)': ('plugin://' + video.ADDON_ID + '/?action=find_list', False),
            'Search movies (Trakt metadata)': ('plugin://' + video.ADDON_ID + '/?action=search_movies', False),
            'Search shows (Trakt metadata)': ('plugin://' + video.ADDON_ID + '/?action=search_shows', False),
            'Search one saved list (local match)': ('plugin://' + video.ADDON_ID + '/?action=search_list', False),
            'Search selected lists (local match)': ('plugin://' + video.ADDON_ID + '/?action=search_catalogue', False),
        })
        for action in ('search_movies', 'search_shows', 'search_catalogue', 'search_list', 'find_list'):
            for text in ('', '   ', 'x' * 129, 'synthetic\x00query'):
                with self.subTest(action=action, valid=not text.strip()):
                    success, screen = self.invoke('?action=' + action, search_text=text)
                    self.assertFalse(success)
                    self.assertEqual(screen.ends, [])
                    self.assertEqual(screen.rows, [])
                    self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
                    if not text.strip():
                        self.assertEqual(screen.details, [])
        self.assert_no_account_access()

    def test_find_list_distinguishes_no_selection_no_match_and_unavailable_navigation(self):
        ok, screen = self.invoke('?action=find_list', search_text='private', navigation=False)
        self.assertFalse(ok)
        self.assertFalse(any(event[0] == 'input' for event in screen.events))
        self.assertEqual((self.paths, self.factories, self.service.requests), ([], [], []))
        self.assertTrue(self.invoke('?action=connect')[0])
        for selected, message in ((False, 'No saved lists'), (True, 'No matching saved lists')):
            if selected:
                self.assertTrue(self.invoke('?action=choose')[0])
            start = len(self.service.requests)
            ok, screen = self.invoke('?action=find_list', search_text='Private absent name')
            self.assertTrue(ok)
            self.assert_search_list_reads(start)
            choices = [e for e in screen.events if e[0] == 'search_select']
            if selected:
                self.assertEqual([e[1:] for e in choices], [(message, ('Change search',), 0)])
                self.assertEqual(screen.details, [])
            else:
                self.assertIn(message, screen.details[0][1])
                self.assertEqual(choices, [])
            self.assertNotIn('Private absent name', repr((screen.events, screen.details)))
            self.assertEqual(screen.folders, [])
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'private absent name', path.read_bytes().lower())

    def test_find_list_reopens_each_existing_folder_only_after_explicit_choice(self):
        self.catalogue_fixture()
        for choice, route in enumerate(('trakt_browse_sources', 'trakt_show_sources', 'trakt_movie_sources')):
            with self.subTest(route=route):
                ok, sources = self.invoke('?route=' + route)
                self.assertTrue(ok)
                expected = sources.rows[1][0]
                start = len(self.service.requests)
                ok, screen = self.invoke('?action=find_list', search_text='  LiKeD  ', search_answers=[0, choice])
                self.assertTrue(ok)
                self.assert_search_list_reads(start)
                matches, actions = [e for e in screen.events if e[0] == 'search_select']
                self.assertEqual(matches[2], ('List 2 — Synthetic liked a', 'Change search'))
                self.assertEqual(actions[2], ('Browse titles (20 per page)', 'Browse shows',
                                              'Movie progress views (reads Trakt history)'))
                self.assertEqual((screen.rows, screen.ends, screen.details, screen.folders), ([], [], [], [expected]))
                self.assertNotIn('LiKeD', repr((screen.events, screen.folders)))
                start = len(self.service.requests)
                ok, opened = self.invoke('?' + urlsplit(screen.folders[0]).query)
                self.assertTrue(ok)
                self.assert_search_list_reads(start, 'synthetic-owner/lists/2' if choice != 2 else None)
                if choice == 2:
                    filters = {routes.parse(urlsplit(url).query)[1]['filter'] for url, _, _ in opened.rows}
                    self.assertEqual(filters, set(routes.MOVIE_FILTERS))
                else:
                    self.assertEqual(len(opened.rows), 2 if choice == 0 else 1)
                    self.assertTrue(any('Twin + Moon' in item.label for _, item, _ in opened.rows))

    def test_find_list_keeps_saved_positions_back_focus_and_literal_private_match(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        names = ['[B]Straße+Films', 'Straße Films', '[B]Straße+Films', 'Unselected Straße+Films']
        def directory(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': i}, 'name': name} for i, name in enumerate(names, 1)]
        self.service.hook = directory
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [2, 1, 0]))[0])
        expected = self.invoke('?route=trakt_browse_sources')[1].rows[0][0]
        query = 'STRASSE+Fi'
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=find_list', search_text=query, search_answers=[1, -1, 0, 0])
        self.assertTrue(ok)
        self.assert_search_list_reads(start)
        first, _, back, _ = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(first[2], ('List 1 — (B)Straße+Films', 'List 3 — (B)Straße+Films', 'Change search'))
        self.assertEqual(back[2:], (first[2], 1))
        self.assertEqual(screen.folders, [expected])
        self.assertNotIn(query.casefold(), repr((screen.folders, screen.details)).casefold())
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(query.lower().encode(), path.read_bytes().lower())

    def test_find_list_change_search_reuses_index_after_miss_and_preserves_back_focus(self):
        self.catalogue_fixture()
        expected = self.invoke('?route=trakt_show_sources')[1].rows[1][0]
        replacements = iter(['private absent name', 'LiKeD'])
        start = len(self.service.requests)

        def configure(screen):
            screen.input = lambda heading: next(replacements)

        ok, screen = self.invoke('?action=find_list', search_text='synthetic',
                                 search_answers=[1, -1, 2, 0, 0, 1], on_search_select=configure)
        self.assertTrue(ok)
        self.assert_search_list_reads(start)
        first, _, back, miss, found, _ = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(back[2:], (first[2], 1))
        self.assertEqual(miss[1:], ('No matching saved lists', ('Change search',), 0))
        self.assertEqual(found[2:], (('List 2 — Synthetic liked a', 'Change search'), 0))
        self.assertEqual(screen.folders, [expected])
        self.assertNotRegex(repr((screen.events, screen.folders, screen.details)), r'private absent name|LiKeD')

    def test_find_list_disconnect_during_final_monitor_poll_hides_private_matches_and_folder(self):
        def disconnect_on_poll(screen, remaining):
            original = screen.abortRequested

            def probe():
                nonlocal remaining
                remaining -= 1
                if remaining == 0:
                    screen.abortRequested = original
                    self.assertTrue(self.invoke('?action=disconnect')[0])
                return False
            screen.abortRequested = probe

        def replace_query(screen):
            def keyboard(_):
                # First poll follows input, second precedes the results dialog.
                disconnect_on_poll(screen, 2)
                return 'liked'
            screen.input = keyboard

        def open_folder(screen):
            if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                disconnect_on_poll(screen, 1)

        for query, answers, setup in [('absent', [0, -1], replace_query), ('personal', [0, 0], open_folder)]:
            with self.subTest(query=query):
                self.catalogue_fixture()
                ok, screen = self.invoke('?action=find_list', search_text=query, search_answers=answers,
                                         on_search_select=setup)
                self.assertFalse(ok)
                self.assertIn('changed', screen.details[0][1])
                self.assertNotIn('Synthetic liked a', repr(screen.events))
                self.assertEqual(screen.folders, [])

    def test_find_list_guards_replacement_input_before_redisplaying_saved_names(self):
        self.catalogue_fixture()
        for case in ('blank', 'invalid', 'abort', 'reorder', 'disconnect'):
            def configure(screen):
                def replace(heading):
                    if case == 'abort':
                        screen.abort = True
                    elif case == 'disconnect':
                        self.assertTrue(self.invoke('?action=disconnect')[0])
                    elif case == 'reorder':
                        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
                    return {'blank': '  ', 'invalid': 'x' * 129}.get(case, 'synthetic')
                screen.input = replace

            start = len(self.service.requests)
            ok, screen = self.invoke('?action=find_list', search_text='absent', search_answers=[0],
                                     on_search_select=configure)
            self.assertFalse(ok)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 1)
            self.assertEqual(screen.folders, [])
            if case in ('disconnect', 'reorder'):
                self.assertIn('changed', screen.details[0][1])
            else:
                self.assert_search_list_reads(start)
                if case != 'invalid':
                    self.assertEqual(screen.details, [])

    def test_find_list_back_invalid_choice_and_abort_do_not_open_a_folder(self):
        self.catalogue_fixture()
        def abort_action(screen):
            if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                screen.abort = True
        for answers in ([-1], [False], [3], [0, True], [0, 3], [0, 0]):
            with self.subTest(answers=answers):
                start = len(self.service.requests)
                ok, screen = self.invoke('?action=find_list', search_text='synthetic', search_answers=answers,
                    on_search_select=abort_action if answers == [0, 0] else None)
                self.assertEqual(ok, answers == [-1])
                self.assert_search_list_reads(start)
                self.assertEqual(screen.folders, [])
                if answers == [-1]:
                    self.assertEqual(screen.details, [])

    def test_find_list_cancelled_or_failed_index_does_not_show_partial_matches(self):
        self.catalogue_fixture()
        for cancel in (True, False):
            start = len(self.service.requests)
            ok, result = self.invoke('?action=find_list', search_text='personal',
                                     setup_screen=self.interrupted_list_index(cancel))
            self.assertFalse(ok)
            self.assert_search_list_reads(start)
            self.assertEqual(result.events.count(('close',)), 1)
            self.assertFalse(any(event[0] == 'search_select' for event in result.events))
            self.assertEqual(result.folders, [])
            self.assertEqual(bool(result.details), not cancel)
            self.assertNotRegex(repr(result.details), r'private upstream|Synthetic personal')

    def test_find_list_rechecks_selection_and_account_after_both_dialogs(self):
        self.catalogue_fixture()
        def reorder(screen):
            self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
        def disconnect(screen):
            if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                self.assertTrue(self.invoke('?action=disconnect')[0])
        for callback, answers in ((reorder, [0]), (disconnect, [0, 0])):
            ok, screen = self.invoke('?action=find_list', search_text='synthetic', search_answers=answers,
                                     on_search_select=callback)
            self.assertFalse(ok)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), len(answers))
            self.assertIn('changed', screen.details[0][1])
            self.assertEqual(screen.folders, [])

    def test_search_list_distinguishes_no_selection_no_match_and_unsupported_entries(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        success, screen = self.invoke('?action=search_list', search_text='missing')
        self.assertTrue(success)
        self.assertNotIn('search_select', [e[0] for e in screen.events])
        self.assertIn('No entries', screen.details[0][1])
        self.assertTrue(self.invoke('?action=choose')[0])
        rows = [{'type': 'movie', 'movie': {'ids': {'trakt': 20}, 'title': 'Another movie'}}]
        self.service.hook = lambda host, method, path: (200, rows) if '/items?' in path else None
        for expected in (True, False):
            start = len(self.service.requests)
            success, screen = self.invoke('?action=search_list', search_text='missing', search_answers=[0, -1])
            self.assertEqual(success, expected)
            self.assert_search_list_reads(start, 'me/lists/1')
            _, miss = [e for e in screen.events if e[0] == 'search_select']
            self.assertIn('No matches', miss[1])
            self.assertEqual(miss[2], ('Change search',))
            if expected:
                self.assertFalse(screen.details)
            else:
                self.assertIn('not supported', screen.details[0][1])
            rows.append({'type': 'person', 'person': {'ids': {'trakt': 121}}})

    def test_shutdown_opening_second_search_dialog_skips_title_load(self):
        self.connect_and_choose_lists()
        start = len(self.service.requests)

        def choose(screen):
            screen.create = lambda *args: setattr(screen, 'abort', True)

        ok, screen = self.invoke('?action=search_list', search_text='twin', search_answers=[0],
                                 on_search_select=choose)
        self.assertFalse(ok)
        self.assertTrue(screen.abort)
        self.assertEqual(screen.events.count(('update', 0)), 1)
        self.assertEqual(screen.events.count(('close',)), 2)
        self.assert_search_list_reads(start)
        self.assertEqual(screen.details, [])

    def test_search_list_picker_back_and_invalid_answers_never_load_titles(self):
        self.catalogue_fixture()
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
        for answer in (-1, False, 2):
            with self.subTest(answer=answer):
                start = len(self.service.requests)
                success, screen = self.invoke('?action=search_list', search_text='twin', search_answers=[answer])
                self.assertFalse(success)
                self.assert_search_list_reads(start)
                [picker] = [e for e in screen.events if e[0] == 'search_select']
                self.assertEqual(picker[1:3], ('Search one saved list',
                    ('List 1 — Synthetic liked a', 'List 2 — Synthetic personal a')))
                if answer == -1:
                    self.assertEqual(screen.details, [])

    def test_search_list_beyond_combined_limit_matches_last_page_and_keeps_query_private(self):
        self.service = PagedFramedService(self)
        self.assertTrue(self.invoke('?action=connect')[0])

        def directory(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': i}, 'name': f'Synthetic {i}'} for i in range(10, 15)]

        self.service.hook = directory
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', list(range(6))))[0])
        start = len(self.service.requests)
        query = '  GeD SyNtheTic 10  '
        success, screen = self.invoke('?action=search_list', search_text=query, search_answers=[5, 0, -1])
        self.assertTrue(success)
        self.assert_search_list_reads(start, 'synthetic-owner/lists/2', 2)
        picker, results, back = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(picker[2][-1], 'List 6 — Synthetic liked a')
        self.assertEqual(results[2], ('Movie — Paged synthetic 100 — 2020-01-01 UTC', 'Filter results…', 'Change search'))
        self.assertEqual(back[-1], 0)
        self.assertIn('Paged synthetic 100', screen.details[0][1])
        self.assertEqual((screen.rows, screen.ends, screen.folders), ([], [], []))
        self.assertNotIn(query.strip(), repr((screen.events, screen.details, self.service.requests[start:])))
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(query.strip().encode(), path.read_bytes())

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 1, 1, tzinfo=timezone.utc))
    def test_search_list_filters_use_chosen_titles_and_show_details_without_navigation(self, _clock):
        personal = self.catalogue_fixture()
        personal[0]['movie']['released'] = '2026-01-01'
        personal[1]['show']['first_aired'] = '2025-12-31T19:00:01-05:00'
        personal.append({'type': 'movie', 'movie': {'ids': {'trakt': 30}, 'title': 'Twin unknown'}})
        personal.append({'type': 'movie', 'movie': {'ids': {'trakt': 31}, 'title': 'Twin future',
                                                     'released': '2026-01-02'}})
        start = len(self.service.requests)
        success, screen = self.invoke('?action=search_list', search_text='twin',
            search_answers=[0, 4, 7, 0, 1, 5, -1])
        self.assertTrue(success)
        self.assert_search_list_reads(start, 'me/lists/1')
        _, _, filters, upcoming, back, _, unknown = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(filters[2], ('All (4)', 'Movies (3)', 'Shows (1)', 'Released — newest first (1)',
                                      'Upcoming — soonest first (2)', 'Date unknown (1)',
                                      'Upcoming movies (1)', 'Upcoming shows (1)'))
        self.assertEqual(upcoming[2], ('Show — Twin + Moon (2002) — 2026-01-01 UTC', 'Filter results…', 'Change search'))
        self.assertEqual(unknown[2], ('Movie — Twin unknown — Date unknown', 'Filter results…', 'Change search'))
        self.assertEqual(back, upcoming)
        self.assertIn(upcoming[2][0], screen.details[0][1])
        self.assertEqual(screen.folders, [])

    def test_search_list_rejects_changed_selection_before_fetch_and_disconnect_before_details(self):
        self.catalogue_fixture()

        def reorder(screen):
            self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

        start = len(self.service.requests)
        success, screen = self.invoke('?action=search_list', search_text='twin',
                                      search_answers=[0], on_search_select=reorder)
        self.assertFalse(success)
        self.assertFalse(any('/items?' in r[2] for r in self.service.requests[start:]))
        self.assertIn('changed', screen.details[0][1])

        def disconnect(screen):
            if len([e for e in screen.events if e[0] == 'search_select']) == 2:
                self.assertTrue(self.invoke('?action=disconnect')[0])

        success, screen = self.invoke('?action=search_list', search_text='twin',
                                      search_answers=[0, 0], on_search_select=disconnect)
        self.assertFalse(success)
        self.assertIn('changed', screen.details[0][1])
        self.assertNotIn('Twin', repr(screen.details))
        self.assertEqual(screen.folders, [])

    def test_search_list_cancel_or_failed_second_page_never_shows_partial_matches(self):
        self.service = PagedFramedService(self)
        self.connect_and_choose_lists()

        def cancel_read(screen):
            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)

        for cancel in (True, False):
            start = len(self.service.requests)
            self.service.fail_later_page = not cancel
            success, screen = self.invoke('?action=search_list', search_text='paged',
                search_answers=[1], on_search_select=cancel_read if cancel else None)
            self.assertFalse(success)
            self.assert_search_list_reads(start, 'synthetic-owner/lists/2', 1 if cancel else 2)
            self.assertEqual(screen.events.count(('close',)), 2)
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), 1)
            self.assertNotIn('Paged synthetic', repr((screen.events, screen.details)))
            self.assertEqual((screen.rows, screen.ends, screen.folders), ([], [], []))
