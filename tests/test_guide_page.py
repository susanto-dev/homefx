"""Static guide rendering, safe source reads and usable local navigation."""
from html.parser import HTMLParser
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import guide_page


class PageElements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.focus_targets = []
        self.links = []
        self.tags = []
        self.metadata = {}
        self.sections = {}
        self.blocks = {}
        self.headings = []
        self.subheadings = set()
        self.heading_id = None
        self.definitions = []
        self.contents = []
        self.summaries = []
        self.nav = None
        self.section = None
        self.captures = {}
        self.event_handlers = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        self.tags.append(tag)
        self.event_handlers.extend(name for name in attributes if name.startswith('on'))
        if 'id' in attributes:
            self.ids.append(attributes['id'])
            if attributes.get('tabindex') == '-1':
                self.focus_targets.append('#' + attributes['id'])
        if tag == 'nav':
            self.nav = attributes.get('aria-label')
        if tag in ('h2', 'h3'):
            self.heading_id = attributes.get('id')
        if tag == 'h3':
            self.subheadings.add('#' + attributes['id'])
        if tag == 'h2':
            self.section = attributes.get('id')
            self.sections[self.section] = []
            self.blocks[self.section] = []
        if tag in ('h2', 'pre', 'summary', 'dt', 'dd') or (tag == 'a' and self.nav == 'Page sections'):
            self.captures[tag] = (attributes, [])
        if tag == 'a':
            self.links.append(attributes.get('href', ''))
        if tag == 'meta' and 'name' in attributes:
            self.metadata[attributes['name']] = attributes.get('content', '')

    def handle_data(self, data):
        for _, words in self.captures.values():
            words.append(data)
        if self.section:
            self.sections[self.section].append(data)

    def handle_endtag(self, tag):
        if tag == 'nav':
            self.nav = None
        if tag == 'main':
            self.section = None
        if tag not in self.captures:
            return
        attrs, words = self.captures.pop(tag)
        text = ''.join(words)
        if tag == 'a':
            self.contents.append((attrs['href'], text))
        elif tag == 'h2':
            self.headings.append(('#' + attrs['id'], text))
        elif tag in ('dt', 'dd'):
            self.definitions.append((self.heading_id, tag, text.strip()))
        elif tag == 'summary':
            self.summaries.append(text)
        elif tag == 'pre' and self.section:
            self.blocks[self.section].append(text)


class GuidePageTests(unittest.TestCase):
    def test_phone_metadata_headings_and_fragment_navigation_are_preserved(self):
        source = '# Install HomeFX\n\n[Start](#1-before-you-begin)\n\n## 1. Before you begin\n\nFirst.\n\n## Repeat\n\n## Repeat\n'
        page = guide_page.render(source)
        self.assertEqual(guide_page.render(source), page)
        parsed = PageElements()
        parsed.feed(page)
        self.assertEqual(parsed.ids, ['guide_top', 'install-homefx', '1-before-you-begin', 'repeat', 'repeat-1'])
        self.assertEqual(parsed.contents, [('#1-before-you-begin', '1. Before you begin'),
                                           ('#repeat', 'Repeat'), ('#repeat-1', 'Repeat')])
        self.assertEqual(parsed.metadata['viewport'], 'width=device-width,initial-scale=1')
        self.assertIn('#1-before-you-begin', parsed.links)
        self.assertIn('index.html', parsed.links)
        self.assertIn('LICENSE.txt', parsed.links)
        self.assertIn('https://github.com/susanto-dev/homefx/blob/main/docs/install.md', parsed.links)
        self.assertIn('main', parsed.tags)
        self.assertNotIn('script', parsed.tags)

    def test_short_page_has_no_empty_menu_and_long_page_links_only_second_level_headings(self):
        for count in (0, 1, 120):
            with self.subTest(count=count):
                source = '# Guide\n\n### More information\n\n' + ''.join(
                    f'## Step {n}\n\n### Details\n\n' for n in range(count))
                parsed = PageElements()
                parsed.feed(guide_page.render(source))
                self.assertEqual(parsed.contents, [(f'#step-{n}', f'Step {n}') for n in range(count)])
                self.assertEqual(parsed.contents, parsed.headings)
                self.assertEqual(parsed.summaries, ['On this page'] if count else [])
                self.assertEqual(parsed.links.count('#guide_top'), int(bool(count)))
                self.assertEqual(parsed.ids.count('guide_top'), 1)

    def test_empty_headings_keep_distinct_named_navigation_targets(self):
        parsed = PageElements()
        parsed.feed(guide_page.render('# Guide\n\n##\n\n##\n'))
        self.assertEqual(parsed.contents, [('#section', 'Section 1'), ('#section-1', 'Section 2')])
        self.assertTrue(all(target in parsed.focus_targets for target, _ in parsed.contents))

    def test_section_links_use_plain_escaped_labels_even_for_markup_and_duplicate_slugs(self):
        source = ('# Guide\n\n## **One** & [two](https://example.invalid) with `code`\n\n'
                  '## </a><script>alert("unsafe")</script>\n\n## Repeat\n\n## Repeat-1\n\n## Repeat\n')
        parsed = PageElements()
        parsed.feed(guide_page.render(source, guide='widgets'))
        self.assertEqual(parsed.contents, parsed.headings)
        self.assertEqual(parsed.contents[0][1], 'One & two with code')
        self.assertEqual(parsed.contents[1][1], '</a><script>alert("unsafe")</script>')
        self.assertEqual(parsed.contents[-1], ('#repeat-2', 'Repeat'))
        self.assertEqual(parsed.links.count('https://example.invalid'), 1)
        self.assertNotIn('script', parsed.tags)
        self.assertEqual(len(set(parsed.ids)), len(parsed.ids))

    def test_widget_page_uses_its_own_metadata_and_only_known_guide_names(self):
        page = guide_page.render('# Fixture', guide='widgets')
        self.assertIn('<title>Set up HomeFX widgets on your TV</title>', page)
        self.assertNotIn('Repository-first', page)
        with self.assertRaises(ValueError):
            guide_page.render('# Fixture', guide='../widgets')

    def test_install_link_reaches_a_private_copyable_restart_worksheet(self):
        install, widgets = PageElements(), PageElements()
        install.feed(guide_page.build(ROOT / 'docs/install.md'))
        widgets.feed(guide_page.build(ROOT / 'docs/widgets.md', guide='widgets'))
        section = 'check-a-saved-row-after-restart'
        self.assertIn('https://susanto-dev.github.io/homefx/widgets.html#' + section, install.links)
        self.assertIn(('#' + section, 'Check a saved row after restart'), widgets.contents)
        block, = widgets.blocks[section]
        # Only the fixed fields belong in the note. Never solicit account or list identifiers.
        fields = [part.strip().split(' (')[0] for part in block.split('__') if part.strip()]
        self.assertEqual(block.count('__'), len(fields))
        self.assertCountEqual(fields, [
            'Build matched', 'ZIP digest matched', 'Source version', 'Runtime fingerprint',
            'Installed runtime files', 'Kodi', 'Python', 'Skin and version', 'Saved list opened', 'Restored without setup',
            'First Home', 'Immediate revisit', 'Remote', 'Back', 'Row', 'Stopped at step',
            'Fixed status', 'Local status', 'Local Trakt wait', 'Two rows first Home', 'Two rows revisit',
        ])
        self.assertEqual(block.count('(seconds)'), 4)
        text = ' '.join(''.join(widgets.sections[section]).lower().split())
        for phrase in ('not run', 'timeout', 'never copy error text', 'private', 'titles',
                       'list names', 'history', 'account details', 'codes', 'urls', 'screenshots', 'logs'):
            self.assertIn(phrase, text)

    def test_raw_html_scripts_images_and_active_urls_are_not_embedded(self):
        page = guide_page.render('# Fixture\n\n<script>synthetic()</script>\n\n'
                                 '<iframe src="https://example.invalid/"></iframe>\n\n'
                                 '[unsafe](javascript:synthetic())\n\n'
                                 '![image](https://example.invalid/picture.png)\n')
        parsed = PageElements()
        parsed.feed(page)
        self.assertFalse({'script', 'iframe', 'img', 'form'} & set(parsed.tags))
        self.assertFalse(any(href.lower().startswith('javascript:') for href in parsed.links))
        self.assertIn('&lt;script&gt;', page)

    def test_guide_source_and_output_are_bounded_and_blank_input_rejected(self):
        for source in ('', ' \n', 'x' * (guide_page.MAX_SOURCE_BYTES + 1), None):
            with self.subTest(kind=type(source).__name__):
                with self.assertRaises(ValueError):
                    guide_page.render(source)
        with patch.object(guide_page, 'MAX_PAGE_BYTES', 10):
            with self.assertRaises(ValueError):
                guide_page.render('# Fixture')

    def test_regular_source_read_rejects_symlink_parent_and_oversize(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'guide.md'
            source.write_text('# Fixture\n')
            self.assertIn('<h1 id="fixture">Fixture</h1>', guide_page.build(source))
            link = root / 'alias.md'
            link.symlink_to(source)
            with self.assertRaises(ValueError):
                guide_page.build(link)
            alias = root / 'directory'
            alias.symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                guide_page.build(alias / 'guide.md')
            with self.assertRaises(ValueError):
                guide_page.build(root)
            source.write_bytes(b'x' * (guide_page.MAX_SOURCE_BYTES + 1))
            with self.assertRaises(ValueError):
                guide_page.build(source)

    def test_canonical_guide_has_resolvable_fragments_and_no_external_embeds(self):
        for name in ('install', 'widgets'):
            with self.subTest(guide=name):
                parsed = PageElements()
                parsed.feed(guide_page.build(ROOT / 'docs' / (name + '.md'), guide=name))
                self.assertEqual(parsed.metadata['viewport'], 'width=device-width,initial-scale=1')
                self.assertEqual(len(parsed.ids), len(set(parsed.ids)))
                self.assertTrue(parsed.headings)
                self.assertEqual(parsed.contents, parsed.headings)
                if name == 'widgets':
                    shortcuts = parsed.subheadings.intersection(parsed.links)
                    self.assertIn('#find-a-saved-list-by-name', shortcuts)
                    for target in sorted(shortcuts):
                        self.assertIn(target, parsed.focus_targets)
                self.assertEqual(parsed.links.count('#guide_top'), 1)
                self.assertIn('#guide_top', parsed.focus_targets)
                self.assertTrue(all(target in parsed.focus_targets for target, _ in parsed.contents))
                for target in parsed.links:
                    if target.startswith('#'):
                        self.assertIn(target[1:], parsed.ids)
                self.assertFalse({'script', 'iframe', 'img', 'form', 'input', 'button', 'select',
                                  'textarea', 'object', 'embed'} & set(parsed.tags))
                self.assertFalse(parsed.event_handlers)
