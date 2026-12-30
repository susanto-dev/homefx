"""Only an explicit, current stream choice can reach the recorder."""

import unittest
from unittest.mock import Mock, PropertyMock

from tools.native_tracks import pick_track


class ManualTrackTests(unittest.TestCase):
    def setUp(self):
        self.player = Mock(spec=['getAvailableSubtitleStreams', 'setSubtitleStream'])
        self.read = self.player.getAvailableSubtitleStreams
        self.read.return_value = ['eng']
        self.select = self.player.setSubtitleStream
        self.select.return_value = None
        self.active = True

    def pick(self, picker, preferred=None):
        return pick_track(self.player, picker, lambda: self.active, preferred)

    def test_duplicate_languages_and_hidden_names_keep_original_indices(self):
        self.read.return_value = ['EN', '', 'eng', 'eng', '[B]secret', 'https://private', 'private.srt']
        picker = Mock(return_value=3)
        self.assertEqual(self.pick(picker, 'ENG'), 'selected')
        picker.assert_called_once_with(('1. en', '2. Unknown', '3. eng (preferred)', '4. eng (preferred)',
                                        '5. Unknown', '6. Unknown', '7. Unknown'))
        self.select.assert_called_once_with(3)

    def test_even_one_preferred_track_requires_explicit_choice(self):
        for choice, status in ((-1, 'cancelled'), (-2, 'invalid'), (False, 'invalid'), (1, 'invalid')):
            with self.subTest(choice=choice):
                picker = Mock(return_value=choice)
                self.assertEqual(self.pick(picker, 'eng'), status)
                picker.assert_called_once_with(('1. eng (preferred)',))
        self.select.assert_not_called()

    def test_unavailable_or_malformed_stream_lists_never_prompt(self):
        picker = Mock()
        for values in ([], None, 'eng', ['eng', None], ['eng'] * 65, ['x' * 257]):
            with self.subTest(values=values):
                self.read.return_value = values
                self.assertEqual(self.pick(picker), 'unavailable')
        picker.assert_not_called()
        self.select.assert_not_called()

    def test_missing_control_skips_picker_and_does_not_claim_an_uncertain_change(self):
        picker = Mock(return_value=0)
        self.player.setSubtitleStream = None
        self.assertEqual(self.pick(picker), 'unavailable')
        picker.assert_not_called()
        self.select.assert_not_called()

    def test_setter_lookup_failure_after_choice_does_not_dispatch(self):
        def choose(_):
            del self.player.setSubtitleStream
            return 0

        self.assertEqual(self.pick(choose), 'unavailable')
        self.select.assert_not_called()

    def test_stream_change_during_control_lookup_blocks_dispatch(self):
        def replace_stream():
            self.read.return_value = ['fra']
            return self.select

        def choose(_):
            type(self.player).setSubtitleStream = PropertyMock(side_effect=replace_stream)
            return 0

        self.assertEqual(self.pick(choose), 'stale')
        self.select.assert_not_called()

    def test_picker_cannot_install_a_self_restoring_setter(self):
        redirect = self.self_restoring_setter()

        def choose(_):
            type(self.player).setSubtitleStream = redirect
            return 0

        self.assertEqual(self.pick(choose), 'stale')
        redirect.assert_not_called()
        self.select.assert_not_called()

    def test_setter_cannot_disguise_replacement_during_result_check(self):
        redirect = self.self_restoring_setter()

        def replace(_):
            type(self.player).setSubtitleStream = redirect

        self.select.side_effect = replace
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        redirect.assert_not_called()
        self.select.assert_called_once_with(0)

    def self_restoring_setter(self):
        def restore():
            del type(self.player).setSubtitleStream
            return self.select

        return PropertyMock(side_effect=restore)

    def test_in_place_change_to_hidden_name_rejects_same_visible_labels(self):
        self.read.return_value = ['one.srt', 'eng']

        def choose(labels):
            self.read.return_value[0] = 'two.srt'
            return 0

        self.assertEqual(self.pick(choose), 'stale')
        self.select.assert_not_called()

    def test_track_swap_inside_ownership_probe_invalidates_the_read(self):
        # A detached result hides a swap until the confirmation read. A
        # shared result can still change during the last probe of each pair.
        for detached in (False, True):
            for stage, expected in (('picker', 'stale'), ('setter', 'stale'), ('result', 'uncertain')):
                with self.subTest(detached=detached, stage=stage):
                    self.player.reset_mock()
                    self.read.return_value = ['first.srt', 'second.srt']
                    self.read.side_effect = (lambda: self.read.return_value.copy()) if detached else None
                    picker = Mock(return_value=0)
                    target = {'picker': 2, 'setter': 4, 'result': 6}[stage] - int(detached)

                    def active(read_number=target):
                        if self.read.call_count == read_number:
                            self.read.return_value[:] = ['second.srt', 'first.srt']
                        return True

                    self.assertEqual(pick_track(self.player, picker, active), expected)
                    if stage == 'picker':
                        picker.assert_not_called()
                    else:
                        picker.assert_called_once()
                    if stage == 'result':
                        self.select.assert_called_once_with(0)
                    else:
                        self.select.assert_not_called()

    def test_stop_during_final_stream_read_blocks_dispatch(self):
        def reread():
            self.active = False
            return ['eng']

        self.read.side_effect = lambda: ['eng'] if self.read.call_count < 4 else reread()
        self.assertEqual(self.pick(lambda _: 0), 'stale')
        self.select.assert_not_called()

    def test_hidden_track_replacement_during_setter_leaves_choice_uncertain(self):
        streams = ['first.srt', 'eng']
        self.read.return_value = streams

        def replace(index):
            streams[index] = 'second.srt'

        self.select.side_effect = replace
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)

    def test_failed_stream_read_after_setter_is_not_a_reason_to_retry(self):
        self.read.side_effect = [['eng']] * 4 + [TimeoutError('private')]
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)

    def test_lost_setter_result_is_uncertain_and_never_retried(self):
        self.select.side_effect = TimeoutError('private')
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)

    def test_reader_swap_during_last_probe_cannot_hide_a_changed_track_order(self):
        for stage, reads in (('picker', 2), ('setter', 4), ('result', 6)):
            with self.subTest(stage=stage):
                order = ['eng', 'spa']
                recorder = Mock()
                original = recorder.getAvailableSubtitleStreams
                original.side_effect = order.copy
                replacement = Mock(return_value=order.copy())
                applied = []
                recorder.setSubtitleStream.side_effect = lambda index: applied.append(order[index])
                picker = Mock(return_value=0)

                def active():
                    if original.call_count == reads:
                        order.reverse()
                        recorder.getAvailableSubtitleStreams = replacement
                    return True

                result = pick_track(recorder, picker, active)
                self.assertEqual(result, 'uncertain' if stage == 'result' else 'stale')
                self.assertEqual(applied, ['eng'] if stage == 'result' else [])
                self.assertEqual(picker.call_count, int(stage != 'picker'))
                replacement.assert_not_called()

    def test_proxy_cannot_redirect_stream_reads_to_another_recorder(self):
        class Proxy:
            def __getattr__(self, name):
                return getattr(self.recorder, name)

        proxy = Proxy()
        proxy.recorder = self.player
        proxy.setSubtitleStream = self.select
        replacement = Mock()
        replacement.getAvailableSubtitleStreams.return_value = ['eng']

        def redirect(_):
            proxy.recorder = replacement
            return 0

        self.assertEqual(pick_track(proxy, redirect, lambda: True), 'stale')
        replacement.getAvailableSubtitleStreams.assert_not_called()
        self.select.assert_not_called()

    def test_dynamic_stream_property_cannot_establish_a_stable_reader(self):
        getter = PropertyMock(return_value=self.read)
        type(self.player).getAvailableSubtitleStreams = getter
        picker = Mock(return_value=0)
        self.assertEqual(self.pick(picker), 'stale')
        getter.assert_not_called()
        picker.assert_not_called()
        self.select.assert_not_called()

    def test_replacement_during_last_stream_read_blocks_both_controls(self):
        replacement = Mock(return_value=None)

        def streams():
            if self.read.call_count == 4:
                self.player.setSubtitleStream = replacement
            return ['eng']

        self.read.side_effect = streams
        self.assertEqual(self.pick(lambda _: 0), 'stale')
        self.select.assert_not_called()
        replacement.assert_not_called()

    def test_replacement_during_setter_is_uncertain_and_never_retried(self):
        replacement = Mock(return_value=None)

        def swap(_):
            self.player.setSubtitleStream = replacement

        self.select.side_effect = swap
        self.assertEqual(self.pick(lambda _: 0), 'uncertain')
        self.select.assert_called_once_with(0)
        replacement.assert_not_called()

    def test_repeated_bound_method_lookup_keeps_the_same_recorder(self):
        calls = []

        class Recorder:
            def getAvailableSubtitleStreams(self):
                return ['eng']

            def setSubtitleStream(self, index):
                calls.append(index)

        self.assertEqual(pick_track(Recorder(), lambda _: 0, lambda: True), 'selected')
        self.assertEqual(calls, [0])

    def test_final_ownership_check_cannot_swap_control(self):
        replacement = Mock(return_value=None)

        def active():
            if self.read.call_count == 4:
                self.player.setSubtitleStream = replacement
            return True

        self.assertEqual(pick_track(self.player, lambda _: 0, active), 'stale')
        self.select.assert_not_called()
        replacement.assert_not_called()

    def test_unchanged_property_can_redirect_to_a_different_recorder(self):
        replacement = Mock(return_value=None)
        type(self.player).setSubtitleStream = PropertyMock(side_effect=[self.select, replacement])
        self.assertEqual(self.pick(lambda _: 0), 'stale')
        self.select.assert_not_called()
        replacement.assert_not_called()

    def test_dynamic_setter_may_redirect_during_last_stream_read(self):
        original, replacement = Mock(return_value=None), Mock(return_value=None)

        class Recorder:
            control = original
            reads = 0

            @property
            def setSubtitleStream(self):
                return self.control

            def getAvailableSubtitleStreams(self):
                self.reads += 1
                if self.reads == 4:
                    self.control = replacement
                return ['eng']

        self.assertEqual(pick_track(Recorder(), lambda _: 0, lambda: True), 'stale')
        original.assert_not_called()
        replacement.assert_not_called()

    def test_proxy_redirect_during_last_ownership_check_blocks_dispatch(self):
        class Proxy:
            def __getattr__(self, name):
                return getattr(self.recorder, name)

        for pinned in ('getAvailableSubtitleStreams', 'setSubtitleStream'):
            with self.subTest(pinned=pinned):
                original, replacement = Mock(), Mock()
                order = ['eng', 'spa']
                original.getAvailableSubtitleStreams.side_effect = order.copy
                replacement.getAvailableSubtitleStreams.return_value = order.copy()
                proxy = Proxy()
                proxy.recorder = original
                setattr(proxy, pinned, getattr(original, pinned))

                def active():
                    if original.getAvailableSubtitleStreams.call_count == 4:
                        order.reverse()
                        proxy.recorder = replacement
                    return True

                self.assertEqual(pick_track(proxy, lambda _: 0, active), 'stale')
                original.setSubtitleStream.assert_not_called()
                replacement.setSubtitleStream.assert_not_called()
