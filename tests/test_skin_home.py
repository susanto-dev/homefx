"""Walk the original, unpackaged Kodi home prototype without starting Kodi."""
from itertools import combinations
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree as ET


HOME = Path(__file__).resolve().parents[1] / 'skin' / '1080i' / 'Home.xml'


def visible(control, focus):
    """Evaluate only the focus conditions used by this layout."""
    expression = control.findtext('visible')
    if expression is None:
        return True

    def matches(term):
        match = re.fullmatch(r'(!?)Control\.HasFocus\(([0-9]+)\)', term)
        if not match:
            raise ValueError('Expected a focus condition')
        return (match[2] == focus) != bool(match[1])

    return any(all(matches(term) for term in group.split(' + ')) for group in expression.split(' | '))


class SkinHomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ET.parse(HOME).getroot()
        cls.tabs = cls.root.findall('./controls/control[@type="button"]')
        cls.groups = cls.root.findall('./controls/control[@type="group"]')
        cls.buttons = cls.root.findall('.//control[@type="button"]')

    def panel(self, button):
        group, = [g for g in self.groups if visible(g, button.get('id'))]
        return group

    def labels(self, button):
        return [label for label in self.panel(button).findall('control[@type="label"]')
                if visible(label, button.get('id'))]

    def content(self, button):
        return [label.findtext('label') for label in self.labels(button)]

    def cards(self, button):
        """Read the visible row across the screen, independently of XML order."""
        filters = self.panel(button).findall('control[@type="button"]')
        bottom = max(int(c.findtext('top')) + int(c.findtext('height')) for c in filters)
        rows = {}
        for label in self.labels(button):
            y = int(label.findtext('top'))
            if y >= bottom:
                rows.setdefault(y, []).append((int(label.findtext('left')), label.findtext('label')))
        heading, titles, *metadata = [sorted(rows[y]) for y in sorted(rows)]
        self.assertEqual(len(heading), 1)
        self.assertEqual(titles[0][0], heading[0][0])
        self.assertLessEqual(len(titles), 4)
        self.assertEqual(len({name for _, name in titles}), len(titles))
        if self.panel(button) is self.panel(self.tabs[0]):
            details, = metadata
            self.assertEqual([x for x, _ in titles], [x for x, _ in details])
            return [(name, meta) for (_, name), (_, meta) in zip(titles, details)]
        self.assertFalse(metadata)
        return [tuple(caption.split(' · ')) for _, caption in titles]

    def test_tab_and_section_round_trips_have_no_hidden_destinations(self):
        self.assertEqual([c.findtext('label') for c in self.tabs], ['Home', 'My List', 'Search', 'Settings'])
        self.assertEqual(self.root.findtext('defaultcontrol'), self.tabs[0].get('id'))
        self.assertEqual(len({c.get('id') for c in self.buttons}), len(self.buttons))
        self.assertEqual({self.panel(tab) for tab in self.tabs}, set(self.groups))
        self.assertEqual(len(self.groups), 4)
        self.assertEqual([tab.get('id') for tab in self.tabs], ['101', '102', '103', '104'])
        sections = (
            ['All', 'Movies', 'Series'],
            ['All', 'Movies', 'Series', 'Public playlists', 'Private playlists'],
            ['All', 'Movies', 'Series'],
            ['Display', 'Privacy'],
        )
        for base, (tab, names) in enumerate(zip(self.tabs, sections), 2):
            panel = self.panel(tab)
            options = panel.findall('control[@type="button"]')
            self.assertEqual([(c.get('id'), c.findtext('label')) for c in options],
                             [(str(base * 100 + i), name) for i, name in enumerate(names, 1)])
            self.assertEqual(tab.findtext('onup'), tab.get('id'))
            self.assertEqual(tab.findtext('ondown'), options[0].get('id'))
            for row in (self.tabs, options):
                self.assertEqual(row, sorted(row, key=lambda c: int(c.findtext('left'))))
                self.assertEqual(len({c.findtext('top') for c in row}), 1)
                for index, button in enumerate(row):
                    self.assertIsNone(button.find('visible'))
                    self.assertEqual(button.findtext('onleft'), row[index - 1].get('id'))
                    self.assertEqual(button.findtext('onright'), row[(index + 1) % len(row)].get('id'))
                    self.assertRegex(button.findtext('focusedcolor'), r'^FF[0-9A-F]{6}$')
                    self.assertNotEqual(button.findtext('textcolor'), button.findtext('focusedcolor'))
            for option in options:
                self.assertIs(self.panel(option), panel)
                self.assertEqual(option.findtext('onup'), tab.get('id'))
                self.assertEqual(option.findtext('ondown'), option.get('id'))
                self.assertGreater(len(self.content(option)), 1)

    def test_remote_hint_tracks_focus_and_omits_directions_that_do_nothing(self):
        hints = [node for node in self.root.findall('controls/control[@type="label"]')
                 if node.findtext('label').startswith('Offline sample')]
        for button in self.buttons:
            with self.subTest(focus=button.findtext('label'), control=button.get('id')):
                active, = [node for node in hints if visible(node, button.get('id'))]
                text = active.findtext('label')
                for key in ('Left', 'Right', 'Up', 'Down'):
                    moves = button.findtext('on' + key.lower()) != button.get('id')
                    self.assertEqual(key in text.split(), moves)
                if button in self.tabs:
                    self.assertIn('switch tabs', text)
                    self.assertIn('Display' if button is self.tabs[-1] else 'filters', text)
                else:
                    tab, = [tab for tab in self.tabs if tab.get('id') == button.findtext('onup')]
                    self.assertIn('Up to ' + tab.findtext('label') + ' tab', text)

    def test_mixed_views_filter_in_place_and_playlist_previews_are_separate(self):
        for tab in self.tabs[:3]:
            options = {c.findtext('label'): c for c in self.panel(tab).findall('control[@type="button"]')}
            mixed = self.cards(tab)
            self.assertEqual(self.content(options['All']), self.content(tab))
            self.assertEqual(self.cards(options['All']), mixed)
            for _, meta in mixed:
                self.assertIn(meta.split(' · ')[0], ('Movie', 'Series'))
            for name, marker in [('Movies', 'Movie'), ('Series', 'Series')]:
                results = self.cards(options[name])
                self.assertTrue(results)
                self.assertEqual(results, [row for row in mixed if row[1].startswith(marker)])
            if tab.findtext('label') == 'My List':
                for scope, other, owner, expected in [
                    ('Public', 'Private', 'Mira', ['Glass Harbor', 'Harbor Lights West']),
                    ('Private', 'Public', 'you', ['Paper Aurora', 'Quiet Meridian', 'In the Pines']),
                ]:
                    selection = options[scope + ' playlists']
                    results = ' '.join(self.content(selection))
                    self.assertIn(scope, results)
                    self.assertNotIn(other.lower(), results.lower())
                    self.assertIn('By ' + owner, results)
                    self.assertIn(f'{len(expected)} titles', results)
                    self.assertEqual([name for name, _ in self.cards(selection)], expected)

    def test_home_feature_tracks_the_visible_filter_and_progress(self):
        home = self.tabs[0]
        filters = self.panel(home).findall('control[@type="button"]')
        self.assertEqual(len(self.cards(home)), 4)
        for focus in [home] + filters:
            title, = [c for c in self.labels(focus) if c.findtext('font') == 'HomeFXTitle']
            self.assertLess(int(title.findtext('top')), int(filters[0].findtext('top')))
            movie = focus.findtext('label') == 'Movies'
            name = 'Glass Harbor' if movie else 'Harbor Lights West'
            remaining = '42 min left' if movie else '24 min left'
            self.assertEqual(title.findtext('label'), name)
            self.assertIn(remaining, dict(self.cards(focus))[name])
            self.assertEqual(sum(remaining in line for line in self.content(focus)), 2)

    def test_my_list_features_first_visible_title_or_playlist_without_extra_focus(self):
        home, library, search, _ = self.tabs
        options = self.panel(library).findall('control[@type="button"]')
        self.assertEqual(len(self.buttons), 17)

        def feature(focus):
            return [node.findtext('label') for node in self.labels(focus)
                    if 234 <= int(node.findtext('top')) < 505]

        for focus in [library] + options[:3]:
            name, kind = self.cards(focus)[0]
            title, info, story = feature(focus)
            self.assertEqual(title, name)
            self.assertTrue(info.startswith(kind))
            self.assertTrue(story)
            if kind == 'Series':
                self.assertEqual(feature(focus), feature(self.panel(search).findall('control[@type="button"]')[2]))
            else:
                self.assertEqual(' '.join(info.split()), dict(self.cards(home))[title])
                self.assertNotIn('left', info)
        for focus, playlist in zip(options[3:], ('Coastal stories', 'Sunday picks')):
            title, metadata = feature(focus)
            self.assertEqual(title, playlist)
            self.assertIn('titles', metadata)

    def test_search_feature_tracks_first_match_and_agrees_with_home(self):
        home, _, search, _ = self.tabs
        filters = self.panel(search).findall('control[@type="button"]')
        home_filters = self.panel(home).findall('control[@type="button"]')
        for focus in [search] + filters:
            title, kind = self.cards(focus)[0]
            feature = [node.findtext('label') for node in self.labels(focus)
                       if 234 <= int(node.findtext('top')) < 505]
            home_focus = home_filters[1 if kind == 'Movie' else 2]
            self.assertEqual(len(feature), 3)
            self.assertEqual(feature[0], title)
            self.assertTrue(feature[1].startswith(kind))
            self.assertIn('min left', feature[1])
            self.assertEqual(feature, [node.findtext('label') for node in self.labels(home_focus)
                                       if 234 <= int(node.findtext('top')) < 505])
            self.assertIn('“Harbor”', self.content(focus)[0])

    def test_search_keeps_offline_scope_and_settings_replace_the_explanation(self):
        search, settings = self.tabs[2:]
        for focus in [search] + self.panel(search).findall('control[@type="button"]'):
            text = ' '.join(self.content(focus))
            self.assertIn('local matches', text.lower())
            self.assertIn('Only an explicit Search Trakt request', text)
            self.assertIn('offline', text)
            for name, _ in self.cards(focus):
                self.assertIn('Harbor', name)
        display, privacy = self.panel(settings).findall('control[@type="button"]')
        self.assertEqual(self.content(settings), self.content(display))
        for active, inactive, value in [(display, privacy, '1920 × 1080'),
                                        (privacy, display, 'No connected account')]:
            self.assertIn(value, ' '.join(self.content(active)))
            self.assertNotIn(value, ' '.join(self.content(inactive)))

    def test_settings_distinguishes_saved_rows_from_temporary_artwork_without_extra_steps(self):
        settings = self.tabs[-1]
        display, privacy = self.panel(settings).findall('control[@type="button"]')
        self.assertEqual(settings.findtext('ondown'), display.get('id'))
        self.assertEqual(display.findtext('onright'), privacy.get('id'))
        for button, left, right in (
                (settings, ('SAVED', '3 of 100 pinned lists'), ('THIS SESSION', 'Text only')),
                (display, ('SAVED', '3 of 100 pinned lists'), ('THIS SESSION', 'Text only')),
                (privacy, ('No connected account', 'Home pins'), ('No saved queries', 'separate choice'))):
            details = [node for node in self.labels(button) if int(node.findtext('top')) > 600]
            self.assertEqual(len(details), 6)
            for x, phrases in ((104, left), (992, right)):
                labels = [n.findtext('label') for n in details if int(n.findtext('left')) == x]
                self.assertEqual(len(labels), 3)
                for phrase in phrases:
                    self.assertIn(phrase, ' '.join(labels))

    def test_visible_controls_fit_the_canvas_without_overlapping(self):
        for focus in self.buttons:
            panel = self.panel(focus)
            boxes = []
            for node in self.root.findall('controls/control') + panel.findall('control'):
                if node.get('type') == 'group' or not visible(node, focus.get('id')):
                    continue
                x, y, w, h = (int(node.findtext(name)) for name in ('left', 'top', 'width', 'height'))
                # Leave five percent clear on each edge of the 1080p canvas.
                self.assertTrue(96 <= x < x + w <= 1824 and 54 <= y < y + h <= 1026)
                boxes.append((x, y, x + w, y + h))
            for (x, y, r, b), (xx, yy, rr, bb) in combinations(boxes, 2):
                self.assertTrue(r <= xx or rr <= x or b <= yy or bb <= y)

    def test_static_text_and_focus_only(self):
        self.assertFalse((HOME.parents[1] / 'addon.xml').exists())
        allowed = {'window', 'defaultcontrol', 'controls', 'control', 'left', 'top', 'width', 'height',
                   'font', 'textcolor', 'focusedcolor', 'aligny', 'label', 'visible'}
        navigation = {'onup', 'ondown', 'onleft', 'onright'}
        for element in self.root.iter():
            self.assertIn(element.tag, allowed | navigation)
            if element.tag == 'control':
                self.assertIn(element.get('type'), ('button', 'label', 'group'))
            if element.tag in navigation:
                self.assertRegex(element.text, r'^[0-9]+$')
            self.assertNotRegex(element.text or '', r'\$|://|\[|\]')
