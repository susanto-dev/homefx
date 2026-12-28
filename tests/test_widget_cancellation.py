"""Cancellation before Kodi receives any staged rows."""
import unittest
from unittest.mock import Mock

from widget_fixtures import Item, WidgetDirectoryFixture, routes


class WidgetCancellationTests(WidgetDirectoryFixture, unittest.TestCase):
    def abort_during_guard(self, after, *, check_number=1, disconnect=False):
        read = self.ui._read
        checks = 0

        def wrapped(*args):
            payload = read(*args)
            check = payload['guard']

            def guard():
                nonlocal checks
                if after():
                    checks += 1
                    if checks == check_number:
                        self.abort = True
                        if disconnect:
                            self.store.disconnect()
                check()

            return dict(payload, guard=guard)

        self.ui._read = wrapped

    def test_shutdown_while_constructing_progress_skips_loading_and_list_reads(self):
        target = self.source()
        self.calls.clear()

        def shutdown():
            self.abort = True
            return self

        self.ui._progress_factory = shutdown
        self.assertEqual(self.render(target).state, 'cancelled')
        self.assertEqual(self.events, [('close',)])
        self.assertFalse(self.calls or self.rows)
        self.assertEqual(self.ends, [(False, False)])

    def test_shutdown_during_detail_progress_construction_never_polls_unopened_dialog(self):
        self.render(self.source(), widget=True)
        target = self.rows[0][0]
        self.calls.clear()
        self.iscanceled = Mock(side_effect=RuntimeError('dialog not open'))

        def shutdown():
            signals = iter([True])
            self.abortRequested = lambda: next(signals, False)
            return self

        self.ui._progress_factory = shutdown
        self.assertEqual(self.render(target).state, 'cancelled')
        self.iscanceled.assert_not_called()
        self.assertEqual(self.events, [('close',)])
        self.assertFalse(self.calls or self.details or self.ends)

    def test_cancel_on_dialog_open_skips_progress_update_and_list_reads(self):
        target = self.source()
        self.calls.clear()
        self.create = Mock(side_effect=lambda *_: setattr(self, 'progress_cancel', True))
        self.assertEqual(self.render(target).state, 'cancelled')
        self.create.assert_called_once()
        self.assertEqual(self.events, [('close',)])
        self.assertFalse(self.calls or self.rows)
        self.assertEqual(self.ends, [(False, False)])

    def test_shutdown_in_last_detail_guard_skips_viewer_and_closes_progress_once(self):
        self.render(self.source(), widget=True)
        target = self.rows[0][0]
        self.abort_during_guard(lambda: ('close',) in self.events, check_number=2)
        self.assertEqual(self.render(target).state, 'cancelled')
        self.assertEqual(self.events.count(('close',)), 1)
        self.assertFalse(self.details or self.ends or self.rows)

    def test_shutdown_and_account_loss_do_not_open_an_error_viewer(self):
        self.render(self.source(), widget=True)
        target = self.rows[0][0]
        self.abort_during_guard(lambda: ('close',) in self.events, disconnect=True)
        self.assertEqual(self.render(target).state, 'changed')
        self.assertFalse(self.details or self.ends or self.rows)

    def test_shutdown_in_submission_guard_never_sends_private_rows(self):
        target = self.source()
        self.setContent = Mock()
        self.abort_during_guard(lambda: self.setContent.called)
        self.assertEqual(self.render(target, widget=True).state, 'cancelled')
        self.assertEqual(self.rows, [])
        self.assertIn('Cancelled', self.categories[-1])
        self.assertEqual(self.ends, [(False, False)])

    def test_shutdown_in_final_guard_fails_directory_after_bulk_submission(self):
        target = self.source()
        self.abort_during_guard(lambda: self.rows, check_number=2)
        self.assertEqual(self.render(target, widget=True).state, 'cancelled')
        self.assertEqual(len(self.rows), 2)
        self.assertIn('Cancelled', self.categories[-1])
        self.assertEqual(self.ends, [(False, False)])

    def test_cancelling_during_staging_stops_item_construction_and_closes_progress(self):
        target = self.source()
        self.on_item = Mock(side_effect=lambda: setattr(self, 'progress_cancel', True))

        self.assertEqual(self.render(target).state, 'cancelled')
        self.assertEqual(self.on_item.call_count, 1)
        self.assertEqual(self.events[-1], ('close',))
        self.assertEqual(self.rows, [])
        self.assertEqual(self.ends, [(False, False)])

    def test_shutdown_in_item_factory_skips_art_metadata_and_actions(self):
        target = self.source()
        item = Item('synthetic')

        def shutdown(label):
            self.abort = True
            return item

        self.ui._item = shutdown
        self.assertEqual(self.render(target, widget=True).state, 'cancelled')
        self.assertEqual((item.art, item.tag.values, item.actions), ({}, {}, []))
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
