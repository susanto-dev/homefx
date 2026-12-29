"""Bounded grant polling must preserve strict validation of mutable fixture rows."""
from unittest import TestCase
from unittest.mock import patch

from tools.personal_sources import _group
from tools.source_grants import SourceGrants


EPISODE = dict(kind='episode', show_trakt_id=1, season=0, episode=1)


def row(fixture='cloud:one'):
    return dict(identity=EPISODE.copy(), authorized=True, generation=1, fixture=fixture)


class UntrustedText(str):
    __hash__ = str.__hash__

    def __eq__(self, other):
        raise AssertionError('unexpected comparison')

    def __ne__(self, other):
        raise AssertionError('unexpected comparison')


class SourceGrantTests(TestCase):
    def test_three_full_groups_are_parsed_once_across_fifty_guard_polls(self):
        grants = SourceGrants(EPISODE.copy(), 1)
        groups = {
            'local': [row(f'/homefx-rehearsal/local{i}.mkv') for i in range(20)],
            'supplied': tuple(row(f'https://media.example/video{i}.mp4') for i in range(20)),
            'cloud': [row(f'cloud:item{i}') for i in range(20)],
        }
        with patch('tools.source_grants._group', wraps=_group) as parse:
            for origin, rows in groups.items():
                self.assertIs(grants.wrap(origin, lambda _: rows)(EPISODE.copy()), rows)
            self.assertEqual([call.args[0] for call in parse.call_args_list], list(groups))
            for _ in range(50):
                self.assertTrue(grants.current())
            self.assertEqual(parse.call_count, 3)
            # Even the last, unselected row is live and a withdrawal is permanent.
            last = groups['cloud'][-1]
            last['fixture'] = 'cloud:replacement'
            self.assertFalse(grants.current())
            last['fixture'] = 'cloud:item19'
            self.assertFalse(grants.current())
            self.assertEqual(parse.call_count, 3)

    def test_equal_looking_values_cannot_change_scalar_types(self):
        for field, value in (('generation', True), ('fixture', UntrustedText('cloud:one')),
                             ('kind', UntrustedText('episode')), ('show_trakt_id', True),
                             ('season', False), ('episode', 1.0)):
            with self.subTest(field=field):
                grants = SourceGrants(EPISODE.copy(), 1)
                rows = (row(),)
                self.assertIs(grants.wrap('cloud', lambda _: rows)(EPISODE.copy()), rows)
                target = rows[0] if field in rows[0] else rows[0]['identity']
                target[field] = value
                self.assertFalse(grants.current())

    def test_non_string_keys_fail_before_lookup_even_on_original_title(self):
        for target in ('original', 'row', 'identity'):
            with self.subTest(target=target):
                original = EPISODE.copy()
                rows = [row()]
                grants = SourceGrants(original, 1)
                self.assertIs(grants.wrap('supplied', lambda _: rows)(original.copy()), rows)
                mapping = {'original': original, 'row': rows[0], 'identity': rows[0]['identity']}[target]
                field = 'authorized' if target == 'row' else 'kind'
                mapping[UntrustedText(field)] = mapping.pop(field)
                self.assertFalse(grants.current())

    def test_detached_equivalent_rows_remain_valid_but_changed_shape_or_order_does_not(self):
        changes = {
            'extra': lambda rows: rows[-1].update(unknown=None),
            'missing': lambda rows: rows[-1].pop('identity'),
            'rename': lambda rows: rows[-1].update(other=rows[-1].pop('fixture')),
            'nested': lambda rows: rows[-1]['identity'].update(extra=1),
            'swap': lambda rows: rows.insert(-1, rows.pop()),
            'grow': lambda rows: rows.append(row('cloud:item20')),
            'shrink': lambda rows: rows.pop(),
        }
        for name, change in changes.items():
            with self.subTest(mutation=name):
                grants = SourceGrants(EPISODE.copy(), 1)
                rows = [row(f'cloud:item{i}') for i in range(20)]
                self.assertIs(grants.wrap('cloud', lambda _: rows)(EPISODE.copy()), rows)
                rows[-1] = dict(reversed(row('cloud:item19').items()))
                self.assertTrue(grants.current())
                change(rows)
                self.assertFalse(grants.current())
