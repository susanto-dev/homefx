"""Browse unwatched episodes by show, page, season and local title search."""
from datetime import UTC, datetime
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests

FIND = 'Find in this group…'


def selections(screen):
    return [e for e in screen.events if e[0] == 'search_select']


class UnwatchedTests(DevelopmentVideoTests):
    def interrupt(self, screen, change):
        if change == 'abort':
            screen.abort = True
        elif change:
            self.assertTrue(self.invoke('?action=' + change, setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])

    def assert_interrupted(self, screen, change):
        if change == 'abort':
            self.assertEqual(screen.details, [])
        elif change:
            self.assertIn('changed', screen.details[0][1])

    def test_unwatched_by_show_requires_consent_before_profile_and_history(self):
        self.assert_history_consent([
            ('?action=unwatched_by_show', 'Browse unwatched episodes by show (reads Trakt history)'),
        ])

    @patch('resources.lib.trakt_views._now', return_value=datetime(2026, 11, 15, tzinfo=UTC))
    def test_unwatched_by_show_reuses_widget_order_but_separates_next_and_pause(self, _clock):
        state = self.next_fixture(second_show_episodes=2)
        state['paused'] = True

        def respond(host, method, path):
            if path.startswith('/shows/20/progress/'):
                return 200, {'seasons': [{'number': 1, 'episodes': [
                    {'number': number, 'completed': False} for number in (1, 2, 3)]}]}
            if path.startswith('/shows/30/progress/'):
                # E1 has unknown watch status and must not be inferred unwatched.
                return 200, {'seasons': [{'number': 1, 'episodes': [{'number': 2, 'completed': False}]}]}

        self.service.hook = respond
        views = self.selected_episode_views()
        expected = []
        for feed in ('selected_unwatched', 'next', 'selected_continue'):
            start = len(self.service.requests)
            ok, widget = self.invoke('?' + urlsplit(views[feed][0]).query)
            self.assertTrue(ok)
            if feed == 'selected_unwatched':
                reads = self.service.requests[start:]
            expected.append(tuple(item.label for _, item, _ in widget.rows))
        self.assertEqual(len(reads), 12)
        self.assertTrue(all(method == 'GET' and body is None for _, method, _, body in reads))
        self.assertEqual([group[-1].split()[-1] for group in expected], ['201', '201', '202'])
        start = len(self.service.requests)
        answers = [0, -1, 1, -1, 2, -1, 3, 1, -1, 4, -1, -1]
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=answers)
        self.assertTrue(ok)
        self.assertEqual(self.service.requests[start:], reads)
        self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], [(False, False)]))
        groups, all_rows, _, next_rows, _, paused, _, story, back, restored, other, _ = selections(screen)
        self.assertEqual(groups[2], ('All (3)', 'Next (2)', 'Continue (1)',
                                     'Synthetic show 20 (2)', 'Synthetic show 30 (1)'))
        self.assertEqual([all_rows[2], next_rows[2], paused[2]], [labels + (FIND,) for labels in expected])
        self.assertEqual(story[2], ('Synthetic show 20 — S1E1 — Synthetic episode 201',
                                    'Synthetic show 20 — S1E2 — Synthetic episode 202', FIND))
        self.assertEqual(other[2], ('Synthetic show 30 — S1E2 — Synthetic episode 302', FIND))
        self.assertEqual(back[2:], (story[2], 1))
        self.assertEqual(restored[2:], (groups[2], 3))
        [(_, detail)] = screen.details
        for field in (story[2][1], 'Watch status: unwatched', 'Aired 2020-01-01 00:00 UTC',
                      'Unfinished progress: 25%', 'Last paused: 2026-11-13 00:00 UTC'):
            self.assertIn(field, detail)
        self.assertNotRegex(repr((screen.events, screen.details)), r'plugin://|synthetic-owner|[a-f0-9]{64}')
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Synthetic episode', path.read_bytes())

    def escaped_shows_fixture(self):
        self.next_fixture()
        def respond(host, method, path):
            if '/items?' in path:
                return 200, [{'type': 'show', 'show': {'ids': {'trakt': ident}, 'title': title}}
                             for ident, title in ((30, '(HD)Twin'), (20, '[HD]Twin'))] + [
                                 {'type': 'person', 'person': {'ids': {'trakt': 9001}}}]
        self.service.hook = respond

    def test_unwatched_by_show_keeps_separate_escaped_names_and_empty_continue(self):
        self.escaped_shows_fixture()
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=[2, 3, -1, 4, -1, -1])
        self.assertTrue(ok)
        groups, again, first, _, second, _ = selections(screen)
        self.assertIn('unsupported entries skipped', groups[1])
        self.assertEqual(groups[2], ('All (2)', 'Next (2)', 'Continue (0)',
                                     'Show 1 — (HD)Twin (1)', 'Show 2 — (HD)Twin (1)'))
        self.assertEqual(again[2:], (groups[2], 2))
        self.assertIn('No known aired unwatched episodes', screen.details[0][1])
        self.assertEqual(first[2], ('Show 1 — (HD)Twin — S1E2 — Synthetic episode 202', FIND))
        self.assertEqual(second[2], ('Show 2 — (HD)Twin — S1E1 — Synthetic episode 301', FIND))

    def unwatched_seasons_fixture(self, first=23):
        state = self.next_fixture(second_show_episodes=first)

        def respond(host, method, path):
            if path == '/shows/30/seasons?extended=full':
                return 200, [{'number': n, 'ids': {'trakt': 900 + n}, 'episode_count': count}
                             for n, count in ((4, 4), (2, 1), (1, first))]
            if path.startswith('/shows/30/progress/'):
                # S2 is complete. S4 begins with one watched episode and one unknown.
                return 200, {'seasons': [{'number': season, 'episodes': [
                    {'number': n, 'completed': season != 1 and n == 1} for n in numbers]}
                    for season, numbers in ((1, range(1, first + 1)), (2, [1]), (4, [1, 3, 4]))]}
            for season, count in ((2, 1), (4, 4)):
                if path == f'/shows/30/seasons/{season}?extended=full':
                    return 200, [{'season': season, 'number': n, 'ids': {'trakt': 1000 * season + n},
                                  'title': f'Chapter {n}', 'first_aired': '2022-01-01T00:00:00Z'}
                                 for n in range(1, count + 1)]

        self.service.hook = respond
        self.service.requests.clear()
        return state

    def test_unwatched_by_show_jumps_to_first_qualifying_episode_and_restores_focus(self):
        self.unwatched_seasons_fixture()
        reads = []
        answers = [0, -1, 3, -1, 4, 21, 1, 2, 5, -1, 5, 0, -1, -1]
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=answers,
                                 on_search_select=lambda _: reads.append(len(self.service.requests)))
        self.assertTrue(ok)
        self.assertEqual(reads, [14] * len(answers))
        self.assertEqual(len(self.service.requests), 14)
        self.assertTrue(all(method == 'GET' and body is None for _, method, _, body in self.service.requests))
        groups, all_rows, _, single, _, first, picker, last, back, focused, cancel, retry, start, restored = selections(screen)
        self.assertEqual(all_rows[2][20:], ('Next page', FIND))
        self.assertEqual(single[2][1:], (FIND,))
        self.assertEqual(first[2][20:], ('Next page', 'Go to season…', FIND))
        self.assertEqual(picker[1:], ('Go to season', ('Season 1 (22)', 'Season 4 (2)'), 0))
        self.assertEqual(last[1], 'Synthetic show 30 — page 2')
        self.assertEqual(last[3], 2)
        self.assertEqual(last[2][2:], ('Synthetic show 30 — S4E3 — Chapter 3',
                                       'Synthetic show 30 — S4E4 — Chapter 4', 'Previous page', 'Go to season…', FIND))
        self.assertEqual(screen.details[0][1].splitlines()[0], last[2][2])
        self.assertEqual(back, last)
        self.assertEqual(focused[1:], (picker[1], picker[2], 1))
        self.assertEqual(cancel[1:], (last[1], last[2], 5))
        self.assertEqual(retry, picker)
        self.assertEqual(start, first)
        self.assertEqual(restored[2:], (groups[2], 4))

    def test_unwatched_by_show_single_show_aggregates_keep_their_own_order_without_season_jumps(self):
        state = self.unwatched_seasons_fixture(first=1)
        state['remove'] = True
        original = self.service.hook

        def respond(host, method, path):
            if path.startswith('/sync/playback?'):
                return 200, [{'type': 'episode', 'progress': 30, 'paused_at': f'2026-11-1{season}T00:00:00Z',
                              'episode': {'ids': {'trakt': ident}, 'season': season, 'number': number},
                              'show': {'ids': {'trakt': 30}}} for season, number, ident in ((1, 1, 301), (4, 3, 4003))]
            return original(host, method, path)

        self.service.hook = respond
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=[0, -1, 1, -1, 2, -1, 3, 3, 1, -1, -1])
        self.assertTrue(ok)
        groups, all_rows, _, next_rows, _, paused, _, show, _, jumped, _ = selections(screen)
        self.assertEqual(groups[2], ('All (3)', 'Next (1)', 'Continue (2)', 'Synthetic show 30 (3)'))
        self.assertEqual(all_rows[2][3:], (FIND,))
        self.assertEqual(next_rows[2], (show[2][0], FIND))
        self.assertEqual(paused[2], (show[2][1], show[2][0], FIND))
        self.assertEqual(jumped[2:], (show[2], 1))

    def test_unwatched_by_show_season_picker_rejects_invalid_or_interrupted_choices(self):
        self.unwatched_seasons_fixture(first=1)
        for answer, change in ((True, None), (2, None), (1, 'abort'), (1, 'choose'), (1, 'disconnect')):
            def interrupt(screen, change=change):
                if screen.events[-1][1] != 'Go to season':
                    return
                self.interrupt(screen, change)

            ok, screen = self.invoke('?action=unwatched_by_show', search_answers=[4, 3, answer],
                                     on_search_select=interrupt)
            self.assertFalse(ok)
            _, page, picker = selections(screen)
            self.assertEqual(page[2][3:], ('Go to season…', FIND))
            self.assertEqual(picker[1:], ('Go to season', ('Season 1 (1)', 'Season 4 (2)'), 0))
            self.assertNotIn('Chapter', repr(screen.details))
            self.assert_interrupted(screen, change)

    def test_unwatched_by_show_unknown_watch_status_and_dates_leave_empty_groups(self):
        self.next_fixture()
        def respond(host, method, path):
            if path.startswith('/shows/20/progress/'):
                return 200, {'seasons': []}
            if path == '/shows/30/seasons/1?extended=full':
                return 200, [{'season': 1, 'number': 1, 'ids': {'trakt': 301}, 'title': 'Private undated'}]
        self.service.hook = respond
        ok, screen = self.invoke('?action=unwatched_by_show', search_answers=[0, -1])
        self.assertTrue(ok)
        groups, _ = selections(screen)
        self.assertEqual(groups[2], ('All (0)', 'Next (0)', 'Continue (0)'))
        self.assertIn('unknown dates or watch status', screen.details[0][1])
        self.assertNotRegex(repr((screen.details, screen.events)), r'Synthetic episode|Private undated')

    def test_unwatched_by_show_rejects_invalid_choices_and_stale_episode_or_page(self):
        self.next_fixture(second_show_episodes=22)
        for answers, change in (([False], None), ([3, 2], None), ([4, 20], 'choose'),
                                ([0, 0], 'abort'), ([1, 0], 'disconnect')):
            def interrupt(screen, change=change, answers=answers):
                if len(selections(screen)) != len(answers):
                    return
                self.interrupt(screen, change)
            ok, screen = self.invoke('?action=unwatched_by_show', search_answers=answers, on_search_select=interrupt)
            self.assertFalse(ok)
            self.assertEqual(len(selections(screen)), len(answers))
            self.assertNotRegex(repr(screen.details), r'Synthetic episode|Watch status:')
            self.assert_interrupted(screen, change)

    def test_find_literal_show_title_preserves_disambiguated_label_and_focus(self):
        self.escaped_shows_fixture()
        start = len(self.service.requests)
        # The two rendered names coincide, but only one raw title contains brackets.
        ok, screen = self.invoke('?action=unwatched_by_show', search_text='  [hd]TWIN  ',
                                 search_answers=[0, 2, 0, -1, -1, -1])
        self.assertTrue(ok)
        _, page, matches, detail, back, _ = selections(screen)
        label = 'Show 1 — (HD)Twin — S1E2 — Synthetic episode 202'
        self.assertEqual(matches[1:], ('Matching episodes — page 1', (label, 'Change search…'), 0))
        self.assertEqual(detail, matches)
        self.assertEqual(screen.details[0][1].splitlines()[0], label)
        self.assertEqual(back[1:], (page[1], page[2], 2))
        self.assertEqual(len(self.service.requests) - start, 12)
        self.assertNotIn('[hd]twin', repr((screen.events, screen.details)).lower())
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'[hd]twin', path.read_bytes().lower())

    def test_find_episode_title_only_in_selected_group(self):
        self.unwatched_seasons_fixture(first=1)
        # Both Chapter episodes belong to the individual show but neither is Next.
        ok, screen = self.invoke('?action=unwatched_by_show', search_text='CHAPTER',
                                 search_answers=[1, 2, 0, -1, 4, 4, -1, -1, -1])
        self.assertTrue(ok)
        groups, next_page, miss, retry, _, show, matches, back, restored = selections(screen)
        self.assertIn('No matching episodes in this group', miss[2][0])
        self.assertEqual(retry[1:], (next_page[1], next_page[2], 2))
        self.assertEqual(matches[2], ('Synthetic show 30 — S4E3 — Chapter 3',
                                      'Synthetic show 30 — S4E4 — Chapter 4', 'Change search…'))
        self.assertEqual(back[1:], (show[1], show[2], 4))
        self.assertEqual(restored[2:], (groups[2], 4))
        self.assertEqual(len(self.service.requests), 14)

    def test_find_interrupted_keyboard_never_shows_matches(self):
        self.next_fixture()
        for change in ('abort', 'choose', 'disconnect'):
            with self.subTest(change=change):
                ok, screen = self.invoke('?action=unwatched_by_show', search_text='episode', search_answers=[0, 2],
                                         on_search_input=lambda s, change=change: self.interrupt(s, change))
                self.assertFalse(ok)
                self.assertEqual([e[0] for e in screen.events if e[0] in ('input', 'search_select')],
                                 ['search_select', 'search_select', 'input'])
                self.assert_interrupted(screen, change)

    def test_change_search_switches_between_raw_show_names_without_another_read(self):
        self.escaped_shows_fixture()
        start = len(self.service.requests)

        def replace_input(screen):
            screen.input = lambda heading: '(HD)TWIN'

        ok, screen = self.invoke('?action=unwatched_by_show', search_text='[HD]TWIN',
                                 search_answers=[0, 2, 1, 0, -1, -1, -1], on_search_input=replace_input)
        self.assertTrue(ok)
        _, parent, first, second, _, restored, _ = selections(screen)
        self.assertIn('Show 1 — (HD)Twin', first[2][0])
        self.assertIn('Show 2 — (HD)Twin', second[2][0])
        self.assertIn(second[2][0], screen.details[0][1])
        self.assertEqual(restored[1:], (parent[1], parent[2], 2))
        self.assertEqual(len(self.service.requests) - start, 12)

    def test_interrupted_change_after_miss_cannot_redisplay_private_titles(self):
        self.next_fixture()
        for change in ('abort', 'choose', 'disconnect'):
            with self.subTest(change=change):
                def replace_input(screen):
                    def changed(heading):
                        self.interrupt(screen, change)
                        return 'episode'
                    screen.input = changed

                ok, screen = self.invoke('?action=unwatched_by_show', search_text='private absent',
                                         search_answers=[0, 2, 1], on_search_input=replace_input)
                self.assertFalse(ok)
                self.assertEqual(len(selections(screen)), 3)
                self.assertNotIn('Synthetic episode', repr(screen.details))
                self.assert_interrupted(screen, change)
