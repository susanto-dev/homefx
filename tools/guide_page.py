"""Render reviewed Markdown as bounded, static guide pages."""
from html import escape
from pathlib import Path
import re
import stat

from markdown_it import MarkdownIt

import build_development_test
from development_download import VideoDownload


MAX_SOURCE_BYTES = 64 * 1024
MAX_PAGE_BYTES = 256 * 1024


GUIDES = {
    'install': (
        'Install HomeFX on Android and Google TV',
        'Repository-first HomeFX preview installation, first-use checks and demo widgets for Kodi on Android and Google TV.',
        '<a href="widgets.html">Widget setup</a>',
    ),
    'widgets': (
        'Set up HomeFX widgets on your TV',
        'Choose Kodi widget folders, assign home-screen rows in your existing skin and check navigation after restart.',
        '<a href="install.html">Installation guide</a>',
    ),
}
PAGES = tuple(name + '.html' for name in GUIDES)
BUILD_SECTIONS = {'install': 'check-the-installed-video-build', 'widgets': 'check-a-saved-row-after-restart'}


def _build_check(video):
    """Display only the three public identifiers from a verified download."""
    if not isinstance(video, VideoDownload) or not all(type(value) is str for value in video):
        raise ValueError('Invalid video build')
    prefix = build_development_test.VIDEO_ID + '-' + build_development_test.VERSION + '-'
    archive = re.fullmatch(re.escape(prefix) + r'([0-9a-f]{64})\.zip', video.name)
    if (not archive or not re.fullmatch(r'[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}', video.source_version)
            or not re.fullmatch(r'[0-9a-f]{64}', video.runtime_sha256)):
        raise ValueError('Invalid video build')
    return f'''<aside class="build-check" aria-label="Current Development Video download">
<strong>Current Development Video download</strong>
<p>Your TV may have an older build. Compare the first two values with Device / build information.</p>
<dl>
<dt>Source version</dt><dd><code>{escape(video.source_version)}</code></dd>
<dt>Runtime fingerprint</dt><dd><code>{escape(video.runtime_sha256)}</code></dd>
<dt>ZIP SHA-256</dt><dd><code>{archive.group(1)}</code></dd>
</dl>
<a href="index.html#development">Check the ZIP on the download page</a>
</aside>
'''


def _section_label(inline):
    """Keep visible heading text without nesting formatting or links inside a link."""
    text = ''.join(' ' if child.type in ('softbreak', 'hardbreak') else child.content
                   for child in inline.children if child.type in ('text', 'code_inline', 'softbreak', 'hardbreak'))
    return escape(text.strip())


def render(source, *, guide='install', video=None):
    """Render original documentation, with raw HTML and embedded images disabled."""
    if not isinstance(source, str) or not source.strip() or len(source.encode('utf-8')) > MAX_SOURCE_BYTES:
        raise ValueError('Invalid guide')
    if guide not in GUIDES:
        raise ValueError('Unknown guide')
    markdown = MarkdownIt('commonmark', {'html': False}).disable('image')
    tokens = markdown.parse(source)
    used = set()
    sections = []
    insertion = None
    for index, token in enumerate(tokens):
        if token.type == 'heading_open':
            title = tokens[index + 1].content.lower()
            base = re.sub(r'[^a-z0-9 -]', '', title).replace(' ', '-') or 'section'
            anchor, suffix = base, 0
            while anchor in used:
                suffix += 1
                anchor = base + '-' + str(suffix)
            used.add(anchor)
            token.attrSet('id', anchor)
            if video is not None and anchor == BUILD_SECTIONS[guide]:
                # Markdown headings consist of open, inline and close tokens.
                insertion = index + 3
                token.attrSet('tabindex', '-1')
            if token.tag in ('h2', 'h3'):
                token.attrSet('tabindex', '-1')
            if token.tag == 'h2':
                label = _section_label(tokens[index + 1]) or f'Section {len(sections) + 1}'
                sections.append(f'<li><a href="#{anchor}">{label}</a></li>')
    contents = back = ''
    if sections:
        contents = ('<details class="contents"><summary>On this page</summary>'
                    '<nav aria-label="Page sections"><ul>' + ''.join(sections) + '</ul></nav></details>')
        back = '<a class="back" href="#guide_top">Back to top</a>'
    if video is None:
        body = markdown.renderer.render(tokens, markdown.options, {})
    else:
        if insertion is None:
            raise ValueError('Missing guide build section')
        body = (markdown.renderer.render(tokens[:insertion], markdown.options, {}) + _build_check(video)
                + markdown.renderer.render(tokens[insertion:], markdown.options, {}))
    page_title, description, other_link = GUIDES[guide]
    page = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>''' + page_title + '''</title>
<meta name="description" content="''' + description + '''">
<style>
*{box-sizing:border-box}body{margin:0;background:#18263a;color:#eef5fa;font:18px/1.65 system-ui,sans-serif}
.wrap{max-width:48rem;margin:auto;padding:1rem clamp(1rem,4vw,2rem) 3rem}a{color:#9ce3ef;overflow-wrap:anywhere}
:focus-visible{outline:3px solid #fff;outline-offset:4px}[id]{scroll-margin-top:1rem}
#guide_top{display:flex;flex-wrap:wrap;column-gap:1rem;border-bottom:1px solid #65788f;margin-bottom:1rem}
#guide_top a,.back{display:inline-block;padding:.65rem .15rem}
.contents{background:#22364f;border:1px solid #65788f;border-radius:.5rem}
summary,nav a,.back{min-height:48px}summary{padding:.65rem 1rem;cursor:pointer;font-weight:700}
.contents ul{list-style:none;margin:0;padding:0 1rem}.contents li{margin:0;border-top:1px solid #65788f}
.contents a{display:block;padding:.65rem 0}.contents a:focus-visible{outline-offset:0}
h1,h2,h3{overflow-wrap:anywhere}h1{font-size:clamp(2rem,7vw,2.8rem);line-height:1.15}
h2{font-size:1.5rem;line-height:1.3;margin-top:2.5rem}h3{font-size:1.15rem;margin-top:1.8rem}li{margin:.65rem 0}
ol,ul{padding-left:1.5rem}code{font-size:.92em;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere}
blockquote{margin:1.25rem 0;padding:.25rem 1rem;border-left:4px solid #9ce3ef;background:#22364f}
.build-check{border:1px solid #65788f;border-radius:.5rem;padding:1rem;break-inside:avoid}
.build-check p,.build-check dl{margin:.5rem 0}.build-check dt{font-weight:600}
.build-check dd{margin:0 0 .5rem}.build-check code{-webkit-user-select:all;user-select:all}
.build-check a{display:inline-block;padding:.65rem 0;min-height:48px}
footer{margin-top:2.5rem;border-top:1px solid #65788f;padding-top:1rem;font-size:.9rem}
@media print{
body,blockquote{color:#000;background:#fff;font-size:11pt}a{color:inherit}.wrap{max-width:none;padding:0}
#guide_top,.contents,.back{display:none}h1,h2,h3{break-after:avoid}pre,blockquote,li{break-inside:avoid}
}
</style></head><body><div class="wrap">
<nav id="guide_top" tabindex="-1" aria-label="Guide navigation"><a href="index.html">HomeFX downloads</a>''' + other_link + '''
<a href="https://github.com/susanto-dev/homefx/blob/main/docs/''' + guide + '''.md">Read on GitHub</a></nav>
''' + contents + '''
<main>''' + body + back + '''</main>
<footer>Original HomeFX documentation. <a href="LICENSE.txt">MIT licence</a>. No analytics, scripts, external fonts or account forms.</footer>
</div></body></html>'''
    if len(page.encode('utf-8')) > MAX_PAGE_BYTES:
        raise ValueError('Guide exceeds bounds')
    return page


def build(source, *, guide='install', video=None):
    """Read only the bounded regular guide file; source tree must be quiescent."""
    source = Path(source).absolute()
    if any(path.is_symlink() for path in (source,) + tuple(source.parents)):
        raise ValueError('Unsafe guide source')
    if not stat.S_ISREG(source.stat().st_mode):
        raise ValueError('Unsafe guide source')
    with source.open('rb') as stream:
        content = stream.read(MAX_SOURCE_BYTES + 1)
    if len(content) > MAX_SOURCE_BYTES:
        raise ValueError('Guide exceeds bounds')
    return render(content.decode('utf-8'), guide=guide, video=video)
