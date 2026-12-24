"""Widget setup, symptom help and private local wait diagnostics."""
from contextlib import closing
import os
import sqlite3
from unittest.mock import patch

from test_development_video import (
    DevelopmentVideoTests, CONFIG, WIDGET_TOPICS, WIDGET_SYMPTOMS, video, service_runtime,
)


class LocalHelpTests(DevelopmentVideoTests):
    def test_widget_setup_and_local_info_work_without_configuration_or_account_io(self):
        (self.install / 'resources/development.json').unlink()
        success, menu = self.invoke('?route=trakt_widget_menu')
        self.assertTrue(success)
        self.assertEqual(len(menu.rows), 10)
        self.assertTrue(all(folder for _, _, folder in menu.rows))
        self.assertEqual(menu.details, [])
        success, info = self.invoke('?action=device_info', local_info=lambda: 'Local synthetic build information')
        self.assertTrue(success)
        self.assertEqual(info.details[-1][1], 'Local synthetic build information')
        self.assertEqual(self.paths, [])
        self.assertEqual(self.factories, [])
        self.assertEqual(self.service.requests, [])
        self.assertFalse(self.profile.exists())

    def test_widget_help_symptoms_keep_focus_in_both_menus_without_account_access(self):
        choices = [3, 0, 2, 4, 1]
        success, screen = self.local_widget_help(
            symptom_menus=(1, 2, 3, 4, 5, 6, 8), search_answers=[4, *choices, -1, 4, -1, -1])
        self.assertTrue(success)
        self.assertEqual([event[-1] for event in screen.events], [0, 0, *choices, 4, 1, 4])
        self.assertEqual([title for title, _ in screen.details],
                         ['Widget setup — ' + WIDGET_SYMPTOMS[i] for i in choices])
        guidance = [('Check saved lists (reads Trakt list names)',), ('Local Trakt wait',),
                    ('Device / build information (no network)',), ('Next', 'Continue'), ('Back', 'focus')]
        for index, (_, body) in zip(choices, screen.details, strict=True):
            for phrase in guidance[index]:
                self.assertIn(phrase, body)
        self.assertNotRegex(str(screen.details), r'synthetic|plugin://|https?://|special://')

    def test_widget_help_invalid_symptom_stops_without_opening_a_viewer_or_returning_to_parent(self):
        for answer in (-2, len(WIDGET_SYMPTOMS), True, False, None, 1.0, -1.0, 'synthetic-private'):
            with self.subTest(answer=answer):
                success, screen = self.local_widget_help(symptom_menus=(1,), search_answers=[4, answer, -1])
                self.assertFalse(success)
                self.assertEqual(len(screen.events), 2)
                self.assertEqual(screen.details, [])

    def test_widget_help_abort_in_symptom_picker_or_viewer_stops_both_menus(self):
        def stop_in_picker(screen):
            if len(screen.events) == 2:
                screen.abort = True

        def stop_in_viewer(screen):
            viewer = screen.textviewer
            def show(title, body):
                viewer(title, body)
                screen.abort = True
            screen.textviewer = show

        for setup, select, viewers in ((None, stop_in_picker, 0), (stop_in_viewer, None, 1)):
            with self.subTest(viewers=viewers):
                success, screen = self.local_widget_help(
                    symptom_menus=(1,), search_answers=[4, 0, -1, -1],
                    setup_screen=setup, on_search_select=select)
                self.assertFalse(success)
                self.assertEqual((len(screen.events), len(screen.details)), (2, viewers))

    def test_widget_help_returns_to_the_last_topic_then_back_exits_locally(self):
        seen = []
        choices = [2, 0, 3, 1]
        success, screen = self.local_widget_help(search_answers=choices + [-1],
            on_search_select=lambda dialog: seen.append(len(dialog.details)))
        self.assertTrue(success)
        self.assertEqual(seen, [0, 1, 2, 3, 4])
        self.assertEqual([event[-1] for event in screen.events], [0] + choices)
        self.assertEqual([title for title, _ in screen.details],
                         ['Widget setup — ' + WIDGET_TOPICS[i] for i in choices])
        self.assertNotRegex(str(screen.details), r'synthetic|plugin://|https?://|special://')

    def test_widget_help_back_and_invalid_topic_indexes_do_not_open_a_viewer(self):
        for answer in (-1, -2, len(WIDGET_TOPICS), True, False, None, 1.0, -1.0, 'synthetic-private'):
            with self.subTest(answer=answer):
                success, screen = self.local_widget_help(search_answers=[answer, -1])
                self.assertEqual(success, type(answer) is int and answer == -1)
                self.assertEqual(len(screen.events), 1)
                self.assertEqual(screen.details, [])

    def test_widget_help_abort_suppresses_every_subsequent_dialog(self):
        def abort(screen):
            screen.abort = True

        def stop_in_viewer(screen):
            viewer = screen.textviewer
            def show(title, body):
                viewer(title, body)
                abort(screen)
            screen.textviewer = show

        for setup, select, menus, viewers in ((abort, None, 0, 0), (None, abort, 1, 0), (stop_in_viewer, None, 1, 1)):
            with self.subTest(menus=menus, viewers=viewers):
                success, screen = self.local_widget_help(setup_screen=setup, on_search_select=select,
                                                         search_answers=[0, -1])
                self.assertFalse(success)
                self.assertEqual((len(screen.events), len(screen.details)), (menus, viewers))

    def test_status_uses_fixed_guidance_even_for_an_unrecognized_local_state(self):
        for state, label, guidance in (
                ('refresh_required', 'refresh required', 'The next online read may need to refresh your login.'),
                ('synthetic-private', 'unavailable', 'Keep the row and note where the check failed.')):
            with self.subTest(label=label), patch.object(video.trakt_tokens, 'TokenStore') as store:
                store.return_value.snapshot.return_value.state = state
                success, screen = self.invoke('?action=status')
                self.assertTrue(success)
                [(_, message)] = screen.details
                self.assertIn(f'Local status: {label}. No network test was run.', message)
                self.assertIn(guidance, message)
                self.assertNotIn('synthetic', message)
                self.assertFalse(self.factories or self.service.requests)

    def test_local_wait_requires_consent_and_does_not_create_a_missing_limiter(self):
        for kwargs in ({'confirm': False}, {'confirm': 1}, {'abort_on_consent': True}):
            success, screen = self.invoke('?action=status', **kwargs)
            self.assertFalse(success)
            self.assertFalse(screen.details or self.paths or self.profile.exists())
        self.assert_wait('no record')
        profile = video.development_config.scoped_profile(self.profile, CONFIG)
        self.assertFalse((profile / 'limits').exists())

    def test_local_wait_uses_trakt_deadline_only_and_never_reserves_or_changes_limits(self):
        profile = video.development_config.scoped_profile(self.profile, CONFIG)
        other = service_runtime.RequestLimits(profile, 'realdebrid', clock=lambda: 1000)
        self.assertEqual(other.reserve(), 0)
        other.observe(429, {'Retry-After': '9000'})
        self.assert_wait('none active')
        trakt = service_runtime.RequestLimits(profile, 'trakt', clock=lambda: 1000)
        trakt.observe(429, {'Retry-After': '3601'})
        path = profile / 'limits/requests.sqlite3'
        original = path.read_bytes()
        for now, expected in ((999, 'unavailable'), (1000, 'more than one hour'),
                              (1001, '3600 seconds remaining'), (4559.75, '42 seconds remaining'),
                              (4600.75, '1 second remaining'), (4601, 'none active')):
            with self.subTest(now=now):
                self.assert_wait(expected, now)
                self.assertTrue(original == path.read_bytes())
        self.assertEqual(trakt.reserve(), 3600)

    def test_local_wait_busy_sidecar_or_damaged_store_never_claims_clearance(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        path = self.factories[-1] / 'limits/requests.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            db.execute('BEGIN EXCLUSIVE')
            self.assert_wait('unavailable', self.service.wall())
            db.rollback()
        for suffix in ('-journal', '-wal', '-shm'):
            sidecar = path.with_name(path.name + suffix)
            sidecar.write_bytes(b'synthetic-private')
            self.assert_wait('unavailable', self.service.wall())
            self.assertEqual(sidecar.read_bytes(), b'synthetic-private')
            sidecar.unlink()
        with closing(sqlite3.connect(path)) as db:
            db.execute("UPDATE state SET cooldown=-1 WHERE provider='trakt'")
            db.commit()
        self.assert_wait('unavailable', self.service.wall())
        path.write_bytes(b'synthetic-private')
        self.assert_wait('unavailable', self.service.wall())
        self.assertEqual(path.read_bytes(), b'synthetic-private')

    def test_local_wait_leaves_wal_database_without_sidecars_untouched(self):
        self.assertTrue(self.invoke('?action=connect')[0])
        path = self.factories[-1] / 'limits/requests.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone(), ('wal',))
        self.assertEqual(list(path.parent.iterdir()), [path])
        original = path.read_bytes()
        # Detect even a transient sidecar created and removed during the read.
        os.utime(path.parent, (1000, 1000))
        stamp = path.parent.stat().st_mtime_ns
        self.assert_wait('unavailable', self.service.wall())
        self.assertEqual(path.parent.stat().st_mtime_ns, stamp)
        self.assertEqual(list(path.parent.iterdir()), [path])
        self.assertTrue(original == path.read_bytes())

    def test_local_status_rejects_unsafe_database_or_sidecar_before_access(self):
        profile = video.development_config.scoped_profile(self.profile, CONFIG)
        directory = profile / 'limits'
        directory.mkdir(parents=True)
        target = self.root / 'synthetic-private'
        target.write_bytes(b'untouched')
        for suffix in ('', '-journal', '-wal', '-shm'):
            link = directory / ('requests.sqlite3' + suffix)
            link.symlink_to(target)
            success, screen = self.invoke('?action=status')
            self.assertFalse(success)
            self.assertFalse(screen.details or self.factories or self.service.requests)
            self.assertEqual(target.read_bytes(), b'untouched')
            link.unlink()
