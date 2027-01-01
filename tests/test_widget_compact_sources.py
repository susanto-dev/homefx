"""Correct a saved Video source range under one discovery reservation."""
from unittest import TestCase
from unittest.mock import Mock

import test_widget_discovery as discovery


class WidgetCompactSourceTests(TestCase):
    def setUp(self):
        case = self.case = discovery.WidgetDiscoveryTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.source = case.source_menu
        self.files = self.rows('/homefx-rehearsal/private{}.mkv')
        self.links = self.rows('https://media.example/private{}.mp4')
        self.menus = []

    def rows(self, pattern):
        return [dict(identity=self.case.movie.identity, authorized=True, generation=4, fixture=pattern.format(i))
                for i in range(20)]

    def choose(self, *answers, **changes):
        replies = iter(answers)

        def prompt(menu):
            self.menus.append(menu)
            self.case.now += 1000
            reply = next(replies)
            return reply() if callable(reply) else reply

        def reader(name, rows, wait):
            def read(title):
                self.case.reads.append((name, title))
                self.case.now += wait
                return rows
            return read

        options = dict(local=reader('local', self.files, 3), supplied=reader('supplied', self.links, 7),
                       cloud=reader('cloud', [], 90), picker=prompt, compact=True)
        return self.case.discover(**dict(options, **changes))

    def test_correct_to_last_link_once_then_restore_reordered_movie(self):
        case = self.case
        self.assertEqual(self.choose(0, ('range', 2), 9), 'accepted')
        ranges, mistaken, final = self.menus
        self.assertTrue(ranges.ranges)
        self.assertEqual([len(menu.choices) for menu in self.menus], [4, 10, 10])
        self.assertEqual(mistaken.other_ranges, ranges.choices[1:])
        self.assertEqual(mistaken.choices[0], '1. Local file')
        self.assertEqual(final.other_ranges, ())
        self.assertEqual(final.choices[-1], '40. Supplied link')
        self.assertNotIn('private', repr(self.menus))
        self.assertEqual(self.source.media_recorded, (self.links[-1]['fixture'],))
        self.assertEqual(self.source.recorded, ())
        self.assertEqual(self.source.timing.total_ns, 100)
        self.assertEqual([name for name, _ in case.reads], ['local', 'supplied', 'cloud'])
        self.assertEqual(case.calls, [])
        handle = self.source.media_callbacks
        handle.callback('onAVStarted')()
        handle.callback('onPlayBackStopped')()
        case.items.reverse()
        fresh = case.reopen().widget_list(case.ref)
        self.assertEqual(self.source.take_focus(handle, case.ref, fresh), 1)
        self.assertIsNone(self.source.take_focus(handle, case.ref, fresh))

    def test_back_and_restart_needs_two_passes_to_reach_the_same_recording(self):
        self.assertEqual(self.choose(0, None), 'cancelled')
        self.case.assert_no_recording()
        self.assertEqual(self.choose(3, 9), 'accepted')
        self.assertEqual(self.source.media_recorded, (self.links[-1]['fixture'],))
        self.assertEqual((len(self.menus), len(self.case.reads)), (4, 6))
        self.assertEqual(self.case.now - 1000 * len(self.menus), 200)

    def test_correction_on_early_menu_never_resumes_pending_reads(self):
        ready = Mock(return_value=0)
        self.assertEqual(self.choose(1, ('range', 0), 0, when_ready=ready), 'accepted')
        ready.assert_called_once_with(('supplied', 'cloud'))
        self.assertEqual([menu.finish for menu in self.menus], ['Finish checking', None, None])
        self.assertTrue(all(menu.unknown == ('supplied', 'cloud') for menu in self.menus))
        self.assertEqual(self.source.recorded, (self.files[0]['fixture'],))
        self.assertEqual(self.source.waits_ns, {'local': 3})
        self.assertEqual(len(self.case.reads), 1)

    def test_finish_then_correct_across_groups_uses_each_reader_once(self):
        self.assertEqual(self.choose('finish', 3, ('range', 1), 9, when_ready=lambda _: 0), 'accepted')
        self.assertEqual([menu.ranges for menu in self.menus], [True, True, False, False])
        self.assertEqual(self.source.recorded, (self.files[-1]['fixture'],))
        self.assertEqual(len(self.case.reads), 3)
        self.assertEqual(self.source.timing.total_ns, 100)

    def test_explicit_visible_slot_required_even_on_corrected_singleton(self):
        del self.files[11:]
        for answers, expected in (((0, ('range', 0), None), 'cancelled'), ((0, ('range', 0), 1), 'invalid'),
                                  ((0, ('range', True)), 'invalid'), ((0, ('range', 1)), 'invalid'),
                                  ((0, ('range', 0), ('range', 0)), 'invalid'), ((True,), 'invalid')):
            self.assertEqual(self.choose(*answers, scope='local'), expected)
            self.case.assert_no_recording()
        self.assertEqual(self.choose(0, ('range', 0), 0, scope='local'), 'accepted')
        self.assertEqual(self.menus[-1].choices, ('11. Local file',))
        self.assertEqual(self.source.recorded, (self.files[-1]['fixture'],))

    def test_withdrawal_from_unselected_group_vetoes_replacement_menu(self):
        def revoke():
            self.links[-1]['authorized'] = False
            return ('range', 0)

        self.assertEqual(self.choose(0, revoke, 0), 'cancelled')
        self.assertEqual(len(self.menus), 2)
        self.case.assert_no_recording()

    def test_owner_probe_cannot_restore_a_grant_lost_on_any_reply(self):
        def restore():
            self.links[0]['authorized'] = True
            return False

        self.source._cancelled = restore
        for stage in range(3):
            with self.subTest(stage=stage):
                self.menus.clear()
                self.links[0]['authorized'] = True
                answers = [0, ('range', 0), 0]
                reply = answers[stage]

                def withdraw():
                    self.links[0]['authorized'] = False
                    return reply

                answers[stage] = withdraw
                self.assertEqual(self.choose(*answers), 'cancelled')
                self.assertEqual(len(self.menus), stage + 1)
                self.case.assert_no_recording()

    def test_saved_row_withdrawal_and_nested_request_cannot_open_another_prompt(self):
        nested = []

        def withdraw():
            nested.append(self.case.discover())
            self.case.preferences.save('synthetic-a', [])
            return 0

        self.assertEqual(self.choose(withdraw, 0), 'cancelled')
        self.assertEqual(nested, ['busy'])
        self.assertEqual(len(self.menus), 1)
        self.case.assert_no_recording()

    def test_unsupported_search_and_invalid_compact_flag_never_start_discovery(self):
        for options in (dict(compact=1), dict(search=self.fail), dict(reviewed=True),
                        dict(enabled=True), dict(configured=True)):
            self.assertEqual(self.choose(0, **options), 'invalid')
        self.assertEqual((self.case.reads, self.menus), ([], []))
