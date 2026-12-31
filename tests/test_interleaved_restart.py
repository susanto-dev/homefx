"""A separate Video title can save during the dialog or before landing."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_tagged_restart as fixture
from test_widget_tagged_restart import ACCOUNT, NOW, STOP, STALE
from tools.list_origin import ListOrigin
from tools.resume_choice import Activity


class InterleavedRestartTests(TestCase):
    def setUp(self):
        case = self.case = fixture.TaggedRestartTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.items.insert(1, {'type': 'movie', 'movie': {'ids': {'trakt': 11}, 'title': 'Second'}})
        self.replay = case.restart()
        self.other = self.second()
        self.remote = Activity(ACCOUNT, 4, self.replay.origin.identity, 'cut', 900, NOW, 40, True)
        self.probe = Mock(return_value=self.remote)
        restart = self.replay.restart
        self.original = restart.read
        self.read = restart.read = Mock(wraps=self.original)
        case.calls.clear()

    def second(self):
        return fixture.Recording(self.case, ListOrigin(self.case.ref, self.case.reopen().widget_list(self.case.ref), 1))

    def interrupt(self, *_):
        self.case.write(self.other, at=STOP, position=127)
        return 0

    def test_other_title_during_prompt_keeps_exact_local_pause_and_subtitle_choice(self):
        self.replay.prompt.side_effect = self.interrupt
        self.assertEqual(self.replay.decide(), ('resume', 75))
        self.assertTrue(self.replay.land())
        self.assertEqual(self.read.call_count, 4)
        self.replay.prompt.assert_called_once()
        self.assertEqual(self.replay.subtitle(), 'selected')
        self.assertEqual(self.case.calls, [])
        self.assertEqual(self.second().decide(), ('resume', 127))

    def test_independent_saves_during_prompt_and_before_landing_keep_verified_rewind(self):
        self.replay.prompt.side_effect = self.interrupt
        self.assertEqual(self.replay.decide(read_trakt=self.probe), ('resume', 40))
        self.case.write(self.second(), at=NOW, position=68)
        self.replay.position.return_value = 40
        self.assertTrue(self.replay.land())
        self.assertEqual((self.read.call_count, self.probe.call_count), (8, 6))
        self.assertFalse(self.replay.land())
        self.replay.position.assert_called_once()
        self.assertEqual(self.second().decide(), ('resume', 68))

    def test_changed_remote_progress_still_vetoes_choice(self):
        def rewind(*args):
            self.probe.return_value = None
            return self.interrupt()

        self.replay.prompt.side_effect = rewind
        self.assertEqual(self.replay.decide(read_trakt=self.probe), STALE)
        self.assertFalse(self.replay.land())

    def test_a_newer_identical_offset_for_same_movie_is_a_different_observation(self):
        self.assertEqual(self.replay.decide(), ('resume', 75))
        self.case.write(self.case.reopen_movie(), at=NOW, position=75)
        self.interrupt()
        self.assertFalse(self.replay.land())
        self.replay.position.assert_not_called()

    def test_failure_to_read_changed_journal_spends_pending_landing(self):
        self.assertEqual(self.replay.decide(), ('resume', 75))
        self.interrupt()
        self.read.side_effect = OSError('private')
        self.assertFalse(self.replay.land())
        self.read.side_effect = None
        self.assertFalse(self.replay.land())
        self.replay.position.assert_not_called()

    def test_another_commit_during_comparison_rejects_without_retry(self):
        writer = self.second()
        self.assertEqual(self.replay.decide(), ('resume', 75))
        self.interrupt()

        def change(*args, **kwargs):
            pause = self.original(*args, **kwargs)
            self.case.write(writer, at=NOW, position=68)
            return pause
        self.read.side_effect = change
        self.assertFalse(self.replay.land())
        self.assertEqual(self.read.call_count, 3)
        self.replay.position.assert_not_called()

    def test_withdrawal_after_reread_skips_landing_timers(self):
        self.assertEqual(self.replay.decide(), ('resume', 75))
        self.interrupt()

        def withdraw(*args, **kwargs):
            pause = self.original(*args, **kwargs)
            self.case.preferences.save(ACCOUNT, [])
            return pause
        self.read.side_effect = withdraw
        self.assertFalse(self.replay.land())
        self.replay.position.assert_not_called()
