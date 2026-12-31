"""One focused title and only the visible poster strip, even with no artwork."""
from copy import copy
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_visible_artwork as visible
from tools.skin_artwork import Artwork
from tools.skin_playlists import Title


class FeaturedTests(TestCase):
    def setUp(self):
        self.case = visible.VisibleArtworkTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.tabs = self.case.tabs

    def flush(self, ticket, read=None):
        return self.tabs.flush_artwork(ticket, read=read, cancelled=self.case.cancelled, featured=True)

    def test_home_coalesces_focus_and_reuses_the_first_swatch_in_the_feature(self):
        tickets = []
        for key in ['down'] + ['right'] * 10:
            view = self.tabs.press(key)
            tickets.append(self.tabs.queue_artwork(view, first=max(0, view.card - 2), count=5))
        self.case.probe.reset_mock()
        with patch.object(self.case.catalogue, 'preview') as preview:
            for ticket in tickets[:-1]:
                self.assertEqual(self.flush(ticket, self.case.read), Artwork('stale'))
            image = self.flush(tickets[-1], self.case.read)
            preview.assert_not_called()
        self.assertEqual(self.case.probe.call_count, 24)
        self.assertEqual([c.args[1] for c in self.case.read.call_args_list], [11, 10, 12, 9, 13])
        self.assertEqual((image.row.focus, len(image.row.posters)), (2, 5))
        self.assertEqual(image.row.featured, ('Night 11', 'Movie', 11))
        self.assertIs(image.row.featured, image.row.posters[2])
        self.assertEqual(self.tabs.press('select').panel.title, 'Night 11')

    def test_text_only_search_reads_no_swatch_or_extra_title_and_hides_the_rest(self):
        view = self.case.search()
        ticket = self.tabs.queue_artwork(view, first=0, count=1)
        self.case.probe.reset_mock()
        with patch.object(self.case.catalogue, 'search_titles') as search:
            image = self.flush(ticket)
            search.assert_not_called()
        self.assertEqual(self.case.probe.call_count, 4)
        self.assertEqual(image.row.posters, (('Night 1', 'Movie', None),))
        self.assertNotIn('Night', repr(image.row))
        with self.assertRaises(TypeError):
            copy(image.row)

    def test_explicit_series_uses_safe_label_even_when_decoration_fails(self):
        self.case.search()
        self.tabs.press('down')
        view = self.tabs.press('select', fixture=(Title('show', 3, 'Night [B]$'),))
        ticket = self.tabs.queue_artwork(view, first=0, count=5)
        read = Mock(side_effect=OSError('private'))
        with patch('tools.skin_unified_search._trakt_page') as scan:
            row = self.flush(ticket, read).row
            scan.assert_not_called()
        read.assert_called_once_with('show', 3)
        self.assertEqual(row.posters, (('Night (B)＄', 'Series', None),))

    def test_final_cancellation_or_withdrawal_drops_feature_and_posters_together(self):
        view = self.tabs.press('down')
        self.case.cancelled.return_value = True
        self.assertEqual(self.flush(self.tabs.queue_artwork(view, first=0, count=2)), Artwork('cancelled'))

        def revoke():
            self.case.catalogue.revoke(1)
            return False

        self.case.cancelled.side_effect = revoke
        self.assertEqual(self.flush(self.tabs.queue_artwork(view, first=0, count=2)), Artwork('stale'))
