"""Personal source choice through one tagged, recording-only local session."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

from test_native_playback import EPISODE, FIXTURE, MOVIE
from test_native_return import REF, view
from test_native_selection import SECOND, source
from test_resume_prompt import NOW, REMOTE
from tools.native_origin import ContinueOrigin
from tools.native_playback import EventResult
from tools.resume_prompt import ResumeView
from tools.source_discovery import SourceDiscovery
from tools.source_handoff import LocalFixture, SourceHandoff


NS = 1_000_000_000


def grant(path, title=EPISODE):
    return dict(source(path, title), generation=4)


class SourceAdapterTests(TestCase):
    def setUp(self):
        self.owner, self.cancelled = 4, False
        self.record = Mock(return_value=None)
        self.file = Mock(return_value=FIXTURE)
        self.position = Mock(return_value=0)
        self.duration = Mock(return_value=100)
        self.track = Mock(return_value=None)
        self.fixture = LocalFixture(self.record, self.file, self.position, self.duration,
                                    lambda: ['eng', 'eng'], self.track)
        self.local = Mock(return_value=[grant(SECOND), grant(FIXTURE)])
        self.supplied = Mock(return_value=[grant('https://host.example/demo')])
        self.cloud = Mock(return_value=[grant('cloud:one')])
        self.search = Mock(return_value=[])
        self.provider = Mock()
        self.media = Mock()
        self.media.play.return_value = None
        self.picker = Mock(return_value=1)
        self.menu = SourceDiscovery(4, lambda: self.cancelled, lambda: self.owner, local_fixture=self.fixture,
                                    provider=self.provider, host_player=Mock(), media_player=self.media,
                                    resume_account='profile_A')
        self.adapter = self.menu.local_adapter

    def tearDown(self):
        self.search.assert_not_called()
        self.assertEqual(self.provider.mock_calls, [])

    def choose(self, title=EPISODE, **changes):
        options = dict(local=self.local, supplied=self.supplied, cloud=self.cloud, picker=self.picker,
                       reviewed=True, configured=True, enabled=True, search=self.search)
        return self.menu.choose(title.copy(), **dict(options, **changes))

    def start(self, **changes):
        self.assertEqual(self.choose(**changes), ('accepted', None))
        tags = (self.record.call_args.args[1],)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=tags, at_ns=0)(), EventResult.ACCEPTED)
        return tags

    def test_personal_choice_to_timers_track_review_and_reordered_continue_return(self):
        outcome = Mock(return_value='scrobble')
        options = dict(exclusive=lambda: True, unmodified=lambda *_: True, outcome=outcome)
        self.adapter.bind_review(**options)
        with self.assertRaisesRegex(ValueError, 'reporter_already_bound'):
            self.adapter.bind_review(**options)
        tags = self.start(local_origin=ContinueOrigin(REF, view(), 0))
        self.picker.assert_called_once_with((('local', 'local', 0), ('local', 'local', 1),
                                             ('supplied', 'host', 2), ('cloud', 'cloud', 3)), (), True)
        self.record.assert_called_once_with(FIXTURE, tags[0])
        self.assertIsNone(self.menu.local_callbacks)
        self.assertEqual(self.adapter.report(origins=tags), 'recorded')
        self.assertEqual(self.adapter.sample(origins=tags, at_ns=0), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.select_subtitle(lambda _: 1, requested=True, origins=tags), 'selected')
        self.track.assert_called_once_with(1, tags[0])
        self.position.return_value = 95
        self.assertEqual(self.adapter.sample(origins=tags, at_ns=95 * NS), EventResult.ACCEPTED)
        stop = self.adapter.capture('onPlayBackStopped', origins=tags)
        self.assertEqual(self.choose(), ('busy', None))
        self.local.assert_called_once_with(EPISODE)
        self.assertIsNone(self.adapter.return_index(REF, view(), origins=tags))
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.assertEqual(self.adapter.report(origins=tags), 'watched')
        self.assertEqual(self.adapter.report(origins=tags), 'duplicate')
        outcome.assert_called_once()
        title, generation, attempt, sample = outcome.call_args.args
        self.assertEqual((title, generation, attempt, sample.position), (EPISODE, 4, 1, 95))
        fresh = view()
        fresh['items'].insert(0, dict(MOVIE, playable=False, item_ref='c' * 64))
        self.assertEqual(self.adapter.return_index(REF, fresh, origins=tags), 1)
        self.assertIsNone(self.adapter.return_index(REF, fresh, origins=tags))
        self.media.play.assert_not_called()

    def test_movie_resume_uses_one_independent_landing_and_only_requested_group(self):
        tags = self.start(title=MOVIE, scope='local', local=lambda _: [grant(SECOND, MOVIE), grant(FIXTURE, MOVIE)])
        self.supplied.assert_not_called()
        self.cloud.assert_not_called()
        remote = ResumeView('profile_A', FIXTURE, 'cut', 7200, None, REMOTE)
        self.assertEqual(self.adapter.resume(origins=tags, started_ns=0, as_of=NOW, read=lambda: remote,
                                             prompt=lambda *_: 0), ('resume', 2400))
        self.position.assert_not_called()
        self.position.return_value, self.duration.return_value = 2400, 7200
        self.assertTrue(self.adapter.observe_landing(NS, origins=tags))
        self.assertFalse(self.adapter.observe_landing(2 * NS, origins=tags))
        self.position.assert_called_once_with()
        self.record.assert_called_once_with(FIXTURE, tags[0])

    def test_tagged_configuration_rejects_second_recorder_or_missing_probes(self):
        for changes in (dict(local_player=Mock(), local_fixture=self.fixture), dict(local_fixture=object()),
                        dict(local_fixture=replace(self.fixture, record=None)),
                        dict(local_fixture=replace(self.fixture, position=None)),
                        dict(local_fixture=replace(self.fixture, record_track=None))):
            with self.assertRaises(ValueError):
                SourceDiscovery(4, lambda: False, lambda: 4, **changes)
        self.record.assert_not_called()

    def test_snapshot_menu_rechecks_original_grant_then_allows_fresh_choice(self):
        rows = [grant(FIXTURE)]

        def owner():
            rows[0]['authorized'] = True
            return self.owner

        menu = SourceHandoff(4, lambda: False, owner, local_fixture=self.fixture)

        def revoke(*_):
            rows[0]['authorized'] = False
            return 0

        self.assertEqual(menu.choose(EPISODE, local=rows, supplied=[], cloud=[], picker=revoke),
                         ('cancelled', None))
        self.assertTrue(rows[0]['authorized'])
        self.record.assert_not_called()
        self.assertEqual(menu.choose(EPISODE, local=[grant(FIXTURE)], supplied=[], cloud=[], picker=lambda *_: 0),
                         ('accepted', None))
        tags = (self.record.call_args.args[1],)
        self.assertEqual(menu.local_adapter.capture('onAVStarted', origins=tags)(), EventResult.ACCEPTED)

    def test_closed_view_vetoes_personal_read_before_disclosing_title(self):
        for scope in (None, 'local', 'supplied', 'cloud'):
            self.assertEqual(self.choose(scope=scope, view_current=lambda: False), ('cancelled', None))
        self.local.assert_not_called()
        self.supplied.assert_not_called()
        self.cloud.assert_not_called()
        self.picker.assert_not_called()
        self.record.assert_not_called()

    def test_closing_picker_at_record_entry_allows_delayed_start_stop_and_reopen(self):
        visible = True

        def close(*_):
            nonlocal visible
            visible = False

        self.record.side_effect = close
        self.assertEqual(self.choose(view_current=lambda: visible), ('accepted', None))
        tags = (self.record.call_args.args[1],)
        self.assertEqual(self.adapter.capture('onAVStarted', origins=tags)(), EventResult.ACCEPTED)
        stop = self.adapter.capture('onPlayBackStopped', origins=tags)
        self.assertEqual(self.choose(), ('busy', None))
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.record.side_effect = None
        self.assertNotEqual(tags, self.start())

    def test_releasing_title_and_grants_at_record_entry_allows_synchronous_callbacks(self):
        title = EPISODE.copy()
        rows = [grant(FIXTURE)]
        events = []

        def close(item, tag):
            title.clear()
            rows.clear()
            for name in ('onAVStarted', 'onPlayBackStopped'):
                events.append(self.adapter.capture(name, origins=(tag,))())

        self.record.side_effect = close
        result = self.menu.choose(title, scope='local', local=lambda _: rows, supplied=self.supplied,
                                  cloud=self.cloud, picker=lambda *_: 0)
        self.assertEqual(events, [EventResult.ACCEPTED, EventResult.ACCEPTED])
        self.assertEqual(result, ('accepted', None))
        self.record.side_effect = None
        self.start()

    def test_record_entry_keeps_shutdown_and_generation_checks(self):
        for reason in ('cancelled', 'owner'):
            with self.subTest(reason=reason):
                self.cancelled, self.owner = False, 4
                menu = SourceHandoff(4, lambda: self.cancelled, lambda: self.owner, local_fixture=self.fixture)

                def interrupt(*_):
                    if reason == 'owner':
                        self.owner += 1
                    else:
                        self.cancelled = True

                self.record.side_effect = interrupt
                self.assertEqual(menu.choose(EPISODE, local=[grant(FIXTURE)], supplied=[], cloud=[],
                                             picker=lambda *_: 0), ('start_uncertain', None))
                tags = (self.record.call_args.args[1],)
                self.assertEqual(menu.local_adapter.capture('onAVStarted', origins=tags)(), EventResult.TERMINAL)

    def test_restoring_grant_in_later_reader_does_not_revive_detached_local_choice(self):
        selected = self.local.return_value[1]

        def revoke(_):
            selected['authorized'] = False
            return []

        def restore(_):
            selected['authorized'] = True
            return []

        self.assertEqual(self.choose(supplied=revoke, cloud=restore), ('cancelled', None))
        self.assertTrue(selected['authorized'])
        self.record.assert_not_called()
        self.start()

    def test_native_probes_cannot_restore_a_grant_withdrawn_by_the_previous_probe(self):
        for probe, restore in (('generation', 'view'), ('generation', 'cancelled'),
                               ('cancelled', 'view'), ('view', 'cancelled')):
            with self.subTest(probe=probe, restore=restore):
                row = grant(FIXTURE)
                picked = revoked = False
                checks = 0

                def pick(*_):
                    nonlocal picked
                    picked = True
                    return 1

                def change(name):
                    nonlocal revoked
                    if not revoked and name == probe:
                        row['authorized'] = False
                        revoked = True
                    elif revoked and name == restore:
                        row['authorized'] = True

                def owner():
                    nonlocal checks
                    if picked:
                        checks += 1
                        if checks == 2:  # First owner probe inside the native session.
                            change('generation')
                    return 4

                def cancelled():
                    if checks >= 2:
                        change('cancelled')
                    return False

                def visible():
                    if checks >= 2:
                        change('view')
                    return True

                menu = SourceDiscovery(4, cancelled, owner, local_fixture=self.fixture)
                result = menu.choose(EPISODE, local=lambda _: [grant(SECOND), row], supplied=self.supplied,
                                     cloud=self.cloud, picker=pick, view_current=visible)
                self.assertTrue(revoked)
                self.assertEqual(result, ('cancelled', None))
                self.record.assert_not_called()

    def test_owner_drift_after_start_blocks_timers_controls_and_other_routes(self):
        tags = self.start()
        self.owner += 1
        self.assertEqual(self.adapter.sample(origins=tags), EventResult.STALE)
        self.position.assert_not_called()
        picker = Mock(return_value=1)
        self.assertEqual(self.adapter.select_subtitle(picker, requested=True, origins=tags), 'stale')
        picker.assert_not_called()
        self.track.assert_not_called()
        self.assertEqual(self.choose(scope='supplied'), ('busy', None))
        self.supplied.assert_called_once_with(EPISODE)
        self.media.play.assert_not_called()

    def test_back_unknown_or_unauthorized_group_never_implicitly_selects_an_alternative(self):
        for rows in (None, [grant(FIXTURE), dict(grant(SECOND), authorized=1)],
                     [grant('file:///private.mp4')], [grant(FIXTURE, MOVIE)]):
            self.local.return_value = rows
            picker = Mock(return_value=-1)
            self.assertEqual(self.choose(picker=picker), ('cancelled', None))
            picker.assert_called_once_with((('supplied', 'host', 0), ('cloud', 'cloud', 1)), ('local',), True)
        self.local.side_effect = TimeoutError
        self.assertEqual(self.choose(supplied=lambda _: [], cloud=lambda _: [], picker=lambda *_: -1),
                         ('cancelled', None))
        self.record.assert_not_called()
        self.media.play.assert_not_called()

    def test_valid_picker_cannot_outlive_identity_authorization_view_owner_or_cancellation(self):
        visible = True
        for change, expected in (('title', 'cancelled'), ('rights', 'cancelled'), ('view', 'cancelled'),
                                 ('owner', 'session_changed'), ('cancel', 'cancelled')):
            with self.subTest(change=change):
                self.owner, self.cancelled, visible = 4, False, True
                self.local.return_value = [grant(SECOND), grant(FIXTURE)]

                def pick(*_):
                    nonlocal visible
                    if change == 'title':
                        self.local.return_value[1]['identity']['episode'] += 1
                    elif change == 'rights':
                        self.local.return_value[1]['authorized'] = False
                    elif change == 'view':
                        visible = False
                    elif change == 'owner':
                        self.owner += 1
                    else:
                        self.cancelled = True
                    return 1

                self.assertEqual(self.choose(picker=pick, view_current=lambda: visible), (expected, None))
        self.record.assert_not_called()
        self.media.play.assert_not_called()

    def test_lost_ack_after_synchronous_start_blocks_replay_until_tagged_terminal_delivery(self):
        starts = []

        def lost_ack(item, tag):
            starts.append(self.adapter.capture('onAVStarted', origins=(tag,), at_ns=0)())
            raise TimeoutError

        self.record.side_effect = lost_ack
        self.assertEqual(self.choose(), ('start_uncertain', None))
        self.assertEqual(starts, [EventResult.ACCEPTED])
        old = (self.record.call_args.args[1],)
        stop = self.adapter.capture('onPlayBackStopped', origins=old)
        delayed = self.adapter.capture('onPlayBackEnded', origins=old)
        self.assertEqual(self.choose(), ('busy', None))
        self.record.assert_called_once_with(FIXTURE, old[0])
        self.assertEqual(stop(), EventResult.ACCEPTED)
        self.record.side_effect = None
        replay = self.start()
        self.assertNotEqual(old, replay)
        self.assertEqual(delayed(), EventResult.TERMINAL)
        for tags in ((), old + replay, (FIXTURE,)):
            self.assertEqual(self.adapter.capture('onPlayBackStopped', origins=tags)(), EventResult.INVALID)
            self.assertEqual(self.adapter.sample(origins=tags), EventResult.INVALID)
        self.assertEqual(self.adapter.sample(origins=old), EventResult.STALE)
        self.position.assert_not_called()
        self.assertEqual(self.choose(), ('busy', None))
        self.assertEqual(self.record.call_count, 2)

    def test_dialog_holds_menu_reservation_and_next_choice_retires_old_return(self):
        tags = self.start(local_origin=ContinueOrigin(REF, view(), 0))
        nested = []

        def dialog():
            nested.append(self.adapter.capture('onPlayBackStopped', origins=tags)())
            nested.append(self.choose())
            return 'cancelled'

        self.assertEqual(self.adapter.search_subtitles(dialog, requested=True, origins=tags), 'stale')
        self.assertEqual(nested, [EventResult.ACCEPTED, ('busy', None)])
        self.assertEqual(self.choose(picker=lambda *_: -1), ('cancelled', None))
        self.assertIsNone(self.adapter.return_index(REF, view(), origins=tags))

    def test_supplied_media_choice_still_owns_recorder_until_delivered_stop(self):
        link = 'https://media.example/one.mp4'
        self.assertEqual(self.choose(supplied=lambda _: [grant(link)], picker=lambda *_: 2), ('accepted', None))
        self.media.play.assert_called_once_with(item=link)
        self.record.assert_not_called()
        self.assertEqual(self.choose(), ('busy', None))
        self.assertEqual(self.menu.media_callbacks.callback('onPlayBackStopped')(), EventResult.ACCEPTED)
        self.start()
        self.media.play.assert_called_once_with(item=link)
