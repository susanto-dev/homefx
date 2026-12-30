"""Offline installation-journey links; no remote requests or live-account data."""
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest
from urllib.parse import unquote, urljoin, urlsplit

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_site
import guide_page


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'a':
            self.links.append(values.get('href', ''))
        if 'id' in values:
            self.ids.add(values['id'])


def markdown_links(source):
    for token in MarkdownIt('commonmark').parse(source):
        for child in token.children or ():
            if child.type == 'link_open':
                yield child.attrGet('href')


def external_package_link(href):
    target = urlsplit(href)
    host = (target.hostname or '').rstrip('.')
    if not host:
        return False
    path = unquote(target.path).lower()
    homefx = ((host == 'susanto-dev.github.io' and path.startswith('/homefx/'))
              or (host == 'github.com' and path.startswith('/susanto-dev/homefx/')))
    identifiers = ('skin.arctic.zephyr.mod', 'script.skinshortcuts',
                   'repository.cocoscrapers', 'umbrellaplug.github.io')
    return (path.endswith('.zip') and not homefx) or any(name in host or name in path for name in identifiers)


def local_target(source, href):
    """Map project GitHub links to checkout files; external URLs stay unchecked."""
    parsed = urlsplit(href)
    prefix = '/susanto-dev/homefx/blob/main/'
    if parsed.scheme or parsed.netloc:
        if parsed.scheme == 'https' and parsed.netloc == 'github.com' and parsed.path.startswith(prefix):
            return ROOT / unquote(parsed.path[len(prefix):]), unquote(parsed.fragment)
        return None
    return source.parent / unquote(parsed.path) if parsed.path else source, unquote(parsed.fragment)


class DocumentationTests(unittest.TestCase):
    def test_installation_journey_links_resolve_in_checkout(self):
        documents = sorted([*ROOT.glob('*.md'), *(ROOT / 'docs').rglob('*.md')])
        for source in documents:
            relative = source.relative_to(ROOT).as_posix()
            for href in markdown_links(source.read_text(encoding='utf-8')):
                with self.subTest(source=relative, href=href):
                    target = local_target(source, href)
                    if target is None:
                        continue
                    path, fragment = target
                    self.assertTrue(path.resolve().is_relative_to(ROOT), 'Link escapes checkout')
                    self.assertTrue(path.is_file(), 'Missing linked file')
                    if fragment and path.suffix == '.md':
                        parsed = Elements()
                        parsed.feed(guide_page.render(path.read_text(encoding='utf-8')))
                        self.assertIn(fragment, parsed.ids, 'Missing heading anchor')

    def test_guides_do_not_link_to_external_addon_packages_or_reference_skin(self):
        for source in [*ROOT.glob('*.md'), *(ROOT / 'docs').rglob('*.md')]:
            for href in markdown_links(source.read_text(encoding='utf-8')):
                with self.subTest(source=source.name, href=href):
                    self.assertFalse(external_package_link(href))

    def test_package_references_cover_hosts_and_paths(self):
        self.assertTrue(external_package_link('//UmbrellaPlug.GitHub.io/omega/'))
        self.assertTrue(external_package_link('https://example.org/skin%2earctic.zephyr.mod/'))
        self.assertTrue(external_package_link('https://example.org/other.ZIP?download=1'))
        self.assertFalse(external_package_link('https://susanto-dev.github.io/homefx/preview.zip'))
        self.assertFalse(external_package_link('https://creativecommons.org/licenses/by-nc-sa/3.0/'))

    def test_readme_landing_and_guide_navigation_stay_connected(self):
        readme = set(markdown_links((ROOT / 'README.md').read_text(encoding='utf-8')))
        self.assertIn('docs/install.md', readme)
        self.assertIn('https://susanto-dev.github.io/homefx/install.html', readme)
        self.assertIn('docs/widgets.md', readme)
        self.assertIn('https://susanto-dev.github.io/homefx/widgets.html', readme)
        landing = Elements()
        landing.feed(build_site._page('0.0.0', 'plugin.video.homefx-0.0.0.zip',
                                      'repository.homefx-0.0.0.zip', '0' * 64))
        pages = {'/homefx/index.html': landing, '/homefx/LICENSE.txt': Elements()}
        advanced = Elements()
        advanced.feed(build_site._advanced_page('plugin.video.homefx-0.0.0.zip'))
        pages['/homefx/advanced/index.html'] = advanced
        for name in guide_page.GUIDES:
            guide = Elements()
            guide.feed(guide_page.build(ROOT / 'docs' / (name + '.md'), guide=name))
            pages['/homefx/' + name + '.html'] = guide
        for name, other in [('install', 'widgets'), ('widgets', 'install')]:
            with self.subTest(guide=name):
                self.assertIn(name + '.html', landing.links)
                guide = pages['/homefx/' + name + '.html']
                self.assertIn('index.html', guide.links)
                self.assertIn('LICENSE.txt', guide.links)
                self.assertIn(other + '.html', guide.links)
                self.assertIn('https://github.com/susanto-dev/homefx/blob/main/docs/' + name + '.md', guide.links)

        # A Markdown file can exist in the checkout without being shipped by Pages.
        for filename in guide_page.PAGES:
            source = '/homefx/' + filename
            for href in pages[source].links:
                with self.subTest(source=source, href=href):
                    target = urlsplit(urljoin('https://susanto-dev.github.io' + source, href))
                    if target.hostname != 'susanto-dev.github.io':
                        continue
                    path = unquote(target.path)
                    if path.endswith('/'):
                        path += 'index.html'
                    self.assertIn(path, pages, 'Missing published file')
                    if target.fragment:
                        self.assertIn(unquote(target.fragment), pages[path].ids, 'Missing published anchor')

    def test_markdown_links_include_reference_links_but_ignore_code_examples(self):
        source = '[Read][guide]\n\n[guide]: guide.md#start\n\n`[not a link](missing.md)`\n'
        self.assertEqual(list(markdown_links(source)), ['guide.md#start'])
