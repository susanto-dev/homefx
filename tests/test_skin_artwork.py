"""Synthetic artwork never formats labels, resolves URLs or survives cancellation."""
from unittest import TestCase
from unittest.mock import Mock

from tools.skin_artwork import Artwork, artwork


class ArtworkTests(TestCase):
    cards = (('movie', 9, 'First'), ('show', 9, 'Second'), ('movie', 8, 'Third'),
             ('movie', 9, 'Repeat'), ('movie', 7, 'Last'))

    def test_nearest_first_distinct_kinds_and_no_retry_of_missing_art(self):
        read = Mock(side_effect=[40, 50, OSError(), 255])
        result = artwork(self.cards, 2, read, lambda: False, lambda: True)
        self.assertEqual(result, Artwork('ready', (None, 50, 40, None, 255)))
        self.assertEqual([c.args for c in read.call_args_list],
                         [('movie', 8), ('show', 9), ('movie', 9), ('movie', 7)])

    def test_only_synthetic_palette_indices_reach_the_display(self):
        values = [True, 0, -1, 256, 'private', b'bytes', 1.0, None, 1]
        cards = tuple(('movie', i + 1, 'Title') for i in range(len(values)))
        self.assertEqual(artwork(cards, 0, Mock(side_effect=values), lambda: False, lambda: True),
                         Artwork('ready', (None,) * 8 + (1,)))

    def test_cancel_during_final_read_drops_every_slot(self):
        read = Mock(return_value=1)
        result = artwork(self.cards, 0, read, lambda: read.call_count == 4, lambda: True)
        self.assertEqual(result, Artwork('cancelled'))

    def test_withdrawal_during_failed_read_or_cancel_probe_discards_work(self):
        for probes in ([True, False], [True, True, False]):
            read = Mock(side_effect=RuntimeError)
            self.assertEqual(artwork(self.cards, 1, read, lambda: False, Mock(side_effect=probes)),
                             Artwork('stale'))
            self.assertEqual(read.call_count, len(probes) - 2)

    def test_invalid_or_oversized_window_never_starts_work(self):
        read = Mock()
        for cards in ((), self.cards * 5, self.cards + (('movie', True, 'Title'),)):
            self.assertEqual(artwork(cards, 0, read, lambda: False, lambda: True), Artwork('stale'))
        read.assert_not_called()
