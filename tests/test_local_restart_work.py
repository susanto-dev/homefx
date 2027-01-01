"""Repeated saved Video probes must still inspect the current private journal."""
import json
from unittest import TestCase
from unittest.mock import patch

import test_widget_local_restart as saved

from tools import local_restart
from tools.list_origin import ListOrigin


class LocalRestartWorkTests(TestCase):
    def setUp(self):
        replay = self.replay = saved.WidgetLocalRestartTests()
        self.addCleanup(replay.doCleanups)
        replay.setUp()
        self.addCleanup(replay.tearDown)

    def fill(self, count):
        case = self.replay.case
        case.items[1:] = [{'type': 'movie', 'movie': {'ids': {'trakt': 10 + i}, 'title': f'Movie {i}'}}
                          for i in range(1, count)]
        view = case.reopen().widget_list(case.ref)
        case.calls.clear()
        for index in range(1, count):
            self.replay.save(index, origin=ListOrigin(case.ref, view, index))

    def test_full_journal_checks_siblings_once_through_dialog_and_landing(self):
        self.fill(32)
        self.replay.reopen()
        restart = self.replay.restart
        with patch.object(local_restart, '_stamp', wraps=local_restart._stamp) as stamps, \
                patch.object(restart, '_read_row', wraps=restart._read_row) as reads:
            self.assertEqual(self.replay.decide(), ('resume', 3700))
            self.replay.case.prompt.assert_called_once()
            self.replay.case.sample(3700)
            self.assertTrue(self.replay.land())
            self.assertEqual(reads.call_count, 6)
            self.assertEqual(stamps.call_count, 31 + reads.call_count)

    def test_unrelated_damage_after_consent_blocks_landing_even_with_updated_outer_checksum(self):
        self.fill(2)
        path = self.replay.restart._path
        original = path.read_bytes()
        for update in ('none', 'envelope', 'both'):
            with self.subTest(update=update):
                self.replay.reopen()
                self.assertEqual(self.replay.decide(), ('resume', 3700))
                data = json.loads(original)
                # True compares equal to the saved one-second offset but
                # cannot be a measured position, even with valid checksums.
                sibling = data[1][1][1]
                self.assertEqual(sibling[5], 1)
                sibling[5] = True
                if update == 'both':
                    sibling[7] = local_restart._digest(sibling[:7])
                if update != 'none':
                    data[3] = local_restart._digest(data[:3])
                path.write_text(json.dumps(data))
                self.replay.case.sample(3700)
                self.assertFalse(self.replay.land())
                path.write_bytes(original)
                self.assertFalse(self.replay.land())
