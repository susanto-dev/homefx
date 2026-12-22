"""Check source picker cost and invalidation with synthetic settings and real SQLite."""
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from test_combined_movies import Session
from resources.lib.trakt_auth import AuthError
from resources.lib.trakt_client import ApiError
from resources.lib.trakt_library import Library
from resources.lib.trakt_preferences import (
    AccountPreferences, CALENDAR_KINDS, CATALOGUE_FEEDS, CONTINUE_KINDS,
    DASHBOARD_FEEDS, PreferencesError, SELECTED_FEEDS,
)


class SourceReadTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.profile = Path(temporary.name)
        self.store = AccountPreferences(self.profile)
        self.session = Session()
        self.library = Library(self.session, preferences=self.store)

    def test_fresh_picker_cost_is_constant_and_saved_folder_order_is_unchanged(self):
        for name, feeds in [('catalogue', CATALOGUE_FEEDS), ('selected', SELECTED_FEEDS),
                            ('dashboard', DASHBOARD_FEEDS), ('continue', tuple(CONTINUE_KINDS)),
                            ('calendar', CALENDAR_KINDS)]:
            with self.subTest(name=name):
                session = Session()
                store = AccountPreferences(self.profile)
                library = Library(session, preferences=store)
                with patch.object(store, '_transaction', wraps=store._transaction) as reads:
                    result = getattr(library, 'widget_' + name + '_sources')()
                    # Activation, all folder locators, then a separate freshness check.
                    self.assertEqual(reads.call_count, 3)
                    result['guard']()
                    self.assertEqual(reads.call_count, 4)
                self.assertEqual(session.calls, ['settings'])
                expected = [self.store.widget_feed_snapshot(session.account, feed)[1] for feed in feeds]
                self.assertEqual([item['ref'] for item in result['items']], expected)
                for item, feed in zip(result['items'], feeds, strict=True):
                    if feed in ('continue', 'calendar'):
                        self.assertNotIn('feed', item)
                    else:
                        self.assertEqual(item['feed'], feed)

    def test_clear_after_batch_read_prevents_returning_stale_folders(self):
        other = AccountPreferences(self.profile)
        original = self.store.widget_feeds_snapshot

        def clear(account, feeds):
            result = original(account, feeds)
            if len(feeds) > 1:
                other.clear_all()
            return result

        with patch.object(self.store, 'widget_feeds_snapshot', side_effect=clear):
            with self.assertRaisesRegex(PreferencesError, 'preferences_changed'):
                self.library.widget_dashboard_sources()
        self.assertTrue(self.library.widget_dashboard_sources()['items'])

    def test_profile_key_replacement_without_epoch_change_stops_render(self):
        result = self.library.widget_continue_sources()
        with sqlite3.connect(self.profile / 'trakt/preferences.sqlite3') as conn:
            conn.execute('UPDATE widget_identity SET secret=randomblob(32)')
        with self.assertRaisesRegex(PreferencesError, 'preferences_changed'):
            result['guard']()

    def test_revision_or_account_change_during_guard_stops_render(self):
        original = self.store.widget_feed_snapshot
        for field, error in [('generation', AuthError), ('data_revision', ApiError)]:
            with self.subTest(field=field):
                result = self.library.widget_calendar_sources()

                def change(account, feed):
                    value = original(account, feed)
                    setattr(self.session, field, getattr(self.session, field) + 1)
                    return value

                with patch.object(self.store, 'widget_feed_snapshot', side_effect=change):
                    with self.assertRaises(error):
                        result['guard']()
