"""A source choice belongs to the saved view that opened its picker."""
from unittest import TestCase
from unittest.mock import Mock

from test_source_discovery import FILE, TITLE, row
from tools.source_discovery import DiscoveryTiming, SourceDiscovery
from tools.source_grants import FixtureRecorder
from tools.source_handoff import LocalFixture


MEDIA = 'https://media.example/second.mp4'


class SourceSelectionTests(TestCase):
    def setUp(self):
        self.local = Mock()
        self.media = Mock()
        self.local.play.return_value = self.media.play.return_value = None
        self.now = 0
        self.reads = []
        self.search = Mock(return_value=[])
        self.owner = Mock(return_value=7)
        self.menu = SourceDiscovery(7, lambda: False, self.owner, clock=lambda: self.now,
                                    local_player=self.local, media_player=self.media)

    def choose(self, answer, current):
        def reader(group, fixture, cost):
            def read(title):
                self.reads.append(group)
                self.now += cost
                return [row(fixture)]
            return read

        self.picker = Mock(return_value=answer)
        return self.menu.choose(TITLE.copy(), local=reader('local', FILE, 3),
                                supplied=reader('supplied', MEDIA, 7), cloud=reader('cloud', 'cloud:third', 90),
                                picker=self.picker, view_current=current, search=self.search,
                                reviewed=True, configured=True, enabled=True)

    def assert_cancelled(self):
        self.picker.assert_called_once_with((('local', 'local', 0), ('supplied', 'direct', 1),
                                             ('cloud', 'cloud', 2)), (), True)
        self.assertEqual(self.reads, ['local', 'supplied', 'cloud'])
        self.assertEqual(self.menu.timing, DiscoveryTiming(3, 100, 100, 100))
        self.local.play.assert_not_called()
        self.media.play.assert_not_called()
        self.search.assert_not_called()

    def test_closed_view_cancels_local_choice_until_new_explicit_pick(self):
        self.assertEqual(self.choose(0, lambda: not self.picker.called), ('cancelled', None))
        self.assert_cancelled()
        self.assertEqual(self.choose(1, lambda: True), ('accepted', None))
        self.media.play.assert_called_once_with(item=MEDIA)
        self.local.play.assert_not_called()
        self.search.assert_not_called()

    def test_owner_probe_after_direct_choice_can_withdraw_view_without_changing_generation(self):
        visible = True

        def owner():
            nonlocal visible
            if self.picker.called:
                visible = False
            return 7

        self.owner.side_effect = owner
        self.assertEqual(self.choose(1, lambda: visible), ('cancelled', None))
        self.assertFalse(visible)
        self.assert_cancelled()
        self.owner.side_effect = None
        self.assertEqual(self.choose(0, lambda: True), ('accepted', None))
        self.local.play.assert_called_once_with(item=FILE)
        self.media.play.assert_not_called()
        self.search.assert_not_called()

    def test_unavailable_view_probe_rejects_the_choice_before_attempting_dispatch(self):
        def check():
            if self.picker.called:
                raise TimeoutError
            return True

        self.assertEqual(self.choose(1, check), ('state_unavailable', None))
        self.assert_cancelled()

    def test_owner_cannot_restore_a_view_withdrawn_in_the_picker(self):
        restored = False

        def owner():
            nonlocal restored
            if self.picker.called:
                restored = True
            return 7

        self.owner.side_effect = owner
        self.assertEqual(self.choose(1, lambda: not self.picker.called or restored), ('cancelled', None))
        self.assertFalse(restored)
        self.assert_cancelled()

    def test_replay_loses_view_on_last_startup_probe_but_not_after_record_entry(self):
        for choice in (0, 1):
            with self.subTest(choice=choice):
                player = self.media if choice else self.local
                player.getPlayingFile.return_value = MEDIA if choice else FILE
                probes = []
                entered = []

                def owner():
                    if self.picker.called:
                        probes.append(True)
                    return 7

                def record(**kwargs):
                    entered.append(len(probes))

                self.owner.side_effect = owner
                player.play.side_effect = record
                self.assertEqual(self.choose(choice, lambda: not entered), ('accepted', None))
                events = self.menu.media_callbacks if choice else self.menu.local_callbacks
                events.callback('onAVStarted')()
                events.callback('onPlayBackStopped')()
                self.assertEqual(len(entered), 1)
                target = entered[0]
                probes.clear()
                self.assertEqual(self.choose(choice, lambda: len(probes) < target), ('cancelled', None))
                self.assertEqual(len(probes), target)
                player.play.assert_called_once()
                self.search.assert_not_called()

    def test_unrelated_fixture_confirmation_cannot_replace_the_menu_view(self):
        recorder = FixtureRecorder()
        recorder.confirm = Mock(return_value=True)
        recorder.current_handle = Mock(return_value=Mock())
        probes = []

        def owner():
            if self.picker.called:
                probes.append(True)
            return 7

        self.menu = SourceDiscovery(7, lambda: False, owner, local_player=recorder)
        self.assertEqual(self.choose(0, lambda: len(probes) < 2), ('cancelled', None))
        recorder.confirm.assert_not_called()
        self.assertEqual(recorder.items, [])

    def test_tagged_local_menu_cannot_revive_either_choice_after_picker_withdrawal(self):
        for choice in (0, 1):
            with self.subTest(choice=choice):
                restored = False
                record = Mock()

                def owner():
                    nonlocal restored
                    if self.picker.called:
                        restored = True
                    return 7

                fixture = LocalFixture(record, lambda: None, lambda: 0, lambda: 10)
                self.menu = SourceDiscovery(7, lambda: False, owner, clock=lambda: self.now,
                                            local_fixture=fixture, media_player=self.media)
                self.reads.clear()
                result = self.choose(choice, lambda: not self.picker.called or restored)
                self.assertEqual(result, ('cancelled', None))
                record.assert_not_called()
                self.assert_cancelled()
