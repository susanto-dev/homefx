"""Synthetic reader waits, personal-source priority and handoff isolation."""
import unittest
from unittest.mock import Mock

from tools.source_discovery import DiscoveryTiming, SourceDiscovery, _FINISH

TITLE = dict(kind='movie', trakt_id=42)
FILE = '/homefx-rehearsal/personal.mkv'


def row(fixture=FILE):
    return dict(identity=TITLE.copy(), generation=7, authorized=True, fixture=fixture)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.now, self.owner, self.cancel = 0, 7, False
        self.player = Mock()
        self.player.play.return_value = None
        self.menu = SourceDiscovery(7, lambda: self.cancel, lambda: self.owner,
                                    clock=lambda: self.now, local_player=self.player)
        self.picker = Mock(return_value=0)
        self.calls = []

    def reader(self, name, wait, rows):
        def read(title):
            self.calls.append(name)
            self.now += wait
            title.clear()
            if isinstance(rows, Exception):
                raise rows
            return rows
        return read

    def choose(self, **updates):
        options = dict(local=self.reader('local', 3, []), supplied=self.reader('supplied', 5, []),
                       cloud=self.reader('cloud', 100, []), picker=self.picker, enabled=True,
                       configured=True, reviewed=True,
                       search=self.reader('external', 700, [row('cloud:extra')]))
        options.update(updates)
        return self.menu.choose(TITLE.copy(), **options)[0]

    def test_withdrawn_view_blocks_early_choice_and_remaining_readers(self):
        for reply in (0, _FINISH):
            with self.subTest(reply=reply):
                self.calls.clear()
                self.picker.reset_mock()
                self.picker.return_value = reply
                result = self.choose(local=self.reader('local', 3, [row()]), search=None,
                                     when_ready=lambda _: 0, view_current=lambda: not self.picker.called)
                self.assertEqual(result, 'cancelled')
                self.picker.assert_called_once()
                self.assertEqual(self.calls, ['local'])
                self.player.play.assert_not_called()

    def test_changed_title_during_manual_search_preflight_never_reaches_external_reader(self):
        title = TITLE.copy()
        requested = False

        def picker(*_):
            nonlocal requested
            requested = True
            return 'search'

        def current():
            if requested:
                title.update(trakt_id=43)
            return 7

        menu = SourceDiscovery(7, lambda: False, current, clock=lambda: self.now)
        search = Mock(return_value=[])
        menu.choose(title, local=lambda _: [row()], supplied=lambda _: [], cloud=lambda _: [],
                    picker=picker, search=search, reviewed=True, configured=True, enabled=True)
        self.assertTrue(requested)
        search.assert_not_called()
        self.assertEqual(menu.timing.manual_calls, 0)

    def test_title_change_during_account_check_stops_before_first_personal_read(self):
        title = TITLE.copy()
        menu = SourceDiscovery(7, lambda: False, lambda: title.update(trakt_id=43) or 7)
        read = Mock(return_value=[])
        self.assertEqual(menu.choose(title, local=read, supplied=read, cloud=read, picker=self.picker),
                         ('unavailable', None))
        read.assert_not_called()
        self.picker.assert_not_called()

    def test_explicit_local_selection_skips_cloud_and_external_waits(self):
        self.assertEqual(self.choose(local_only=True, local=self.reader('local', 3, [row()])), 'accepted')
        self.assertEqual(self.calls, ['local'])
        self.assertEqual(self.menu.waits_ns, {'local': 3})
        self.picker.assert_called_once_with((('local', 'local', 0),), (), False)
        self.player.play.assert_called_once_with(item=FILE)
        timing = self.menu.timing
        self.assertEqual(self.choose(), 'busy')
        self.assertEqual(self.calls, ['local'])
        self.assertEqual(self.menu.timing, timing)
        self.assertEqual(self.menu.waits_ns, {'local': 3})

    def test_invalid_picker_guard_rejects_the_request_before_reading(self):
        self.assertEqual(self.choose(before_picker=True), 'invalid')
        self.assertEqual(self.calls, [])
        self.picker.assert_not_called()

    def test_view_check_can_lose_ownership_before_a_personal_match_becomes_selectable(self):
        def switch():
            self.owner = 8
            return True

        def restore(*_):
            self.owner = 7
            return 0

        self.picker.side_effect = restore
        self.assertEqual(self.choose(local=self.reader('local', 3, [row()]), before_picker=switch),
                         'session_changed')
        self.picker.assert_not_called()
        self.player.play.assert_not_called()
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual(self.menu.timing, DiscoveryTiming(first_match_ns=3, total_ns=108))

    def test_cancel_during_view_check_hides_manual_search_after_an_unknown_read(self):
        def cancel():
            self.cancel = True
            return True

        self.picker.return_value = 'search'
        self.assertEqual(self.choose(cloud=self.reader('cloud', 100, TimeoutError()),
                                     before_picker=cancel), 'cancelled')
        self.picker.assert_not_called()
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual(self.menu.timing, DiscoveryTiming(total_ns=108))

    def test_lost_owner_before_manual_results_keeps_reader_cost_without_exposing_results(self):
        def revalidate():
            if 'external' in self.calls:
                self.owner += 1
            return True

        self.picker.side_effect = ['search', -1]
        self.assertEqual(self.choose(cloud=self.reader('cloud', 100, None), before_picker=revalidate),
                         'session_changed')
        self.picker.assert_called_once_with((), ('cloud',), True)
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud', 'external'])
        self.assertEqual(self.menu.timing, DiscoveryTiming(total_ns=808, manual_calls=1))

    def test_missing_local_choice_never_broadens_search(self):
        self.assertEqual(self.choose(local_only=True), 'empty')
        self.assertEqual(self.calls, ['local'])
        self.picker.assert_not_called()

    def test_confirmed_absence_issues_one_search_and_records_each_wait(self):
        self.picker.return_value = -1
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud', 'external'])
        self.assertEqual(self.menu.waits_ns, dict(local=3, supplied=5, cloud=100, external=700))
        self.picker.assert_called_once_with((('external', 'cloud', 0),), (), False)

    def test_uncertain_cloud_never_triggers_automatic_search(self):
        for response in (None, TimeoutError(), [row('cloud:file')] * 21, [row()]):
            with self.subTest(response=type(response)):
                self.picker.return_value = -1
                self.assertEqual(self.choose(cloud=self.reader('cloud', 500, response)), 'cancelled')
                self.picker.assert_called_with((), ('cloud',), True)
                self.assertNotIn('external', self.calls)
                self.assertEqual(self.menu.waits_ns['cloud'], 500)

    def test_manual_alternatives_do_not_repeat_personal_reads_or_time_the_dialog(self):
        def select(labels, unknown, can_search):
            self.now += 3000
            return 'search' if can_search else -1
        self.assertEqual(self.choose(cloud=lambda _: None, picker=select), 'cancelled')
        self.assertEqual(self.calls, ['local', 'supplied', 'external'])
        self.assertEqual(self.menu.waits_ns['external'], 700)

    def test_earlier_results_are_frozen_before_later_reads(self):
        originals = [row()]

        def cloud(_):
            originals[0]['fixture'] = '/homefx-rehearsal/other.mkv'
            return []
        self.assertEqual(self.choose(local=lambda _: originals, cloud=cloud), 'accepted')
        self.player.play.assert_called_once_with(item=FILE)
        self.assertNotIn('external', self.calls)

    def test_owner_change_or_cancel_stops_reads_and_discards_responses(self):
        def changed(_):
            self.owner = 8
            return [row()]
        self.assertEqual(self.choose(local=changed), 'session_changed')
        self.owner = 7

        def cancelled(_):
            self.cancel = True
            raise TimeoutError
        self.assertEqual(self.choose(local=cancelled), 'cancelled')
        self.assertEqual(self.calls, [])
        self.picker.assert_not_called()
        self.player.play.assert_not_called()

    def test_discovery_cannot_be_reentered_by_a_reader(self):
        outcomes = []

        def nested(_):
            outcomes.append(self.choose())
            return []
        self.assertEqual(self.choose(local=nested, enabled=False), 'empty')
        self.assertEqual(outcomes, ['busy'])
        self.assertEqual(self.calls, ['supplied', 'cloud'])

    def test_stop_inside_track_picker_cannot_open_another_source_menu_until_return(self):
        self.player.getPlayingFile.return_value = FILE
        self.player.getAvailableSubtitleStreams.return_value = ['en']
        self.assertEqual(self.choose(local_only=True, local=self.reader('local', 3, [row()])), 'accepted')
        events = self.menu.local_callbacks
        events.callback('onAVStarted')()
        nested = []

        def stop(_):
            events.callback('onPlayBackStopped')()
            nested.append(self.choose())
            nested.append(self.menu.search_local_subtitles(events, self.fail, requested=True))
            return 0

        self.assertEqual(self.menu.select_subtitle(events, stop, requested=True), 'stale')
        self.assertEqual(nested, ['busy', 'busy'])
        self.assertEqual(self.calls, ['local'])
        self.player.setSubtitleStream.assert_not_called()
        self.assertEqual(self.choose(local_only=True), 'empty')

    def test_reader_failure_counts_an_actual_external_attempt_and_resets_on_next_menu(self):
        self.picker.return_value = -1
        self.assertEqual(self.choose(search=self.reader('external', 900, TimeoutError('private'))), 'cancelled')
        self.assertEqual(self.menu.timing.automatic_calls, 1)
        self.assertIsNone(self.menu.timing.first_selectable_ns)
        self.assertEqual(self.menu.timing.total_ns, 1008)
        self.assertNotIn('private', repr(self.menu.timing))
        self.assertEqual(self.choose(local_only=True), 'empty')
        self.assertEqual(self.menu.timing.automatic_calls, 0)
        self.assertEqual(self.menu.timing.total_ns, 3)

    def test_manual_request_cancelled_before_reader_does_not_count(self):
        def cancel(*_):
            self.cancel = True
            return 'search'

        self.assertEqual(self.choose(local=self.reader('local', 3, [row()]), picker=cancel), 'cancelled')
        self.assertEqual(self.menu.timing.manual_calls, 0)
        self.assertEqual(self.menu.timing.total_ns, 108)
        self.assertNotIn('external', self.calls)

    def test_view_closed_during_last_personal_read_blocks_automatic_search(self):
        self.picker.return_value = -1
        result = self.choose(view_current=lambda: 'cloud' not in self.calls)
        self.assertEqual(result, 'cancelled')
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual(self.menu.timing, DiscoveryTiming(total_ns=108))
        self.assertNotIn('external', self.menu.waits_ns)
        self.picker.assert_not_called()

    def test_manual_alternatives_cannot_leave_a_withdrawn_view(self):
        self.picker.side_effect = ['search', -1]
        result = self.choose(local=self.reader('local', 3, [row()]),
                             view_current=lambda: not self.picker.called)
        self.assertEqual(result, 'cancelled')
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
        self.assertEqual(self.menu.timing, DiscoveryTiming(3, 108, 108, 108))
        self.picker.assert_called_once()

    def test_view_lost_in_final_owner_check_vetoes_search_and_picker(self):
        live = True
        checking = False

        def view():
            nonlocal checking
            checking = True
            return live

        def owner():
            nonlocal live
            if checking:
                live = False
            return 7

        self.menu._current = owner
        self.assertEqual(self.choose(view_current=view), 'cancelled')
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
        self.picker.assert_not_called()

    def test_shutdown_at_display_does_not_publish_a_personal_match(self):
        def closing():
            self.cancel = True
            return True

        self.assertEqual(self.choose(local=self.reader('local', 3, [row()]),
                                     view_current=closing), 'cancelled')
        self.picker.assert_not_called()
        self.assertEqual(self.menu.timing, DiscoveryTiming(first_match_ns=3, total_ns=108))
        self.player.play.assert_not_called()

    def test_shutdown_at_display_after_search_retains_only_the_actual_read(self):
        def closing():
            self.cancel = 'external' in self.calls
            return True

        self.assertEqual(self.choose(view_current=closing), 'cancelled')
        self.picker.assert_not_called()
        self.assertEqual(self.menu.timing, DiscoveryTiming(total_ns=808, automatic_calls=1))
        self.player.play.assert_not_called()

    def test_shutdown_during_last_view_check_blocks_both_search_paths(self):
        for manual in (False, True):
            with self.subTest(manual=manual):
                self.cancel = False
                self.calls.clear()
                checks = 0

                def current():
                    nonlocal checks
                    checks += 1
                    self.cancel = checks == (3 if manual else 2)
                    return True

                local = self.reader('local', 3, [row()] if manual else [])
                self.picker.return_value = 'search'
                self.assertEqual(self.choose(local=local, view_current=current), 'cancelled')
                self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
                self.assertEqual(self.menu.timing.total_ns, 108)
                self.assertEqual(self.menu.timing.manual_calls + self.menu.timing.automatic_calls, 0)

    def test_search_view_failure_sends_nothing_and_does_not_poison_reopen(self):
        for failure in (None, 1, RuntimeError('private')):
            with self.subTest(failure=failure):
                self.calls.clear()
                self.picker.return_value = -1
                self.assertEqual(self.choose(view_current=Mock(side_effect=[failure])), 'state_unavailable')
                self.assertNotIn('external', self.calls)
                self.assertEqual(self.menu.timing.automatic_calls, 0)
                self.assertEqual(self.choose(view_current=lambda: True), 'cancelled')
                self.assertEqual(self.menu.timing.automatic_calls, 1)

    def test_missing_or_overflowed_time_is_not_reported_as_zero_wait(self):
        for invalid in (True, -1, 2**63):
            with self.subTest(invalid=invalid):
                self.menu._clock = Mock(side_effect=[5, invalid])
                self.picker.return_value = -1
                self.assertEqual(self.choose(local_only=True, local=lambda _: [row()]), 'cancelled')
                self.assertIsNone(self.menu.timing.total_ns)
                self.assertIsNone(self.menu.timing.first_personal_ns)

    def test_explicit_cloud_and_supplied_reference_keep_their_own_origin_and_skip_other_reads(self):
        for scope, wait in [('supplied', 5), ('cloud', 100)]:
            with self.subTest(scope=scope):
                self.calls.clear()
                self.picker.reset_mock()
                # Both routes still require a cloud recorder and fresh confirmation.
                reader = self.reader(scope, wait, [row('cloud:42')])
                self.assertEqual(self.choose(scope=scope, **{scope: reader}), 'unavailable')
                self.assertEqual(self.calls, [scope])
                self.assertEqual(self.menu.waits_ns, {scope: wait})
                self.picker.assert_called_once_with(((scope, 'cloud', 0),), (), False)
                self.player.play.assert_not_called()

    def test_missing_failed_or_unapproved_sources_never_escape_an_explicit_scope(self):
        for scope in ('supplied', 'cloud'):
            for result in ([], TimeoutError(), [dict(row('cloud:42'), authorized=False)]):
                with self.subTest(scope=scope, result=type(result)):
                    self.calls.clear()
                    self.picker.reset_mock()
                    self.picker.return_value = -1
                    reader = self.reader(scope, 10, result)
                    status = self.choose(scope=scope, **{scope: reader})
                    self.assertEqual(self.calls, [scope])
                    if result == []:
                        self.assertEqual(status, 'empty')
                        self.picker.assert_not_called()
                    else:
                        self.assertEqual(status, 'cancelled')
                        self.picker.assert_called_once_with((), (scope,), False)
                    self.assertIsNone(self.menu.timing.first_selectable_ns)

    def test_explicit_supplied_media_needs_original_title_during_picker(self):
        title = TITLE.copy()
        player = Mock()
        player.play.return_value = None
        media = 'https://media.example/item.mp4'
        player.getPlayingFile.return_value = media
        menu = SourceDiscovery(7, lambda: False, lambda: self.owner, media_player=player)
        options = dict(scope='supplied', local=self.fail, cloud=self.fail,
                       supplied=self.reader('supplied', 5, [row(media)]))

        def switch(*_):
            title['trakt_id'] += 1
            return 0

        self.assertEqual(menu.choose(title, picker=switch, **options), ('cancelled', None))
        player.play.assert_not_called()
        self.assertEqual(menu.choose(TITLE.copy(), picker=lambda *_: 0, **options), ('accepted', None))
        player.play.assert_called_once_with(item=media)
        self.assertEqual(self.calls, ['supplied', 'supplied'])

    def test_invalid_or_conflicting_scopes_do_not_read_anything(self):
        for scope in ('', 'external', True, [], 'CLOUD'):
            self.assertEqual(self.choose(scope=scope), 'invalid')
        self.assertEqual(self.choose(scope='supplied', local_only=True), 'invalid')
        self.assertEqual(self.calls, [])
        self.picker.assert_not_called()

    def test_personal_match_arriving_during_cloud_read_cannot_trigger_automatic_search(self):
        local = []

        def refresh(_):
            self.calls.append('cloud')
            self.now += 100
            local.append(row())
            return []

        self.picker.side_effect = ['search', -1]
        self.assertEqual(self.choose(local=self.reader('local', 3, local), cloud=refresh), 'cancelled')
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud', 'external'])
        self.assertEqual(self.picker.call_args_list[0].args, ((), ('local',), True))
        self.assertEqual(self.menu.timing, DiscoveryTiming(first_selectable_ns=808, total_ns=808, manual_calls=1))
        self.player.play.assert_not_called()

    def test_empty_group_replaced_at_final_search_check_requires_fresh_discovery(self):
        for origin in ('local', 'supplied', 'cloud'):
            with self.subTest(origin=origin):
                self.calls.clear()
                empty = []

                def final_check():
                    empty.append(None)
                    return True

                options = {origin: self.reader(origin, 10, empty)}
                self.assertEqual(self.choose(**options, view_current=final_check), 'state_unavailable')
                self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
                self.assertEqual(self.menu.timing.automatic_calls, 0)
                self.assertNotIn('external', self.menu.waits_ns)
                self.assertEqual(self.menu.timing.total_ns, sum(self.menu.waits_ns.values()))
                self.picker.assert_not_called()
        self.picker.return_value = -1
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.menu.timing.automatic_calls, 1)

    def test_later_reader_cannot_restore_a_withdrawn_empty_observation(self):
        empty = []

        def supplied(_):
            empty.append(row())
            return ()

        def cloud(_):
            empty.clear()
            return ()

        self.picker.return_value = -1
        self.assertEqual(self.choose(local=lambda _: empty, supplied=supplied, cloud=cloud), 'cancelled')
        self.picker.assert_called_once_with((), ('local',), True)
        self.assertEqual(self.menu.timing.automatic_calls, 0)
        self.assertEqual(self.calls, [])

    def test_owner_cannot_hide_a_match_that_arrived_in_another_reader(self):
        empty = []

        def supplied(_):
            empty.append(row())
            return []

        def current():
            empty.clear()
            return 7

        self.menu._current = current
        self.picker.return_value = -1
        self.assertEqual(self.choose(local=lambda _: empty, supplied=supplied), 'cancelled')
        self.picker.assert_called_once_with((), ('local',), True)
        self.assertEqual(self.calls, ['cloud'])

    def test_second_view_check_cannot_restore_permission_to_search(self):
        empty = []

        def check():
            if empty:
                empty.clear()
            else:
                empty.append(row())
            return True

        self.assertEqual(self.choose(local=lambda _: empty, view_current=check), 'state_unavailable')
        self.assertEqual(self.calls, ['supplied', 'cloud'])
        self.assertEqual(self.menu.timing.automatic_calls, 0)
        self.picker.assert_not_called()

    def test_invalid_end_time_cannot_authorize_automatic_search_after_empty_read(self):
        for end in (False, None, 4, 2**63, RuntimeError('clock unavailable')):
            with self.subTest(end=end):
                self.calls.clear()
                self.picker.reset_mock()
                self.picker.return_value = -1
                self.menu._clock = Mock(side_effect=[5, end, 20, 25, 25, 125, 125, 825])
                self.assertEqual(self.choose(), 'cancelled')
                self.assertEqual(self.calls, ['local', 'supplied', 'cloud'])
                self.picker.assert_called_once_with((), ('local',), True)
                self.assertEqual(self.menu.waits_ns, dict(local=None, supplied=5, cloud=100))
                self.assertEqual(self.menu.timing, DiscoveryTiming())

    def test_failed_cloud_timer_preserves_explicit_alternatives_and_measured_waits(self):
        self.menu._clock = Mock(side_effect=[0, 3, 3, 8, 8, 7, 200, 900])
        self.picker.side_effect = ['search', -1]
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.picker.call_args_list[0].args, ((), ('cloud',), True))
        self.assertEqual(self.menu.timing, DiscoveryTiming(manual_calls=1))
        self.assertEqual(self.menu.waits_ns, dict(local=3, supplied=5, cloud=None, external=700))
        self.assertEqual(self.calls, ['local', 'supplied', 'cloud', 'external'])

    def test_clock_rollback_between_groups_cannot_establish_absence(self):
        self.menu._clock = Mock(side_effect=[0, 3, 2, 10, 110, 210, 910])
        self.picker.return_value = -1
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.calls, ['local', 'cloud'])
        self.picker.assert_called_once_with((), ('supplied',), True)
        self.assertEqual(self.menu.waits_ns, dict(local=3, supplied=None, cloud=100))
        self.assertEqual(self.menu.timing, DiscoveryTiming())
        self.menu._clock = lambda: self.now
        self.assertEqual(self.choose(), 'cancelled')
        self.assertEqual(self.menu.timing.automatic_calls, 1)
