"""Browse and search the personal and selected-show calendars."""
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests, video


class CalendarTests(DevelopmentVideoTests):
    def test_calendar_days_requires_explicit_scope_before_configuration_or_profile(self):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        self.assertEqual([(url, item.label, folder) for url, item, folder in menu.rows if 'calendar_days' in url],
                         [('plugin://' + video.ADDON_ID + '/?action=calendar_days',
                           'Browse episode calendar by day (UTC)', False)])
        _, widgets = self.invoke('?route=trakt_widget_menu')
        self.assertFalse(any('calendar_days' in url for url, _, _ in widgets.rows))
        for answer in (-1, True, 2, -2, 0):
            ok, screen = self.invoke('?action=calendar_days', search_answers=[answer],
                on_search_select=(lambda s: setattr(s, 'abort', True)) if answer == 0 else None)
            self.assertFalse(ok)
            [(event, heading, choices, _)] = screen.events
            self.assertEqual(event, 'search_select')
            self.assertIn('Trakt', heading)
            self.assertEqual(choices, ('Personal calendar', 'Personal calendar — selected shows only (reads lists)'))
            self.assertEqual(screen.ends, [(False, False)])
        self.assert_no_account_access()

    def calendar_day_fixture(self, selected=False):
        if selected:
            personal = self.catalogue_fixture()
            personal.append({'type': 'person', 'person': {'ids': {'trakt': 100}}})
        else:
            self.assertTrue(self.invoke('?action=connect')[0])
        clock = patch('resources.lib.trakt_views._now', return_value=datetime(2026, 12, 29, 12, tzinfo=timezone.utc))
        clock.start()
        self.addCleanup(clock.stop)

        def episode(show, number, stamp, title=None):
            return {'first_aired': stamp, 'show': {'ids': {'trakt': show}, 'title': '[B]Show ' + str(show)},
                    'episode': {'ids': {'trakt': 8000 + number}, 'title': title, 'season': 1, 'number': number}}

        late = episode(20, 4, '2027-01-01T02:30:00+01:00', 'Private [CR] episode')
        rows = [episode(20, 5, '2027-01-04T23:59:59Z'), late,
                episode(31, 3, '2026-12-31T20:00:00-04:00'),
                episode(20, 2, '2026-12-29T12:00:01Z'), episode(20, 1, '2026-12-29T12:00:00Z')]
        previous = self.service.hook
        self.service.hook = lambda host, method, path: ((200, rows) if path.startswith('/calendars/')
                                                        else previous(host, method, path))
        self.service.requests.clear()
        return rows

    def assert_calendar_day_reads(self, screen, selected=False):
        paths = ['/users/settings']
        if selected:
            paths.extend(['/users/me/lists?page=1&limit=100', '/users/likes/lists?page=1&limit=100',
                          '/users/me/lists/1/items?extended=full&page=1&limit=100',
                          '/users/synthetic-owner/lists/2/items?extended=full&page=1&limit=100'])
        paths.append('/calendars/my/shows/2026-12-29/7?extended=full')
        self.assertEqual(self.service.requests, [('api.trakt.tv', 'GET', path, None) for path in paths])
        self.assertEqual((screen.ends, screen.rows, screen.folders), ([(False, False)], [], []))
        self.assertEqual(screen.events.count(('close',)), 1)
        self.assertNotRegex(repr((screen.events, screen.details)), r'plugin://|synthetic-(account|owner|access)|8004')
        return [e for e in screen.events if e[0] == 'search_select'][1:]

    def test_calendar_days_year_rollover_order_boundaries_and_back_focus(self):
        self.calendar_day_fixture()
        ok, screen = self.invoke('?action=calendar_days', search_answers=[0, 3, 1, -1, 1, -1])
        self.assertTrue(ok)
        dates, episodes, again, back, after_empty = self.assert_calendar_day_reads(screen)
        self.assertEqual(dates[2], ('2026-12-29 UTC (1)', '2026-12-30 UTC (0)', '2026-12-31 UTC (0)',
                                    '2027-01-01 UTC (2)', '2027-01-02 UTC (0)', '2027-01-03 UTC (0)',
                                    '2027-01-04 UTC (1)', 'Find in this week…'))
        self.assertEqual(episodes[1:3], ('2027-01-01 UTC', ('00:00 UTC — (B)Show 31 — S1E3 — Episode S01E03',
                                                         '01:30 UTC — (B)Show 20 — S1E4 — Private (CR) episode')))
        self.assertEqual(again[1:3], episodes[1:3])
        self.assertEqual((again[-1], back[-1], after_empty[-1]), (1, 3, 1))
        detail, empty = screen.details
        self.assertIn('2027-01-01 01:30 UTC', ' '.join(detail))
        self.assertIn('Private (CR) episode', ' '.join(detail))
        self.assertIn('Watched status: unknown. No playable availability is established.', detail[1])
        self.assertIn('No upcoming episodes', empty[1])
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Private [CR] episode', path.read_bytes())

    def test_calendar_days_selected_shows_exclude_movie_collision_and_report_skips(self):
        self.calendar_day_fixture(selected=True)
        ok, screen = self.invoke('?action=calendar_days', search_answers=[1, 3, -1, -1])
        self.assertTrue(ok)
        dates, episodes, _ = self.assert_calendar_day_reads(screen, selected=True)
        self.assertIn('unsupported entries skipped', dates[1])
        self.assertEqual(dates[2][3], '2027-01-01 UTC (1)')
        self.assertEqual(episodes[2], ('01:30 UTC — (B)Show 20 — S1E4 — Private (CR) episode',))
        self.assertNotIn('Show 31', repr(screen.events))

    def test_shutdown_during_selected_day_guard_skips_empty_day_dialog(self):
        self.calendar_day_fixture().clear()
        original = self.service.wall

        def select(screen):
            if sum(event[0] == 'search_select' for event in screen.events) == 2:
                def shutdown():
                    screen.abort = True
                    return original()
                clock.side_effect = shutdown

        with patch.object(self.service, 'wall', side_effect=original) as clock:
            ok, screen = self.invoke('?action=calendar_days', search_answers=[0, 6], on_search_select=select)
        self.assertTrue(screen.abort)
        self.assertFalse(ok)
        self.assertEqual(screen.details, [])

    def test_calendar_days_empty_snapshot_still_offers_seven_dates(self):
        self.calendar_day_fixture().clear()
        ok, screen = self.invoke('?action=calendar_days', search_answers=[0, 6, -1])
        self.assertTrue(ok)
        dates, back = self.assert_calendar_day_reads(screen)
        self.assertEqual(len(dates[2]), 7)
        self.assertTrue(all(label.endswith(' UTC (0)') for label in dates[2]))
        self.assertEqual(back[-1], 6)
        self.assertIn('No upcoming episodes', screen.details[0][1])

    def test_calendar_days_find_literal_episode_in_selected_week_preserves_scope_and_focus(self):
        rows = self.calendar_day_fixture(selected=True)
        for row in rows[1:3]:  # One selected show and one movie ID collision.
            row['episode']['title'] = 'Straße [CR] + Moon'
        query = '  STRASSE [cr] +  '
        ok, screen = self.invoke('?action=calendar_days', search_text=query, search_answers=[1, 7, 0, -1, -1])
        self.assertTrue(ok)
        dates, matches, again, back = self.assert_calendar_day_reads(screen, selected=True)
        label = '2027-01-01 01:30 UTC — (B)Show 20 — S1E4 — Straße (CR) + Moon'
        self.assertEqual(matches[1:], ('Matching episodes', (label, 'Change search…'), 0))
        self.assertEqual(again, matches)
        self.assertEqual(back[1:], (dates[1], dates[2], 7))
        detail, = screen.details
        self.assertEqual(detail[1].splitlines()[0], label)
        self.assertIn('Watched status: unknown. No playable availability is established.', detail[1])
        self.assertNotIn('STRASSE', repr((screen.events, screen.details)))
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'strasse', path.read_bytes().lower())

    def test_calendar_days_find_blank_no_match_and_invalid_query(self):
        self.calendar_day_fixture()
        for query in ('', '   ', '.*', '2027-01-01', 'private\ntext', 'x' * 129):
            with self.subTest(query=query):
                self.service.requests.clear()
                ok, screen = self.invoke('?action=calendar_days', search_text=query, search_answers=[0, 7, -1, -1])
                choices = self.assert_calendar_day_reads(screen)
                prompts = [e[1] for e in screen.events if e[0] == 'input']
                self.assertEqual(len(prompts), 1)
                self.assertIn('local', prompts[0])
                if '\n' in query or len(query) > 128:
                    self.assertFalse(ok)
                    self.assertEqual(len(choices), 1)
                    self.assertNotIn(query, screen.details[0][1])
                    continue
                self.assertTrue(ok)
                dates, *misses, back = choices
                self.assertEqual(back[1:], (dates[1], dates[2], 7))
                self.assertEqual(screen.details, [])
                if query.strip():
                    miss, = misses
                    self.assertIn('No matching episodes', miss[2][0])
                    self.assertEqual(miss[2][1], 'Change search…')
                else:
                    self.assertEqual(misses, [])

    def test_calendar_retry_miss_then_change_result_without_losing_selected_scope(self):
        self.calendar_day_fixture(selected=True)
        queries = iter(['absent', 'Private', ' ', 'show 20'])

        def setup(screen):
            screen.input = lambda heading: next(queries)

        ok, screen = self.invoke('?action=calendar_days', on_search_select=setup,
                                 search_answers=[1, 7, 1, 1, 1, 2, -1, -1])
        self.assertTrue(ok)
        dates, miss, found, resumed, changed, again, back = self.assert_calendar_day_reads(screen, selected=True)
        self.assertEqual(miss[2][1], 'Change search…')
        self.assertIn('Private', found[2][0])
        self.assertEqual(resumed[2:], (found[2], 1))
        self.assertEqual(changed[3], 0)
        self.assertIn('S1E5', changed[2][2])
        self.assertEqual(again[2:], (changed[2], 2))
        self.assertIn('S1E5', screen.details[0][1])
        self.assertEqual(back[2:], (dates[2], 7))
        self.assertNotIn('absent', repr((screen.events, screen.details)))

    def test_calendar_disconnect_in_replacement_keyboard_never_exposes_matches(self):
        self.calendar_day_fixture()

        def setup(screen):
            def replacement(heading):
                self.assertTrue(self.invoke('?action=disconnect')[0])
                return 'Private'

            screen.input = replacement

        ok, screen = self.invoke('?action=calendar_days', search_text='absent', search_answers=[0, 7, 1],
                                 on_search_input=setup)
        self.assertFalse(ok)
        self.assertIn('changed', screen.details[0][1])
        self.assertNotIn('Private', repr((screen.events, screen.details)))

    def busy_calendar_fixture(self, selected=False):
        rows = self.calendar_day_fixture(selected)
        rows[:] = [{'first_aired': f'2026-12-29T{12 + n // 60:02d}:{n % 60:02d}:00Z',
                    'show': {'ids': {'trakt': 20}, 'title': 'Busy show'},
                    'episode': {'ids': {'trakt': 9000 + n}, 'title': f'Part {n}', 'season': 1, 'number': n}}
                   for n in range(62, 0, -1)]
        return rows

    def test_calendar_days_week_crosses_dates_without_jump_at_three_pages(self):
        rows = self.busy_calendar_fixture()
        rows[:] = rows[2:]
        for index, row in enumerate(reversed(rows)):
            row['first_aired'] = f'2026-12-{29 + index // 20}T13:{index % 20:02d}:00Z'
        ok, screen = self.invoke('?action=calendar_days', search_text='show',
                                 search_answers=[0, 0, -1, 7, 20, 21, -1, -1])
        self.assertTrue(ok)
        _, day, _, first, second, last, _ = self.assert_calendar_day_reads(screen)
        self.assertEqual((day[1], len(day[2])), ('2026-12-29 UTC', 20))
        self.assertEqual(first[2][20:], ('Next page', 'Change search…'))
        self.assertTrue(second[2][0].startswith('2026-12-30 13:00 UTC'))
        self.assertEqual(second[2][20:], ('Previous page', 'Next page', 'Change search…'))
        self.assertTrue(last[2][19].startswith('2026-12-31 13:19 UTC'))
        self.assertEqual(last[2][20:], ('Previous page', 'Change search…'))

    def test_calendar_days_page_day_and_week_matches_without_rereading(self):
        self.busy_calendar_fixture()
        for index, title, prefix in ((0, '2026-12-29 UTC', ''), (7, 'Matching episodes', '2026-12-29 ')):
            with self.subTest(title=title):
                self.service.requests.clear()
                ok, screen = self.invoke('?action=calendar_days', search_text='buSY',
                    search_answers=[0, index, 20, 22, -1, 22, 3, 1, 2, -1, -1])
                self.assertTrue(ok)
                dates, first, second, jump, resumed, retry, last, again, previous, back = (
                    self.assert_calendar_day_reads(screen))
                self.assertEqual(first[1], title + ' — page 1')
                self.assertEqual(first[2][0], prefix + '12:01 UTC — Busy show — S1E1 — Part 1')
                change = ('Change search…',) if index == 7 else ()
                self.assertEqual(first[2][20:], ('Next page', 'Go to page…') + change)
                self.assertEqual(second[2][20:], ('Previous page', 'Next page', 'Go to page…') + change)
                self.assertEqual(jump[2][-1], 'Page 4 — 61–62')
                self.assertEqual(jump[-1], 1)
                self.assertEqual(resumed[2:], (second[2], 22))
                self.assertEqual(retry, jump)
                self.assertEqual(last[1], title + ' — page 4')
                self.assertEqual(last[2][1:], (prefix + '13:02 UTC — Busy show — S1E62 — Part 62',
                                              'Previous page', 'Go to page…') + change)
                self.assertEqual(again[2:], (last[2], 1))
                self.assertEqual(previous[1], title + ' — page 3')
                self.assertEqual(back[2:], (dates[2], index))
                self.assertEqual(screen.details[0][1].splitlines()[0],
                                 '2026-12-29 13:02 UTC — Busy show — S1E62 — Part 62')

    def test_calendar_days_abort_or_account_change_during_keyboard_hides_matches(self):
        self.calendar_day_fixture(selected=True)
        for change in ('abort', 'choose', 'disconnect'):
            def interrupt(screen):
                if change == 'abort':
                    screen.abort = True
                else:
                    self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

            ok, screen = self.invoke('?action=calendar_days', search_text='Private', search_answers=[1, 7],
                                     on_search_input=interrupt)
            self.assertFalse(ok)
            self.assertEqual([e[0] for e in screen.events if e[0] in ('input', 'search_select')],
                             ['search_select', 'search_select', 'input'])
            self.assertNotIn('Private', repr((screen.events, screen.details)))
            if change == 'abort':
                self.assertEqual(screen.details, [])
            else:
                self.assertIn('changed', screen.details[0][1])

    def test_calendar_days_invalid_jump_or_changed_selection_never_opens_next_page(self):
        self.busy_calendar_fixture(selected=True)
        for answer, change in ((True, None), (4, None), (3, 'choose'), (3, 'disconnect')):
            def interrupt(screen):
                if screen.events[-1][1] == 'Go to page' and change:
                    self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

            ok, screen = self.invoke('?action=calendar_days', search_text='show', search_answers=[1, 7, 21, answer],
                                     on_search_select=interrupt)
            self.assertFalse(ok)
            self.assertEqual([e[1] for e in screen.events if e[0] == 'search_select'][-1], 'Go to page')
            self.assertNotIn('Part 62', repr((screen.events, screen.details)))
            if change:
                self.assertIn('changed', screen.details[0][1])

    def test_calendar_days_reject_invalid_answers_and_suppress_stale_metadata(self):
        self.calendar_day_fixture(selected=True)
        for answers in ([0, 8], [0, True], [0, 0, 1], [0, 0, False]):
            self.service.requests.clear()
            ok, screen = self.invoke('?action=calendar_days', search_answers=answers)
            self.assertFalse(ok)
            self.assertEqual(len(self.assert_calendar_day_reads(screen)), len(answers) - 1)
            self.assertNotIn('S1E', repr(screen.details))

        def change(screen):
            if sum(e[0] == 'search_select' for e in screen.events) == len(answers):
                if answers[0]:
                    self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
                else:
                    self.assertTrue(self.invoke('?action=disconnect')[0])

        for answers in ([1, 3], [0, 3, 1]):
            ok, screen = self.invoke('?action=calendar_days', search_answers=answers, on_search_select=change)
            self.assertFalse(ok)
            self.assertIn('changed', screen.details[0][1])
            self.assertNotIn('Private', repr(screen.details))
            self.assertEqual(len([e for e in screen.events if e[0] == 'search_select']), len(answers))

    def test_calendar_days_cancel_invalid_window_duplicate_and_error_never_show_partial_results(self):
        rows = self.calendar_day_fixture()
        outside = dict(rows[0], first_aired='2027-01-05T00:00:00Z')
        for case in ('outside', 'duplicate', 'cancel', 'failed'):
            self.service.requests.clear()

            def configure(screen):
                def respond(host, method, path):
                    if path.startswith('/calendars/'):
                        if case == 'cancel':
                            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)
                            return 200, rows
                        if case == 'failed':
                            return 503, {'error': 'Private failure'}
                        return 200, rows + [outside if case == 'outside' else rows[0]]
                self.service.hook = respond

            with self.subTest(case=case):
                ok, screen = self.invoke('?action=calendar_days', search_answers=[0], setup_screen=configure)
                self.assertFalse(ok)
                self.assertEqual(self.assert_calendar_day_reads(screen), [])
                self.assertEqual(bool(screen.details), case != 'cancel')
                self.assertNotIn('Private', repr(screen.details))

    def test_personal_calendar_reopens_without_lists_and_rechecks_current_details(self):
        self.invoke('?action=connect')
        original = self.service.respond
        calendar_path = '/calendars/my/shows/2026-11-14/7?extended=full'
        state = ['content']
        future = [
            {'first_aired': '2026-11-15T18:00:00Z',
             'show': {'ids': {'trakt': 20}, 'title': 'Synthetic show A', 'year': 2026},
             'episode': {'ids': {'trakt': 21}, 'title': 'Synthetic episode A',
                         'season': 1, 'number': 2, 'first_aired': '2026-11-15T18:00:00Z'}},
            {'first_aired': '2026-11-14T13:00:00Z',
             'show': {'ids': {'trakt': 30}, 'title': 'Synthetic show B', 'year': 2026},
             'episode': {'ids': {'trakt': 31}, 'title': 'Synthetic episode B',
                         'season': 2, 'number': 3, 'first_aired': '2026-11-14T13:00:00Z'}}]
        def respond(host, method, path, body, headers):
            if path == calendar_path:
                if state[0] == 'failed':
                    return 403, {}
                return 200, future if state[0] == 'content' else []
            return original(host, method, path, body, headers)
        self.service.respond = respond
        start = len(self.service.requests)
        with patch('resources.lib.trakt_library.trakt_views._now',
                   return_value=datetime(2026, 11, 14, 12, tzinfo=timezone.utc)):
            success, sources = self.invoke('?route=trakt_calendar_sources')
            self.assertTrue(success)
            self.assertEqual(len(sources.rows), 2)
            self.assertTrue(all(request[2] == '/users/settings'
                                for request in self.service.requests[start:]))
            feed = sources.rows[0][0]
            self.assertIn('route=trakt_calendar&', feed)
            self.assertNotIn('2026-', feed)
            for _ in range(2):
                success, rows = self.invoke('?' + urlsplit(feed).query)
                self.assertTrue(success)
                self.assertEqual(len(rows.rows), 2)
                self.assertEqual(rows.rows[0][1].label, '2026-11-14 13:00 UTC — Synthetic show B — S2E3 — Synthetic episode B')
                self.assertEqual(rows.rows[1][1].label, '2026-11-15 18:00 UTC — Synthetic show A — S1E2 — Synthetic episode A')
                self.assertEqual(dict(rows.rows[0][1].actions)['Open personal calendar'], 'Container.Update(' + feed + ')')
                self.assertEqual([item.tag.values['episode'] for _, item, _ in rows.rows], [3, 2])
                self.assertEqual([item.tag.values['season'] for _, item, _ in rows.rows], [2, 1])
                self.assertEqual([item.tag.values['ids'] for _, item, _ in rows.rows],
                                 [({'trakt': '31', 'tvshow.trakt': '30'}, 'trakt'),
                                  ({'trakt': '21', 'tvshow.trakt': '20'}, 'trakt')])
                for _, item, folder in rows.rows:
                    self.assertFalse(folder)
                    self.assertEqual(item.tag.values['type'], 'episode')
                    self.assertNotIn('playcount', item.tag.values)
                self.assertFalse(any(event[0] in {'confirm', 'open'} for event in rows.events))
            detail = rows.rows[0][0]
            self.assertIn('route=trakt_calendar_details', detail)
            success, screen = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            self.assertTrue(screen.details)
            self.assertEqual(screen.details[-1][0], rows.rows[0][1].label)
            self.assertIn('2026-11-14T13:00:00+00:00', screen.details[-1][1])
            self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
            self.assertEqual(sum(event[0] == 'open' for event in screen.events), 1)
            self.assertEqual(sum(event[0] == 'close' for event in screen.events), 1)
            self.assertEqual(self.invoke('?route=trakt_calendar_sources')[1].rows[0][0], feed)
            state[0] = 'empty'
            self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
            success, empty = self.invoke('?' + urlsplit(feed).query)
            self.assertTrue(success)
            self.assertEqual(empty.rows, [])
            state[0] = 'failed'
            success, failed = self.invoke('?' + urlsplit(feed).query)
            self.assertFalse(success)
            self.assertEqual(failed.rows, [])
            self.assertFalse(failed.ends[-1][0])
        reads = self.service.requests[start:]
        self.assertTrue(reads)
        self.assertTrue(all(request[1] == 'GET' for request in reads))
        self.assertTrue(all(request[2] in {'/users/settings', calendar_path} for request in reads))
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(feed).query)[0])
        self.assertEqual(len(self.service.requests), before)
