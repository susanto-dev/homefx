"""Saved episode windows, nested links and next aired episodes."""
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests, VideoScreen, routes


class SelectedEpisodesTests(DevelopmentVideoTests):
    @patch('resources.lib.trakt_views._now', return_value=datetime(2021, 1, 1, tzinfo=timezone.utc))
    def test_selected_windows_share_reads_and_expire_nested_links_after_restart(self, clock):
        self.next_fixture(second_show_episodes=23)
        views = self.selected_episode_views()
        start = len(self.service.requests)
        for feed in ('selected_recent_7', 'selected_recent_30', 'selected_today', 'selected_upcoming_7'):
            future = feed == 'selected_upcoming_7'
            clock.return_value = datetime(2020, 12, 31, tzinfo=timezone.utc) if future else datetime(
                2021, 1, 1, tzinfo=timezone.utc)
            target, page = views[feed]
            success, result = self.invoke('?' + urlsplit(target).query)
            self.assertTrue(success)
            # Episode 3 of each show is dated 2099 and outside these windows.
            self.assertEqual(len(result.rows), 22)
            self.assertIn('2021-01-01 00:00 UTC', result.rows[0][1].label)
            success, first = self.invoke('?' + urlsplit(page).query)
            self.assertTrue(success)
            success, second = self.invoke('?' + urlsplit(first.rows[-1][0]).query)
            self.assertTrue(success)
            self.assertEqual(second.rows[-1][0], result.rows[-1][0])
            detail, item, _ = second.rows[-1]
            self.assertTrue(self.invoke('?' + urlsplit(detail).query)[0])
            action = dict(item.actions)['Browse seasons (reads Trakt history)']
            seasons = action[len('Container.Update('):-1]
            success, listing = self.invoke('?' + urlsplit(seasons).query)
            self.assertTrue(success)
            episodes = listing.rows[0][0]
            before = len(self.service.requests)
            success, listing = self.invoke('?' + urlsplit(episodes).query)
            self.assertTrue(success)
            self.assertEqual(len(listing.rows), 23)
            episode, tile, _ = listing.rows[-1]
            self.assertIn('Container.Update(' + target + ')', dict(tile.actions).values())
            paths = [urlsplit(req[2]).path for req in self.service.requests[before:]]
            for path in ('/sync/playback', '/shows/30/progress/watched', '/shows/30/seasons/1'):
                self.assertEqual(paths.count(path), 1)
            clock.return_value = datetime(2021, 2, 1, tzinfo=timezone.utc)
            for saved in (detail, seasons, episodes, episode):
                success, stale = self.invoke('?' + urlsplit(saved).query)
                self.assertFalse(success)
                self.assertEqual(stale.rows, [])
                self.assertNotIn('Synthetic', str(stale.details))
        reads = self.service.requests[start:]
        self.assertTrue(all(req[1] == 'GET' and not req[2].startswith('/calendars/') for req in reads))

    def test_selected_episode_rows_join_overlapping_lists_once_and_revalidate_nested_links(self):
        state = self.next_fixture()
        state['paused'] = True
        views = self.selected_episode_views()
        for feed, expected in [('selected_continue', ['202']), ('next', ['202', '301']),
                               ('selected_upcoming', ['203']), ('selected_unwatched', ['202', '301'])]:
            with self.subTest(feed=feed):
                start = len(self.service.requests)
                target, page = views[feed]
                success, listing = self.invoke('?' + urlsplit(target).query)
                self.assertTrue(success)
                self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in listing.rows], expected)
                self.assertFalse(any(event[0] in {'confirm', 'open'} for event in listing.events))
                paths = [urlsplit(req[2]).path for req in self.service.requests[start:]]
                self.assertEqual(paths.count('/sync/playback'), 1)
                for show in (20, 30):
                    self.assertEqual(paths.count(f'/shows/{show}/progress/watched'), 1)
                    self.assertEqual(paths.count(f'/shows/{show}/seasons/1'), 1)
                self.assertFalse(any(path.startswith('/calendars/') for path in paths))
                detail, item, folder = listing.rows[0]
                self.assertFalse(folder)
                route, params = routes.parse(urlsplit(detail).query)
                self.assertEqual(route, 'trakt_selected_details')
                self.assertEqual(params['feed'], feed)
                self.assertEqual(dict(item.actions)['Open paged list'], 'Container.Update(' + page + ')')
                if feed == 'selected_continue':
                    continued = detail
                    command = dict(item.actions)['Browse seasons (reads Trakt history)']
                    seasons = command[len('Container.Update('):-1]
                    self.assertEqual(routes.parse(urlsplit(seasons).query), ('trakt_feed_seasons', params))

        success, info = self.invoke('?' + urlsplit(continued).query)
        self.assertTrue(success)
        self.assertIn('Synthetic episode 202', info.details[-1][0])
        success, listing = self.invoke('?' + urlsplit(seasons).query)
        self.assertTrue(success)
        episodes = listing.rows[0][0]
        success, listing = self.invoke('?' + urlsplit(episodes).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['episode'] for _, item, _ in listing.rows], [1, 2, 3])
        self.assertIn('Container.Update(' + views['selected_continue'][0] + ')',
                      dict(listing.rows[0][1].actions).values())
        # The show is still selected but the pause no longer exists.
        state['paused'] = False
        for saved in (continued, seasons, episodes):
            success, stale = self.invoke('?' + urlsplit(saved).query)
            self.assertFalse(success)
            self.assertEqual(stale.rows, [])
            self.assertNotIn('Synthetic episode 202', str(stale.details))
        success, empty = self.invoke('?' + urlsplit(views['selected_continue'][0]).query)
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.assertEqual(empty.ends, [(True, False)])

    def test_selected_episode_direct_page_fails_on_late_history_error_and_recovers(self):
        # One future episode per show, leaving 21 aired unwatched episodes.
        state = self.next_fixture(second_show_episodes=21)
        target, page = self.selected_episode_views()['selected_unwatched']
        start = len(self.service.requests)
        state['failed'] = True
        success, failed = self.invoke('?' + urlsplit(page).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends, [(False, False)])
        self.assertEqual([urlsplit(req[2]).path for req in self.service.requests[start:] if '/progress/' in req[2]],
                         ['/shows/20/progress/watched', '/shows/30/progress/watched'])
        state['failed'] = False
        success, recovered = self.invoke('?' + urlsplit(page).query)
        self.assertTrue(success)
        self.assertEqual(len(recovered.rows), 21)
        following, next_item, folder = recovered.rows[-1]
        self.assertTrue(folder)
        self.assertEqual(next_item.label, 'Next page')
        success, last = self.invoke('?' + urlsplit(following).query)
        self.assertTrue(success)
        self.assertEqual(last.rows[0][0], page)
        self.assertEqual(last.rows[1][1].tag.values['ids'][0]['trakt'], '202')
        success, widget = self.invoke('?' + urlsplit(target).query)
        self.assertTrue(success)
        self.assertEqual(len(widget.rows), 21)
        self.assertEqual([row[0] for row in recovered.rows[:-1] + last.rows[1:]],
                         [row[0] for row in widget.rows])
        self.assertTrue(all(req[1] == 'GET' for req in self.service.requests[start:]))

    def test_selected_next_widget_reopens_deduplicates_and_orders_current_episodes(self):
        state = self.next_fixture()
        start = len(self.service.requests)
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        source = next(target for target, _, _ in menu.rows if 'route=trakt_next_sources' in target)
        success, sources = self.invoke('?' + urlsplit(source).query)
        self.assertTrue(success)
        self.assertEqual(len(sources.rows), 1)
        self.assertTrue(all(request[2] == '/users/settings' for request in self.service.requests[start:]))
        feed = sources.rows[0][0]
        route, params = routes.parse(urlsplit(feed).query)
        self.assertEqual(route, 'trakt_next')
        self.assertEqual(set(params), {'ref'})
        self.assertRegex(params['ref'], r'^[a-f0-9]{64}$')
        for _ in range(2):
            before = len(self.service.requests)
            success, episodes = self.invoke('?' + urlsplit(feed).query)
            self.assertTrue(success)
            self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in episodes.rows], ['301', '202'])
            self.assertEqual(episodes.rows[0][1].label, 'Synthetic show 30 — S1E1 — Synthetic episode 301')
            self.assertEqual([item.tag.values['episode'] for _, item, _ in episodes.rows], [1, 2])
            self.assertTrue(all(not folder and item.tag.values['type'] == 'episode'
                                for _, item, folder in episodes.rows))
            paths = [request[2] for request in self.service.requests[before:]]
            self.assertEqual(paths.count('/shows/20/seasons?extended=full'), 1)
            self.assertEqual(sum(path.startswith('/sync/playback?') for path in paths), 1)
            self.assertFalse(any(event[0] in {'confirm', 'open'} for event in episodes.events))
        detail = episodes.rows[1][0]
        route, params = routes.parse(urlsplit(detail).query)
        self.assertEqual(route, 'trakt_next_details')
        self.assertEqual(set(params), {'ref', 'item'})
        self.assertRegex(params['item'], r'^[a-f0-9]{64}$')
        success, screen = self.invoke('?' + urlsplit(detail).query)
        self.assertTrue(success)
        self.assertIn('Synthetic episode 202', screen.details[-1][0])
        self.assertIn('Metadata only', screen.details[-1][1])
        self.assertFalse(any(event[0] == 'confirm' for event in screen.events))
        state['paused'] = True
        success, episodes = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        self.assertEqual([item.tag.values['ids'][0]['trakt'] for _, item, _ in episodes.rows], ['202', '301'])
        self.assertEqual(self.invoke('?route=trakt_next_sources')[1].rows[0][0], feed)
        state['failed'] = True
        success, failed = self.invoke('?' + urlsplit(feed).query)
        self.assertFalse(success)
        self.assertEqual(failed.rows, [])
        self.assertEqual(failed.ends[-1], (False, False))
        state.update(failed=False, remove=True)
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        success, remaining = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        self.assertEqual(len(remaining.rows), 1)
        self.assertTrue(all(request[1] == 'GET' for request in self.service.requests[start:]))
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        self.assertFalse(self.invoke('?' + urlsplit(feed).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertEqual(len(self.service.requests), before)

    def test_episode_feeds_browse_the_source_show_with_private_scoped_routes(self):
        state = self.next_fixture()
        state['paused'] = True
        state['calendar'] = True
        original = self.service.respond
        calendar_path = '/calendars/my/shows/2026-11-14/7?extended=full'
        def respond(host, method, path, body, headers):
            if path == '/shows/20/seasons/1?extended=full':
                status, rows = original(host, method, path, body, headers)
                rows[2]['first_aired'] = '2026-11-15T18:00:00Z'
                return status, rows
            if path == '/shows/20/seasons/1/episodes/2?extended=full':
                return 200, {'season': 1, 'number': 2, 'ids': {'trakt': 202},
                    'title': 'Synthetic episode 202', 'first_aired': '2020-01-01T00:00:00Z'}
            if path == calendar_path:
                return 200, ([{'first_aired': '2026-11-15T18:00:00Z',
                    'show': {'ids': {'trakt': 20}, 'title': 'Synthetic show 20'},
                    'episode': {'ids': {'trakt': 203}, 'title': 'Synthetic episode 203',
                        'season': 1, 'number': 3, 'first_aired': '2026-11-15T18:00:00Z'}}]
                    if state['calendar'] else [])
            return original(host, method, path, body, headers)
        self.service.respond = respond
        captured = []
        with patch('resources.lib.trakt_library.trakt_views._now',
                   return_value=datetime(2026, 11, 14, 12, tzinfo=timezone.utc)):
            for feed in ('continue', 'next', 'calendar', 'calendar_selected'):
                with self.subTest(feed=feed):
                    start = len(self.service.requests)
                    family = 'calendar' if feed == 'calendar_selected' else feed
                    success, sources = self.invoke('?route=trakt_' + family + '_sources')
                    self.assertTrue(success)
                    feed_target = sources.rows[1 if feed == 'calendar_selected' else 0][0]
                    success, listing = self.invoke('?' + urlsplit(feed_target).query)
                    self.assertTrue(success)
                    source = next(row for row in listing.rows
                                  if row[1].tag.values['ids'][0]['tvshow.trakt'] == '20')
                    self.assertFalse(source[2])
                    self.assertEqual(routes.parse(urlsplit(source[0]).query)[0],
                                     'trakt_' + family + '_details')
                    command = next(command for label, command in source[1].actions
                                   if label == 'Browse seasons (reads Trakt history)')
                    season_target = command[len('Container.Update('):-1]
                    route, scope = routes.parse(urlsplit(season_target).query)
                    self.assertEqual(route, 'trakt_feed_seasons')
                    self.assertEqual(set(scope), {'feed', 'ref', 'item'})
                    self.assertEqual(scope['feed'], feed)
                    self.assertTrue(all(len(scope[field]) == 64 for field in ('ref', 'item')))
                    self.assertNotIn('Synthetic', season_target)
                    success, seasons = self.invoke('?' + urlsplit(season_target).query)
                    self.assertTrue(success)
                    self.assertEqual([item.label for _, item, _ in seasons.rows], ['Season 1'])
                    self.assertEqual(seasons.rows[0][1].tag.values['ids'][0]['tvshow.trakt'], '20')
                    episode_target = seasons.rows[0][0]
                    self.assertEqual(routes.parse(urlsplit(episode_target).query),
                                     ('trakt_feed_episodes', dict(scope, season=1)))
                    success, episodes = self.invoke('?' + urlsplit(episode_target).query)
                    self.assertTrue(success)
                    self.assertEqual([item.tag.values['episode'] for _, item, _ in episodes.rows], [1, 2, 3])
                    self.assertTrue(all(item.tag.values['ids'][0]['tvshow.trakt'] == '20'
                                        and not folder for _, item, folder in episodes.rows))
                    back = {'continue': 'Open Continue watching', 'next': 'Open Next aired',
                            'calendar': 'Open personal calendar',
                            'calendar_selected': 'Open Personal calendar — selected shows only'}[feed]
                    self.assertIn((back, 'Container.Update(' + feed_target + ')'), episodes.rows[0][1].actions)
                    command = next(command for label, command in episodes.rows[0][1].actions
                                   if label == 'Aired unwatched episodes in this season')
                    filtered = command[len('Container.Update('):-1]
                    success, episodes = self.invoke('?' + urlsplit(filtered).query)
                    self.assertTrue(success)
                    self.assertEqual([item.tag.values['episode'] for _, item, _ in episodes.rows], [2])
                    detail = episodes.rows[0][0]
                    self.assertEqual(routes.parse(urlsplit(detail).query),
                        ('trakt_feed_episode_details', dict(scope, season=1, episode=2)))
                    success, details = self.invoke('?' + urlsplit(detail).query)
                    self.assertTrue(success)
                    self.assertIn('Synthetic episode 202', details.details[-1][0])
                    self.assertIn('Metadata only', details.details[-1][1])
                    self.assertEqual(details.ends, [])
                    reads = self.service.requests[start:]
                    self.assertTrue(all(request[1] == 'GET' for request in reads))
                    if feed in {'continue', 'calendar'}:
                        self.assertFalse(any('/lists' in request[2] for request in reads))
                    self.assertFalse(any('/shows/202/' in request[2] or '/shows/203/' in request[2]
                                         for request in reads))
                    captured.append((season_target, detail))
            # Saved links remain scoped to current feed membership, not just a show ID.
            state.update(paused=False, calendar=False, remove=True)
            for season_target, detail in captured:
                success, seasons = self.invoke('?' + urlsplit(season_target).query)
                self.assertFalse(success)
                self.assertEqual(seasons.rows, [])
                self.assertEqual(seasons.ends[-1], (False, False))
                success, details = self.invoke('?' + urlsplit(detail).query)
                self.assertFalse(success)
                self.assertEqual(details.rows, [])
                self.assertEqual(details.ends, [])
        self.invoke('?action=disconnect')
        before = len(self.service.requests)
        for season_target, detail in captured:
            self.assertFalse(self.invoke('?' + urlsplit(season_target).query)[0])
            self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertEqual(len(self.service.requests), before)

    def test_selected_next_rechecks_saved_selection_and_account_before_old_details(self):
        self.next_fixture()
        success, sources = self.invoke('?route=trakt_next_sources')
        self.assertTrue(success)
        feed = sources.rows[0][0]
        success, episodes = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        detail = episodes.rows[0][0]
        with patch.object(VideoScreen, 'multiselect', return_value=[]):
            self.assertTrue(self.invoke('?action=choose')[0])
        start = len(self.service.requests)
        success, empty = self.invoke('?' + urlsplit(feed).query)
        self.assertTrue(success)
        self.assertEqual(empty.rows, [])
        self.assertEqual(empty.ends[-1], (True, False))
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertFalse(any(request[2].startswith(('/shows/', '/sync/playback'))
                             for request in self.service.requests[start:]))
        self.invoke('?action=disconnect')
        self.service.account = 'b'
        self.connect_and_choose_lists()
        self.assertFalse(self.invoke('?' + urlsplit(feed).query)[0])
        self.assertFalse(self.invoke('?' + urlsplit(detail).query)[0])
        self.assertNotEqual(self.invoke('?route=trakt_next_sources')[1].rows[0][0], feed)
