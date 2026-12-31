"""Check one recorder veto for each paired saved startup read."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

import test_skin_saved_startup as startup


class SavedStartupCostTests(TestCase):
    def open(self, **options):
        flow = startup.SavedStartupTests()
        self.addCleanup(flow.doCleanups)
        flow.open(**options)
        flow.start()
        return flow

    def test_later_home_movie_in_a_full_mixed_list_still_checks_every_boundary(self):
        flow = self.open(later=True)
        data = flow.case.read(flow.case.video.ref)
        rows = data['items']
        rows.extend(dict(kind='show', trakt_id=i, id=f'trakt:show:{i}', title='Other',
                         item_ref=f'{i:064x}', playable=False, watched=None)
                    for i in range(100, 2100 - len(rows)))
        self.assertEqual((len(rows), flow.card.window.page), (2000, 2))
        read = Mock(return_value=data)
        probe = Mock(return_value=flow.case.activity())
        self.assertEqual(flow.decide(as_of=startup.LATER, read_trakt=probe, read_list=read), ('resume', 40))
        self.assertEqual((read.call_count, probe.call_count), (2, 9))
        flow.land(40)
        self.assertEqual((read.call_count, probe.call_count), (3, 14))
        flow.stop()

    def test_home_and_search_reopen_at_each_boundary_not_between_halves(self):
        for search in (False, True):
            with self.subTest(search=search):
                flow = self.open(search=search)
                probe = Mock(return_value=flow.case.activity())
                self.assertEqual(flow.decide(as_of=startup.LATER, read_trakt=probe), ('resume', 40))
                self.assertEqual((flow.case.read.call_count, probe.call_count), (2, 9))
                flow.land(40)
                self.assertEqual((flow.case.read.call_count, probe.call_count), (3, 14))
                flow.stop()

    def test_back_uses_only_the_display_read_and_does_not_land(self):
        flow = self.open(search=True)
        flow.picker.return_value = -1
        probe = Mock(return_value=flow.case.activity())
        self.assertEqual(flow.decide(as_of=startup.LATER, read_trakt=probe), ('cancelled', None))
        self.assertEqual((flow.case.read.call_count, probe.call_count), (1, 5))
        self.assertFalse(flow.video.landing(flow.handle, 1))
        flow.stop()

    def test_confirmation_rechecks_the_recorder_after_its_own_read(self):
        armed = False
        vetoes = []

        def cancelled():
            if armed and not vetoes:
                vetoes.append(True)
                return True
            return False

        flow = self.open(cancelled=cancelled)

        def read(ref):
            nonlocal armed
            armed = flow.picker.called
            return flow.case.read(ref)

        pause = replace(flow.case.activity(), edition='different', duration=6600)
        flow.picker.return_value = 1
        confirm = Mock(return_value=True)
        result = flow.decide(as_of=startup.LATER, read_trakt=lambda: pause, read_list=read, confirm=confirm)
        self.assertEqual(result, startup.STALE)
        self.assertEqual(vetoes, [True])
        flow.picker.assert_called_once()
        confirm.assert_not_called()
        self.assertEqual(flow.case.read.call_count, 2)
        self.assertFalse(flow.video.landing(flow.handle, 1))
        flow.stop()
