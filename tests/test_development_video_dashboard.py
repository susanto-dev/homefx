"""Compare show progress and open highlights."""
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests, routes


class ShowDashboardTests(DevelopmentVideoTests):
    def test_compare_shows_and_movies_require_explicit_history_consent_before_access(self):
        self.assert_history_consent([
            ('?action=compare_shows', 'Compare show progress (reads Trakt history)'),
            ('?action=compare_movies', 'Compare movie progress (reads Trakt history)'),
        ])

    def test_compare_shows_matches_widget_order_and_overlaps_with_one_guarded_read(self):
        state = self.next_fixture(second_show_episodes=3)
        state['paused'] = True
        original = self.service.respond

        def respond(host, method, path, body, headers):
            status, data = original(host, method, path, body, headers)
            if path.startswith('/shows/30/progress/'):
                data['seasons'][0]['episodes'].pop(0)  # Unknown E1 alongside paused E2.
            if path == '/shows/30/seasons/1?extended=full':
                data[2]['first_aired'] = '2098-01-01T00:00:00Z'
            if path.startswith('/sync/playback?'):
                data.append({'type': 'episode', 'progress': 30, 'paused_at': '2026-11-14T00:00:00Z',
                             'episode': {'ids': {'trakt': 302}, 'season': 1, 'number': 2},
                             'show': {'ids': {'trakt': 30}}})
            if '/synthetic-owner/' in path:
                data.append({'type': 'person', 'person': {'ids': {'trakt': 999}}})
            return status, data

        self.service.respond = respond
        # Derive reference labels and one full-load request trace from the existing saved folders.
        expected = []
        for feed, target in self.dashboard_views().items():
            start = len(self.service.requests)
            ok, widget = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(ok)
            if feed == 'dashboard_all':
                reads = self.service.requests[start:]
            expected.append(tuple(item.label for _, item, _ in widget.rows))
        self.assertEqual([len(group) for group in expected], [2, 2, 0, 0, 2, 2, 1, 0])
        self.assertIn('Synthetic show 20', expected[0][0])
        for group in (4, 5, 6):
            self.assertIn('Synthetic show 30', expected[group][0])
        self.assertEqual(len(reads), 12)
        self.assertTrue(all(r[1] == 'GET' and r[3] is None for r in reads))
        start = len(self.service.requests)
        answers = [0, 1, -1, 1, -1, 2, 3, 4, -1, 5, -1, 6, -1, 7, -1]
        ok, screen = self.invoke('?action=compare_shows', search_answers=answers)
        self.assertTrue(ok)
        self.assertEqual(self.service.requests[start:], reads)
        self.assertEqual((screen.rows, screen.folders, screen.ends), ([], [], [(False, False)]))
        self.assertEqual(screen.events.count(('close',)), 1)
        choices = [e for e in screen.events if e[0] == 'search_select']
        self.assertEqual(len(choices), len(answers))
        self.assertIn('unsupported entries skipped', choices[0][1])
        self.assertEqual(choices[0][2], ('All (2)', 'In progress (2)', 'Not started (0)', 'Caught up (0)',
                                        'With upcoming episodes (2)', 'With paused episodes (2)',
                                        'Unknown watch status (1)', 'No known aired episodes (0)'))
        for index, group in ((1, 0), (4, 1), (8, 4), (10, 5), (12, 6)):
            self.assertEqual(choices[index][2], expected[group])
        self.assertEqual(choices[2][2:], (expected[0], 1))
        self.assertEqual([choices[i][-1] for i in (3, 5, 6, 7, 9, 11, 13, 14)], list(range(8)))
        detail, *empty = screen.details
        for field in ('Synthetic show 30', 'Unknown watch status: 1', 'Next S01E02',
                      'Latest pause S01E02', 'Upcoming S01E03'):
            self.assertIn(field, ' '.join(detail))
        self.assertEqual(len(empty), 3)
        for _, text in empty:
            self.assertIn('No shows in this group', text)
        self.assertNotRegex(repr((screen.events, screen.details)), r'plugin://|synthetic-owner|[a-f0-9]{64}')
        for path in self.profile.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'Synthetic show', path.read_bytes())

    def test_compare_shows_stale_selection_disconnect_and_invalid_answers_hide_details(self):
        self.next_fixture()
        for answers, change in (([False], None), ([8], None), ([0, 2], None), ([0, True], None),
                                ([0], 'choose'), ([0, 0], 'abort'), ([0, 0], 'disconnect')):
            def interrupt(screen):
                if sum(e[0] == 'search_select' for e in screen.events) != len(answers):
                    return
                if change == 'choose':
                    self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
                elif change == 'disconnect':
                    self.assertTrue(self.invoke('?action=disconnect')[0])
                elif change == 'abort':
                    screen.abort = True
            ok, screen = self.invoke('?action=compare_shows', search_answers=answers, on_search_select=interrupt)
            self.assertFalse(ok)
            self.assertEqual(sum(e[0] == 'search_select' for e in screen.events), len(answers))
            self.assertNotRegex(repr(screen.details), r'Synthetic show|Remaining:|Next S')
            if change == 'abort':
                self.assertEqual(screen.details, [])
            elif change:
                self.assertIn('changed', screen.details[0][1])

    def test_compare_shows_and_unwatched_by_show_late_failure_and_cancel_hide_partial_results(self):
        state = self.next_fixture()
        for cancel in (False, True):
            state['failed'] = not cancel
            def configure(screen):
                def interrupt(host, method, path):
                    if cancel and path.startswith('/shows/30/progress/'):
                        screen.cancel = True
                self.service.hook = interrupt
            for action in ('compare_shows', 'unwatched_by_show'):
                ok, screen = self.invoke('?action=' + action, setup_screen=configure)
                self.assertFalse(ok)
                self.assertEqual(screen.events.count(('close',)), 1)
                self.assertFalse(any(e[0] == 'search_select' for e in screen.events))
                self.assertEqual(bool(screen.details), not cancel)
                self.assertNotRegex(repr(screen.details), r'Synthetic show|Synthetic episode|Remaining:|Next S')

    @patch('resources.lib.trakt_views._now', return_value=datetime(2027, 1, 1, tzinfo=timezone.utc))
    def test_dashboard_highlights_link_to_current_season_and_invalidate_saved_links(self, clock):
        state = self.next_fixture()
        state['paused'] = True
        views = self.dashboard_views()
        before = len(self.service.requests)
        for feed, highlight, label in [('dashboard_paused', 'Latest pause S01E02 — 25%', 'With paused episodes'),
                ('dashboard_upcoming', 'Upcoming S01E03 — 2099-01-01 00:00 UTC', 'With upcoming episodes')]:
            success, shows = self.invoke('?' + urlsplit(views[feed]).query)
            self.assertTrue(success)
            [(detail, item, folder)] = shows.rows
            self.assertFalse(folder)
            self.assertIn(highlight, item.label)
            self.assertIn(highlight, item.tag.values['plot'])
            success, details = self.invoke('?' + urlsplit(detail).query)
            self.assertTrue(success)
            self.assertIn(highlight, details.details[-1][1])
            command = dict(item.actions)['Open season 1 (reads Trakt history)']
            target = command[len('Container.Update('):-1]
            route, params = routes.parse(urlsplit(target).query)
            self.assertEqual(route, 'trakt_feed_episodes')
            self.assertEqual(set(params), {'ref', 'item', 'feed', 'season'})
            self.assertEqual(params['feed'], feed)
            self.assertEqual(params['season'], 1)
            success, episodes = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            self.assertEqual(len(episodes.rows), 3)
            episode, tile, _ = episodes.rows[0]
            self.assertIn(('Open show progress (' + label + ')', 'Container.Update(' + views[feed] + ')'),
                          tile.actions)
            if feed == 'dashboard_paused':
                state['paused'] = False
            else:
                clock.return_value = datetime(2099, 1, 1, tzinfo=timezone.utc)
            for saved in (detail, target, episode):
                success, result = self.invoke('?' + urlsplit(saved).query)
                self.assertFalse(success)
                self.assertEqual(result.rows, [])
                self.assertNotIn('Synthetic', str(result.details))
        self.assertTrue(all(req[1] == 'GET' for req in self.service.requests[before:]))

    def test_dashboard_shows_recheck_progress_on_details_and_season_links(self):
        state = self.next_fixture()
        state['paused'] = True
        views = self.dashboard_views()
        start = len(self.service.requests)
        success, shows = self.invoke('?' + urlsplit(views['dashboard_all']).query)
        self.assertTrue(success)
        self.assertCountEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in shows.rows], ['20', '30'])
        self.assertTrue(all(not folder and item.tag.values['type'] == 'tvshow' for _, item, folder in shows.rows))
        self.assertFalse(any(event[0] in {'confirm', 'open'} for event in shows.events))
        paths = [urlsplit(req[2]).path for req in self.service.requests[start:]]
        for path in ('/users/me/lists/1/items', '/users/synthetic-owner/lists/2/items', '/sync/playback',
                     '/shows/20/progress/watched', '/shows/30/progress/watched', '/shows/20/seasons/1'):
            self.assertEqual(paths.count(path), 1)
        success, new = self.invoke('?' + urlsplit(views['dashboard_new']).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in new.rows], ['30'])
        started = views['dashboard_started']
        success, active = self.invoke('?' + urlsplit(started).query)
        self.assertTrue(success)
        [(detail, item, _)] = active.rows
        self.assertIn('1/2 aired watched', item.label)
        self.assertIn('Next S01E02', item.label)
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_dashboard_details')
        self.assertEqual(params['feed'], 'dashboard_started')
        self.assertRegex(params['item'], r'^[a-f0-9]{64}$')
        success, info = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        for field in ('Watched: 1/2 aired', 'Remaining: 1', 'Paused: 1', 'Upcoming: 1', 'Next S01E02'):
            self.assertIn(field, info.details[-1][1])
        command = dict(item.actions)['Browse seasons (reads Trakt history)']
        seasons = command[len('Container.Update('):-1]
        self.assertEqual(routes.parse(urlsplit(seasons).query), ('trakt_feed_seasons', params))
        success, listing = self.invoke('?' + urlsplit(seasons).query)
        self.assertTrue(success)
        [(episodes, season, _)] = listing.rows
        self.assertEqual(season.tag.values['ids'][0]['tvshow.trakt'], '20')
        self.assertIn(('Open show progress (In progress)', 'Container.Update(' + started + ')'), season.actions)
        before = len(self.service.requests)
        success, listing = self.invoke('?' + urlsplit(episodes).query)
        self.assertTrue(success)
        self.assertEqual([tile.tag.values['episode'] for _, tile, _ in listing.rows], [1, 2, 3])
        nested_paths = [urlsplit(req[2]).path for req in self.service.requests[before:]]
        for path in ('/sync/playback', '/shows/20/progress/watched', '/shows/20/seasons/1'):
            self.assertEqual(nested_paths.count(path), 1)
        episode = listing.rows[1][0]
        success, episode_info = self.invoke('?' + urlsplit(episode).query)
        self.assertTrue(success)
        self.assertIn('Synthetic episode 202', episode_info.details[-1][0])

        # Both aired episodes are now watched. A stale pause and a future episode remain.
        def completed(host, method, path):
            if path.startswith('/shows/20/progress/watched?'):
                return 200, {'seasons': [{'number': 1, 'episodes': [
                    {'number': n, 'completed': n < 3} for n in (1, 2, 3)]}]}
            return None
        self.service.hook = completed
        for saved in (detail, seasons, episodes, episode):
            success, stale = self.invoke('?' + urlsplit(saved).query)
            self.assertFalse(success)
            self.assertEqual(stale.rows, [])
            self.assertNotIn('Synthetic', str(stale.details))
        success, caught = self.invoke('?' + urlsplit(views['dashboard_current']).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in caught.rows], ['20'])
        self.assertIn('2/2 aired watched', caught.rows[0][1].label)
        self.assertTrue(all(req[1] == 'GET' for req in self.service.requests[start:]))

    def test_dashboard_late_history_failure_and_unknown_progress_remain_distinct(self):
        state = self.next_fixture(second_show_episodes=2)
        views = self.dashboard_views()
        state['failed'] = True
        success, failed = self.invoke('?' + urlsplit(views['dashboard_all']).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends, [(False, False)])
        state['failed'] = False
        evidence = []
        def unknown(host, method, path):
            if path.startswith('/shows/30/progress/watched?'):
                return 200, {'seasons': [{'number': 1, 'episodes': evidence}]}
            return None
        self.service.hook = unknown
        success, recovered = self.invoke('?' + urlsplit(views['dashboard_all']).query)
        self.assertTrue(success)
        self.assertEqual(len(recovered.rows), 2)
        detail = next(url for url, item, _ in recovered.rows if item.tag.values['ids'][0]['trakt'] == '30')
        success, info = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('Unknown watch status: 2', info.details[-1][1])
        self.assertIn('Next unknown', info.details[-1][1])
        # One known unwatched episode establishes a candidate but cannot rule out prior viewing.
        evidence.append({'number': 2, 'completed': False})
        success, mixed = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('Progress: Unknown', mixed.details[-1][1])
        self.assertIn('Unknown watch status: 1', mixed.details[-1][1])
        self.assertIn('Next S01E02', mixed.details[-1][1])
        for feed in ('dashboard_new', 'dashboard_current'):
            success, empty = self.invoke('?' + urlsplit(views[feed]).query)
            self.assertTrue(success)
            self.assertEqual(empty.rows, [])
            self.assertEqual(empty.ends, [(True, False)])
