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

    def content(self, button):
        return [label.findtext('label') for label in self.panel(button).findall('control[@type="label"]')
                if visible(label, button.get('id'))]

    def test_tab_and_section_round_trips_have_no_hidden_destinations(self):
        self.assertEqual([c.findtext('label') for c in self.tabs], ['Home', 'My List', 'Search', 'Settings'])
        self.assertEqual(self.root.findtext('defaultcontrol'), self.tabs[0].get('id'))
        self.assertEqual(len({c.get('id') for c in self.buttons}), len(self.buttons))
        self.assertEqual({self.panel(tab) for tab in self.tabs}, set(self.groups))
        self.assertEqual(len(self.groups), 4)
        for tab in self.tabs:
            panel = self.panel(tab)
            options = panel.findall('control[@type="button"]')
            self.assertEqual(tab.findtext('ondown'), options[0].get('id'))
            for row in (self.tabs, options):
                for index, button in enumerate(row):
                    self.assertEqual(button.findtext('onleft'), row[index - 1].get('id'))
                    self.assertEqual(button.findtext('onright'), row[(index + 1) % len(row)].get('id'))
                    self.assertNotEqual(button.findtext('textcolor'), button.findtext('focusedcolor'))
            for option in options:
                self.assertIs(self.panel(option), panel)
                self.assertEqual(option.findtext('onup'), tab.get('id'))
                self.assertEqual(option.findtext('ondown'), option.get('id'))
                self.assertGreater(len(self.content(option)), 1)

    def test_mixed_views_filter_in_place_and_playlist_previews_are_separate(self):
        for tab in self.tabs[:3]:
            options = {c.findtext('label'): c for c in self.panel(tab).findall('control[@type="button"]')}
            mixed = self.content(tab)
            self.assertEqual(self.content(options['All']), mixed)
            for name, marker in [('Movies', 'Movie'), ('Series', 'Series')]:
                results = self.content(options[name])[1:]
                self.assertTrue(results)
                self.assertEqual(results, [row for row in mixed[1:] if marker in row])
            if tab.findtext('label') == 'My List':
                for scope, other in [('Public', 'Private'), ('Private', 'Public')]:
                    results = self.content(options[scope + ' playlists'])[1:]
                    self.assertIn(scope, str(results))
                    self.assertNotIn(other, str(results))

    def test_visible_controls_fit_the_canvas_without_overlapping(self):
        for focus in self.buttons:
            panel = self.panel(focus)
            boxes = []
            for node in self.root.findall('controls/control') + panel.findall('control'):
                if node.get('type') == 'group' or not visible(node, focus.get('id')):
                    continue
                x, y, w, h = (int(node.findtext(name)) for name in ('left', 'top', 'width', 'height'))
                self.assertTrue(0 <= x < x + w <= 1920 and 0 <= y < y + h <= 1080)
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
