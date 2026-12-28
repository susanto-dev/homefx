"""Cancellation before Kodi receives any staged rows."""
import unittest
from unittest.mock import Mock

from widget_fixtures import WidgetDirectoryFixture, routes


class WidgetCancellationTests(WidgetDirectoryFixture, unittest.TestCase):
    def test_cancelling_during_staging_stops_item_construction_and_closes_progress(self):
        target = self.source()
        self.on_item = Mock(side_effect=lambda: setattr(self, 'progress_cancel', True))

        self.assertEqual(self.render(target).state, 'cancelled')
        self.assertEqual(self.on_item.call_count, 1)
        self.assertEqual(self.events[-1], ('close',))
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])

    def test_shutdown_during_content_setup_does_not_submit_private_rows(self):
        target = self.source()
        self.setContent = lambda *_: setattr(self, 'abort', True)

        self.assertEqual(self.render(target, widget=True).state, 'cancelled')
        self.assertEqual(self.rows, [])
        self.assertIn('Cancelled', self.categories[-1])
        self.assertEqual(self.ends, [(False, False)])
        self.assertFalse(self.events or self.details)

    def test_account_change_during_submission_probe_still_discards_the_batch(self):
        target = self.source()

        def setup(*_):
            self.on_abort_probe = lambda: self.preferences.clear_all()

        self.setContent = setup
        self.assertEqual(self.render(target, widget=True).state, 'changed')
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])

    def test_cancelled_last_tile_skips_navigation_and_a_fresh_page_still_opens(self):
        self.items = [{'type': 'movie', 'movie': {'ids': {'trakt': i}, 'title': f'Movie {i}'}}
                      for i in range(1, 22)]
        ref = self.library.widget_sources()['items'][0]['ref']
        target = routes.url('trakt_list_page', ref=ref, page=1)

        def abort_on_last_tile():
            if self.on_item.call_count == 20:
                self.abort = True

        self.on_item = Mock(side_effect=abort_on_last_tile)
        self.assertEqual(self.render(target, widget=True).state, 'cancelled')
        self.assertEqual(self.on_item.call_count, 20)
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])
        self.abort = False
        self.on_item = lambda: None
        self.assertEqual(self.render(target, widget=True).state, 'ready')
        self.assertEqual(self.rows[-1][0], routes.url('trakt_list_page', ref=ref, page=2))
