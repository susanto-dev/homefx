"""Synthetic R9 suggestions only. No actual account, seek or service call."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from tools.resume_choice import Activity, ResumeChoice, recommend


TITLE = dict(kind='movie', trakt_id=44)
NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)
TV = Activity('profile_A', 3, TITLE, 'original', 7200, NOW - timedelta(hours=2), 3900, True)
REMOTE = replace(TV, position=2400, at=NOW)
FINISHED = replace(REMOTE, position=None, completed=True)


def choose(local=TV, trakt=REMOTE, **changes):
    args = dict(identity=TITLE, account='profile_A', generation=3, edition='original',
                duration=7200, as_of=NOW, local=local, trakt=trakt)
    return recommend(**dict(args, **changes))


class ResumeChoiceTests(unittest.TestCase):
    def test_reusing_title_input_cannot_transfer_progress_or_completion(self):
        for original in (TV, FINISHED):
            title = TITLE.copy()
            saved = replace(original, identity=title)
            title['trakt_id'] = 45
            self.assertEqual(choose(saved, None, identity=title), ResumeChoice('unavailable'))
            self.assertEqual(choose(saved, None), choose(original, None))

    def test_saved_identity_is_read_only(self):
        saved = replace(TV, identity=TITLE.copy())
        with self.assertRaises(TypeError):
            saved.identity['trakt_id'] = 45

    def test_later_rewind_wins_in_either_direction(self):
        self.assertEqual(choose(), ResumeChoice('suggest', (('trakt', 2400),)))
        self.assertEqual(choose(REMOTE, TV), ResumeChoice('suggest', (('local', 2400),)))

    def test_unavailable_remote_preserves_verified_local_progress(self):
        self.assertEqual(choose(trakt=None), ResumeChoice('suggest', (('local', 3900),)))
        self.assertEqual(choose(None, REMOTE), ResumeChoice('suggest', (('trakt', 2400),)))
        self.assertEqual(choose(None, None), ResumeChoice('empty'))
        self.assertEqual(choose(replace(TV, verified=False), None), ResumeChoice('unavailable'))

    def test_matching_positions_have_one_option_even_without_clocks(self):
        self.assertEqual(choose(trakt=replace(TV, at=None)), ResumeChoice('suggest', (('both', 3900),)))

    def test_ambiguous_clocks_require_choice_with_no_preselected_winner(self):
        for stamp in (None, TV.at, NOW.replace(tzinfo=None), NOW + timedelta(seconds=1)):
            self.assertEqual(choose(trakt=replace(REMOTE, at=stamp)),
                             ResumeChoice('ask', (('local', 3900), ('trakt', 2400))))

    def test_completion_suppresses_only_older_progress_and_allows_rewatch(self):
        self.assertEqual(choose(trakt=FINISHED), ResumeChoice('completed'))
        self.assertEqual(choose(FINISHED, FINISHED), ResumeChoice('completed'))
        self.assertEqual(choose(replace(FINISHED, at=TV.at)), ResumeChoice('suggest', (('trakt', 2400),)))
        self.assertEqual(choose(trakt=replace(FINISHED, at=None)), ResumeChoice('ask', (('local', 3900),)))
        self.assertEqual(choose(trakt=replace(FINISHED, verified=False)), ResumeChoice('unavailable'))

    def test_media_conflicts_hold_even_equal_positions_and_completion(self):
        for item in (TV, FINISHED):
            for change in (dict(edition='extended'), dict(duration=7300)):
                self.assertEqual(choose(trakt=replace(item, **change)), ResumeChoice('review_media'))

    def test_explicit_review_keeps_only_offsets_inside_both_timelines(self):
        self.assertEqual(choose(duration=3900, review=True).options, (('trakt', 2400),))
        self.assertEqual(choose(duration=2399, review=True).options, ())
        self.assertEqual(choose(trakt=replace(TV, edition='extended'), review=True).options,
                         (('both', 3900),))

    def test_explicit_review_never_revives_a_pause_before_verified_completion(self):
        finished = replace(FINISHED, edition='other')
        self.assertEqual(choose(trakt=finished, review=True).options, ())
        self.assertEqual(choose(trakt=replace(finished, at=None), review=True).options, (('local', 3900),))
        self.assertEqual(choose(finished, TV, review=True).options, ())

    def test_foreign_profile_or_episode_never_contributes_options(self):
        episode = dict(kind='episode', show_trakt_id=44, season=2, episode=1)
        for change in (dict(account='profile_B'), dict(generation=4), dict(identity=episode)):
            self.assertEqual(choose(trakt=replace(REMOTE, **change)), ResumeChoice('unavailable'))
        local = replace(TV, identity=episode)
        self.assertEqual(choose(local, replace(REMOTE, identity=episode), identity=episode).state, 'suggest')
        self.assertEqual(choose(local, replace(REMOTE, identity=dict(episode, episode=2)),
                                identity=episode), ResumeChoice('unavailable'))

    def test_zero_invalid_and_unconfirmed_terminal_samples_are_unavailable(self):
        for change in (dict(position=0), dict(position=7200), dict(position=True), dict(position=float('nan')),
                       dict(duration=float('inf')), dict(completed=True), dict(edition=''), dict(verified=1)):
            self.assertEqual(choose(trakt=replace(REMOTE, **change)), ResumeChoice('unavailable'))
