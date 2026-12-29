"""Read costs for one list or the combined catalogue."""
from datetime import datetime
from unittest.mock import patch
from urllib.parse import urlsplit

from test_development_video import DevelopmentVideoTests, PagedFramedService, VideoScreen, video
from resources.lib import trakt_library


class TimingTests(DevelopmentVideoTests):
    def test_shutdown_during_timing_progress_construction_closes_without_open(self):
        screen = VideoScreen(self.service)
        screen.iscanceled = lambda: screen.events.append(('poll',))

        def progress():
            screen.abort = True
            return screen

        self.assertFalse(video._time_load(self.fail, screen, progress, screen, self.fail, single=True))
        self.assertEqual([event[0] for event in screen.events], ['confirm', 'close'])

    def test_timing_requires_explicit_consent_before_configuration_or_account_access(self):
        (self.install / 'resources/development.json').unlink()
        success, menu = self.invoke()
        self.assertTrue(success)
        self.assertEqual([(url, folder) for url, _, folder in menu.rows if 'time_catalogue' in url],
                         [('plugin://' + video.ADDON_ID + '/?action=time_catalogue', False)])
        success, picker = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        self.assertFalse(any('time_catalogue' in url for url, _, _ in picker.rows))
        for kwargs in ({'confirm': False}, {'abort_on_consent': True}):
            success, screen = self.invoke('?action=time_catalogue', **kwargs)
            self.assertFalse(success)
            [(kind, _, prompt)] = screen.events
            self.assertEqual(kind, 'confirm')
            for text in ('Trakt', '5 lists', '10,000', 'No watch history'):
                self.assertIn(text, prompt)
            self.assertEqual(screen.details, [])
        self.assertFalse(self.invoke('?action=time_catalogue&repeat=1')[0])
        self.assert_no_account_access()

    def test_list_timing_only_from_menu_with_explicit_consent(self):
        (self.install / 'resources/development.json').unlink()
        _, menu = self.invoke()
        target, item, folder = menu.rows[-1]
        self.assertEqual((target, item.label, folder), ('plugin://' + video.ADDON_ID + '/?action=time_list',
                                                      'Time one selected list (reads Trakt)', False))
        _, picker = self.invoke('?route=trakt_widget_menu')
        self.assertFalse(any('time_list' in url for url, _, _ in picker.rows))
        self.assertFalse(self.invoke('?action=time_list&ref=synthetic-private')[0])
        for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
            success, screen = self.invoke('?action=time_list', **kwargs)
            self.assertFalse(success)
            [(kind, _, prompt)] = screen.events
            self.assertEqual(kind, 'confirm')
            self.assertIn('Trakt', prompt)
            self.assertIn('No watch history', prompt)
            self.assertEqual(screen.details, [])
        self.assert_no_account_access()

    def test_list_timing_uses_saved_order_excludes_picker_and_reads_one_list(self):
        personal = self.catalogue_fixture()
        personal.append({'type': 'person', 'person': {'ids': {'trakt': 121}}})
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))[0])
        respond = self.service.hook

        def delayed(host, method, path):
            self.service.elapsed += 0.25
            return respond(host, method, path)

        def pause(screen):
            self.service.elapsed += delay

        self.service.hook = delayed
        # A long pause expires the list directory cache. Include its refresh in
        # elapsed time, still fetching only the chosen list's contents.
        for choice, source, skipped, delay, gets in ((0, 'synthetic-owner/lists/2', 0, 2, 4),
                                                     (1, 'me/lists/1', 1, 60, 6)):
            start = len(self.service.requests)
            success, screen = self.invoke('?action=time_list', search_answers=[choice], on_search_select=pause)
            self.assertTrue(success)
            self.assert_catalogue_reads(start)
            self.assertEqual(len(self.service.requests) - start, gets)
            items = [urlsplit(r[2]).path for r in self.service.requests[start:] if '/items?' in r[2]]
            self.assertEqual(items, ['/users/' + source + '/items'])
            self.assertEqual([e[0] for e in screen.events], ['confirm', 'open', 'update', 'close',
                                                          'search_select', 'open', 'update', 'close'])
            self.assertEqual(screen.events[4][2], ('List 1', 'List 2'))
            self.assertEqual((screen.rows, screen.ends), ([], [(False, False)]))
            [(_, report)] = screen.details
            self.assertIn(f'List load: {gets * 0.25:.2f} seconds', report)
            self.assertIn(f'Initial lookup: 0.75 seconds. Content load: {(gets - 3) * 0.25:.2f} seconds.', report)
            self.assertIn('Titles: 2. Movies: 1. Shows: 1.', report)
            self.assertIn(f'Unsupported entries skipped: {skipped}', report)
            self.assertNotRegex(repr((screen.events, screen.details)),
                                r'(?i)synthetic|twin|another movie|/users/|plugin://|[a-f0-9]{64}')

    def test_list_timing_can_reach_last_saved_list_beyond_catalogue_limit(self):
        self.assertTrue(self.invoke('?action=connect')[0])

        def directory(host, method, path):
            if path.startswith('/users/me/lists?'):
                return 200, [{'ids': {'trakt': i}, 'name': f'Synthetic {i}'} for i in range(10, 109)]

        self.service.hook = directory
        self.assertTrue(self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', list(range(100))))[0])
        start = len(self.service.requests)
        success, screen = self.invoke('?action=time_catalogue')
        self.assertFalse(success)
        self.assertEqual(self.service.requests[start:], [('api.trakt.tv', 'GET', '/users/settings', None)])
        [(_, message)] = screen.details
        self.assertIn('Content load failed.', message)
        self.assertIn('Open one selected list instead.', message)
        self.assertNotIn('shared wait', message)
        start = len(self.service.requests)
        success, screen = self.invoke('?action=time_list', search_answers=[99])
        self.assertTrue(success)
        self.assertEqual(screen.events[4][2], tuple(f'List {i}' for i in range(1, 101)))
        self.assert_catalogue_reads(start)
        self.assertEqual(len(self.service.requests) - start, 4)
        self.assertEqual(urlsplit(self.service.requests[-1][2]).path, '/users/synthetic-owner/lists/2/items')

    def test_list_timing_distinguishes_no_selection_from_empty_and_unsupported(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        success, screen = self.invoke('?action=time_list')
        self.assertFalse(success)
        self.assertIn('No selected lists', screen.details[0][1])
        self.assertNotIn('search_select', [e[0] for e in screen.events])
        self.assertTrue(self.invoke('?action=choose')[0])
        rows = []
        self.service.hook = lambda host, method, path: (200, rows) if '/items?' in path else None
        for skipped in (0, 1):
            success, screen = self.invoke('?action=time_list', search_answers=[0])
            self.assertTrue(success)
            [(_, report)] = screen.details
            self.assertIn('No supported titles', report)
            self.assertIn('Titles: 0. Movies: 0. Shows: 0.', report)
            self.assertIn('Movies: 0 released, 0 upcoming, 0 date unknown.', report)
            self.assertIn('Shows: 0 premiered, 0 upcoming, 0 date unknown.', report)
            self.assertIn(f'Unsupported entries skipped: {skipped}', report)
            rows.append({'type': 'person', 'person': {'ids': {'trakt': 121}}})

    def test_list_timing_back_invalid_choice_and_shutdown_never_fetch_titles(self):
        self.catalogue_fixture()
        for answer, abort in ((-1, False), (True, False), (2, False), (0, True)):
            start = len(self.service.requests)
            success, screen = self.invoke('?action=time_list', search_answers=[answer],
                                          on_search_select=lambda s: setattr(s, 'abort', abort))
            self.assertFalse(success)
            self.assertEqual(screen.details, [])
            self.assertEqual(screen.events.count(('close',)), 1)
            self.assertEqual(len(self.service.requests) - start, 3)
            self.assertFalse(any('/items?' in r[2] for r in self.service.requests[start:]))

    def test_list_timing_rechecks_selection_at_picker_and_account_after_read(self):
        self.catalogue_fixture()

        def reorder(screen):
            self.invoke('?action=choose', setup_screen=lambda s: setattr(s, 'answer', [1, 0]))

        start = len(self.service.requests)
        success, screen = self.invoke('?action=time_list', search_answers=[0], on_search_select=reorder)
        self.assertFalse(success)
        self.assertFalse(any('/items?' in r[2] for r in self.service.requests[start:]))
        self.assertIn('Content load failed.', screen.details[0][1])
        self.assertIn('changed', screen.details[0][1])

        def disconnect_on_close(screen):
            screen.on_close = lambda: self.invoke('?action=disconnect')

        success, screen = self.invoke('?action=time_list', search_answers=[0], on_search_select=disconnect_on_close)
        self.assertFalse(success)
        self.assertEqual(screen.events.count(('close',)), 2)
        self.assertIn('changed', screen.details[0][1])
        self.assertNotIn('Titles:', repr(screen.details))

    def test_list_timing_cancellation_or_later_page_failure_discards_counts(self):
        self.service = PagedFramedService(self)
        self.connect_and_choose_lists()

        def cancel_read(screen):
            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)

        for cancel in (True, False):
            start = len(self.service.requests)
            self.service.fail_later_page = not cancel
            success, screen = self.invoke('?action=time_list', search_answers=[1],
                                          on_search_select=cancel_read if cancel else None)
            self.assertFalse(success)
            self.assert_catalogue_reads(start)
            self.assertEqual(len(self.service.requests) - start, 4 if cancel else 5)
            self.assertEqual(screen.events.count(('close',)), 2)
            if cancel:
                self.assertEqual(screen.details, [])
            else:
                self.assertEqual(len(screen.details), 1)
                self.assertIn('Content load failed.', screen.details[0][1])
                self.assertNotRegex(repr(screen.details), r'List load|Titles:|synthetic|/users/|seconds|Initial lookup:')

    def test_timing_is_one_complete_read_per_confirmation_and_aggregate_only(self):
        personal = self.catalogue_fixture()
        personal.append({'type': 'person', 'person': {'ids': {'trakt': 121}}})
        respond = self.service.hook
        def delayed(host, method, path):
            self.service.elapsed += 0.25
            return respond(host, method, path)
        self.service.hook = delayed
        for _ in range(2):
            start = len(self.service.requests)
            before = len(self.factories)
            success, screen = self.invoke('?action=time_catalogue')
            self.assertTrue(success)
            self.assertEqual(len(self.factories), before + 1)
            self.assert_catalogue_reads(start)
            self.assertEqual(len(self.service.requests) - start, 5)
            self.assertEqual([e[0] for e in screen.events], ['confirm', 'open', 'update', 'close'])
            self.assertEqual(screen.rows, [])
            self.assertEqual(screen.ends, [(False, False)])
            [(_, report)] = screen.details
            self.assertIn('Catalogue load: 1.25 seconds', report)
            # Catalogue lookup resolves account-bound folders. Only the load reads the two indexes.
            self.assertIn('Initial lookup: 0.25 seconds. Content load: 1.00 seconds.', report)
            self.assertIn('Distinct titles: 3. Movies: 2. Shows: 1.', report)
            # The show is shared. A movie with the same numeric ID belongs only to one list.
            self.assertIn('Shared (2+ lists): 1. Only in one list: 2.', report)
            self.assertIn('Unsupported entries skipped: 1', report)
            self.assertIn('skin drawing', report)
            for private in ('Twin', 'Another movie', 'Synthetic', 'synthetic', 'trakt.tv',
                            '/users/', str(self.profile), 'plugin://'):
                self.assertNotIn(private, repr(screen.events) + repr(screen.details))
            for path in self.profile.rglob('*'):
                if path.is_file():
                    self.assertNotIn(b'1.25 seconds', path.read_bytes())
                    self.assertNotIn(b'Initial lookup:', path.read_bytes())

    def test_timing_empty_lists_report_zero_memberships_without_extra_reads(self):
        self.catalogue_fixture()
        start = len(self.service.requests)
        self.service.hook = lambda host, method, path: (200, []) if '/items?' in path else None
        success, screen = self.invoke('?action=time_catalogue')
        self.assertTrue(success)
        self.assert_catalogue_reads(start)
        self.assertEqual(len(self.service.requests) - start, 5)
        [(_, report)] = screen.details
        self.assertIn('No supported titles', report)
        self.assertIn('Distinct titles: 0. Movies: 0. Shows: 0.', report)
        self.assertIn('Shared (2+ lists): 0. Only in one list: 0.', report)
        self.assertIn('Movies: 0 released, 0 upcoming, 0 date unknown.', report)
        self.assertIn('Shows: 0 premiered, 0 upcoming, 0 date unknown.', report)

    @patch('resources.lib.trakt_views._now')
    def test_timing_counts_movie_midnight_and_shared_show_premiere_once_per_title(self, clock):
        personal = self.catalogue_fixture()
        personal[0]['movie']['released'] = '2026-01-01'
        personal[1]['show']['first_aired'] = '2026-01-01T01:00:01+01:00'
        personal.append({'type': 'show', 'show': {'ids': {'trakt': 32}, 'title': 'Private undated show'}})
        for instant, released, premiered in (
                ('2025-12-31T23:59:59+00:00', 0, 0),
                ('2026-01-01T00:00:00+00:00', 1, 0),
                ('2026-01-01T00:00:01+00:00', 1, 1)):
            with self.subTest(instant=instant):
                clock.return_value = datetime.fromisoformat(instant)
                start = len(self.service.requests)
                success, screen = self.invoke('?action=time_catalogue')
                self.assertTrue(success)
                self.assert_catalogue_reads(start)
                self.assertEqual(len(self.service.requests) - start, 5)
                [(_, report)] = screen.details
                self.assertIn('Distinct titles: 4. Movies: 2. Shows: 2.', report)
                self.assertIn('Shared (2+ lists): 1. Only in one list: 3.', report)
                self.assertIn(f'Movies: {released} released, {1 - released} upcoming, 1 date unknown.', report)
                self.assertIn(f'Shows: {premiered} premiered, {1 - premiered} upcoming, 1 date unknown.', report)
                self.assertNotRegex(repr((screen.details, screen.events)), r'Twin|Private undated|Another movie|2026-01')
                start = len(self.service.requests)
                success, screen = self.invoke('?action=time_list', search_answers=[0])
                self.assertTrue(success)
                self.assert_search_list_reads(start, 'me/lists/1')
                [(_, report)] = screen.details
                self.assertIn('Titles: 3. Movies: 1. Shows: 2.', report)
                self.assertIn(f'Movies: {released} released, {1 - released} upcoming, 0 date unknown.', report)
                self.assertIn(f'Shows: {premiered} premiered, {1 - premiered} upcoming, 1 date unknown.', report)
                self.assertNotRegex(repr((screen.details, screen.events)), r'Twin|Private undated|Another movie|2026-01')

    def test_timing_malformed_membership_or_date_suppresses_the_entire_report(self):
        self.catalogue_fixture()
        catalogue = trakt_library.Library.widget_catalogue

        def damage_last_row(library, feed, ref):
            result = catalogue(library, feed, ref)
            last = result['items'][-1]
            if value is None:
                del last[field]
            else:
                last[field] = value
            return result

        with patch.object(trakt_library.Library, 'widget_catalogue', damage_last_row):
            invalid = {'list_count': (None, 0, 6, True, 1.0, 'synthetic-private'),
                       'release_status': (None, False, 'unknown_date', 'synthetic-private')}
            for field, values in invalid.items():
                for value in values:
                    with self.subTest(field=field, value=value):
                        start = len(self.service.requests)
                        success, screen = self.invoke('?action=time_catalogue')
                        self.assertFalse(success)
                        self.assertEqual(len(self.service.requests) - start, 5)
                        self.assertEqual(screen.events.count(('close',)), 1)
                        [(_, message)] = screen.details
                        self.assertIn('Content load failed. The view could not be loaded safely.', message)
                        self.assertIn('Local connection status (no network)', message)
                        self.assertNotRegex(message, r'seconds|Distinct titles:|synthetic')

    def test_list_timing_invalid_date_suppresses_every_count_and_time(self):
        self.catalogue_fixture()
        load = trakt_library.Library.widget_list
        def bad_date(library, ref):
            result = load(library, ref)
            result['items'][-1]['release_status'] = 'synthetic-private'
            return result
        start = len(self.service.requests)
        with patch.object(trakt_library.Library, 'widget_list', bad_date):
            ok, screen = self.invoke('?action=time_list', search_answers=[0])
        self.assertFalse(ok)
        self.assert_search_list_reads(start, 'me/lists/1')
        [(_, message)] = screen.details
        self.assertIn('Content load failed.', message)
        self.assertNotRegex(message, r'seconds|Titles:|Movies:|Shows:|synthetic')

    def test_timing_rejects_invalid_clock_samples_without_partial_measurements(self):
        self.catalogue_fixture()
        for action, ticks, gets in (('time_catalogue', [0, float('nan'), 2], 1),
                                    ('time_catalogue', [1, 3, 2], 5),
                                    ('time_catalogue', [-1e308, 0.0, 1e308], 5),
                                    ('time_list', [False, 1, 2, 3], 0),
                                    ('time_list', [-1e308, 1e308, 1e308, 1e308], 3),
                                    ('time_list', [0, 2, 1, 3], 3),
                                    ('time_list', [0, 1, 2, float('inf')], 4)):
            with self.subTest(action=action, ticks=ticks):
                start = len(self.service.requests)
                ok, screen = self.invoke('?action=' + action, search_answers=[0], timing_clock=iter(ticks).__next__)
                self.assertFalse(ok)
                self.assert_catalogue_reads(start)
                self.assertEqual(len(self.service.requests) - start, gets)
                if gets == 3:
                    self.assert_search_list_reads(start)
                [(_, message)] = screen.details
                self.assertIn('failed.', message)
                self.assertNotRegex(message.lower(), r'seconds|titles:|movies:|shows:|synthetic|\bnan\b|\binf\b')

    def test_timing_missing_selection_identifies_stage_before_any_item_read(self):
        self.catalogue_fixture()
        self.service.hook = lambda host, method, path: (200, []) if '/likes/lists?' in path else None
        for action, stage in (('time_list', 'Initial lookup'), ('time_catalogue', 'Content load')):
            start = len(self.service.requests)
            ok, screen = self.invoke('?action=' + action)
            self.assertFalse(ok)
            self.assert_search_list_reads(start)
            [(_, message)] = screen.details
            self.assertIn(stage + ' failed.', message)
            self.assertIn('Check saved lists', message)
            self.assertNotRegex(message, r'seconds|Titles:|Synthetic|/users/|plugin://|[a-f0-9]{64}')
            self.assertNotIn('search_select', [e[0] for e in screen.events])

    def test_timing_content_limit_blocks_next_lookup_until_manual_retry(self):
        self.catalogue_fixture()
        original = self.service.hook
        self.service.hook = lambda host, method, path: (429, {'error': 'private quota'}) if '/items?' in path else None
        start = len(self.service.requests)
        ok, screen = self.invoke('?action=time_list', search_answers=[1])
        self.assertFalse(ok)
        self.assert_search_list_reads(start, 'synthetic-owner/lists/2')
        self.service.hook = original
        start = len(self.service.requests)
        ok, blocked = self.invoke('?action=time_catalogue')
        self.assertFalse(ok)
        self.assertEqual(len(self.service.requests), start)
        for result, stage in ((screen, 'Content load'), (blocked, 'Initial lookup')):
            [(_, message)] = result.details
            self.assertIn(stage + ' failed.', message)
            self.assertIn('Local connection status (no network)', message)
            self.assertIn('Do not retry', message)
            self.assertNotRegex(message, r'private quota|seconds|Titles:|Synthetic|/users/|plugin://|[a-f0-9]{64}')
            self.assertNotIn(str(self.profile), message)
        self.assert_wait('60 seconds remaining', self.service.wall())
        self.service.elapsed += 61
        ok, recovered = self.invoke('?action=time_catalogue')
        self.assertTrue(ok)
        self.assert_catalogue_reads(start)
        self.assertEqual(len(self.service.requests) - start, 5)
        self.assertIn('Distinct titles: 3.', recovered.details[0][1])

    def test_timing_cancel_during_request_closes_once_and_suppresses_report(self):
        self.catalogue_fixture()
        start = len(self.service.requests)
        def configure(screen):
            self.service.cancel_on_read = lambda: setattr(screen, 'cancel', True)
        success, screen = self.invoke('?action=time_catalogue', setup_screen=configure)
        self.assertFalse(success)
        self.assertEqual(screen.events.count(('close',)), 1)
        self.assertEqual(screen.details, [])
        self.assertEqual(len(self.service.requests) - start, 1)
        self.assert_catalogue_reads(start)

    def test_disconnect_during_final_monitor_poll_hides_timing_and_counts(self):
        self.catalogue_fixture()
        report = video._timing_report
        disconnected = []

        def configure(screen):
            original = screen.abortRequested

            def disconnect():
                screen.abortRequested = original
                disconnected.append(self.invoke('?action=disconnect')[0])
                return False

            def prepare(*args, **kwargs):
                message = report(*args, **kwargs)
                screen.abortRequested = disconnect
                return message

            replacement = patch.object(video, '_timing_report', prepare)
            replacement.start()
            self.addCleanup(replacement.stop)

        success, screen = self.invoke('?action=time_catalogue', setup_screen=configure)
        self.assertEqual(disconnected, [True])
        self.assertFalse(success)
        self.assertNotIn('Distinct titles', repr(screen.details))
        self.assertNotIn('seconds', repr(screen.details))

    def test_timing_guard_after_progress_closes_discards_stale_counts(self):
        self.catalogue_fixture()
        def configure(screen):
            screen.on_close = lambda: self.invoke('?action=disconnect')
        success, screen = self.invoke('?action=time_catalogue', setup_screen=configure)
        self.assertFalse(success)
        self.assertEqual(len(screen.details), 1)
        self.assertIn('changed', screen.details[0][1])
        self.assertNotIn('Distinct titles', repr(screen.details))

    def test_timing_disconnected_or_failed_never_logs_in_or_exposes_error_text(self):
        success, screen = self.invoke('?action=time_catalogue')
        self.assertFalse(success)
        self.assertEqual(self.service.requests, [])
        self.assertNotIn('seconds', repr(screen.details))
        self.catalogue_fixture()
        start = len(self.service.requests)
        def fail(host, method, path):
            if '/lists/2/items?' in path:
                return 503, {'error': 'private account https://example.invalid/private'}
        self.service.hook = fail
        success, screen = self.invoke('?action=time_catalogue')
        self.assertFalse(success)
        self.assert_catalogue_reads(start)
        self.assertEqual(len(screen.details), 1)
        self.assertEqual(screen.events.count(('close',)), 1)
        for private in ('Distinct titles', 'seconds', 'private account', 'https://', 'Synthetic',
                        'synthetic', str(self.profile)):
            self.assertNotIn(private, repr(screen.details))
