"""How much room the parts of a page take when a text of a user, an agent or a fact is long. Reads the pages and their style sheets, so that a new
part is checked as well. It measures nothing: that needs a browser."""
import re
from pathlib import Path

import pytest

PAGES = sorted((Path(__file__).resolve().parents[1] / 'gui' / 'views').glob('*.vue'))
# A line of pug: a tag with its classes, its attributes, also when they stand on several lines, and its text. Or only more text, after "| ".
LINE = re.compile(r'^( *)(?:(?=[\w.#])((?:[a-z][\w-]*)?(?:[.#][\w-]+)*)(?:\(((?:[^()"]|"[^"]*")*)\))?|\|)(.*)$', re.MULTILINE)
# Texts of the page itself, or numbers
OWN_TEXTS = ('{{ name }}', 'Step {{ Math.max(', 'Steps ({{ topoHostSteps.length }})', '{{ `Standard ')

each_page = pytest.mark.parametrize('page', PAGES, ids=lambda page: page.name)


def _read(page):
    """Each part of the page with a text or not: its names, such as {'select', '.is-small'}, those of what is around it, the outermost first, and
    its own text."""
    around, template = [], page.read_text(encoding='utf-8').partition('<template')[2]
    for before, name, _, text in LINE.findall(template.partition('>\n')[2].partition('</template>')[0]):
        around = [part for part in around if part[0] < len(before)]
        if name:
            around.append((len(before), {name if name[0] in '.#' else name for name in re.findall(r'[.#]?[\w-]+', name)}))
        yield [names for _, names in around], text.strip()


def _rules(page):
    """The rules of the page in their order: a selector as a list of its steps, and what it sets. Without those for a state, such as :hover."""
    sheet = re.sub(r'/\*.*?\*/', '', ''.join(re.findall(r'<style[^>]*>(.*?)</style>', page.read_text(encoding='utf-8'), re.DOTALL)), flags=re.DOTALL)
    for selectors, body in re.findall(r'([^{}]+){([^{}]*)}', sheet):
        for selector in selectors.split(','):
            if ':' not in selector and '@' not in selector:
                yield re.sub(r'\s*>\s*', ' >', selector.strip()).split(), dict(re.findall(r'([\w-]+):\s*([^;]+);', body))


def _fits(steps, parts):
    """Whether a selector means the last of these parts, of which each is around the next one."""
    *before, last = steps
    if not parts or not set(re.findall(r'[.#]?[\w-]+', last)) <= parts[-1]:
        return False
    if not before:
        return True
    return any(_fits(before, parts[:end]) for end in range(len(parts) - 1, 0 if not last.startswith('>') else len(parts) - 2, -1))


def _find(rules, parts, name):
    """The value that the last rule for this part gives, or None."""
    return next((sets[name] for steps, sets in reversed(rules) if name in sets and _fits(steps, parts)), None)


@each_page
def test_a_choice_keeps_the_width_that_magma_gives_it(page):
    """A closed list is as wide as its longest name. Magma has a limit for all of them, and a rule of the page would take its place."""
    rules = list(_rules(page))
    choices = [parts for parts, _ in _read(page) if '.select' in parts[-1]]
    assert len(choices) >= 3
    assert [parts[-1] for parts in choices for name in ('width', 'max-width') if _find(rules, parts, name)] == []


@each_page
def test_a_long_word_breaks(page):
    """Else it pushes the page sideways, or its end is cut off. In a list to choose from and on the map the browser or the script takes care of it."""
    rules, stiff, texts = list(_rules(page)), [], 0
    for parts, text in _read(page):
        if '{{' not in text or text.startswith(OWN_TEXTS) or {'option', 'text'} & parts[-1]:
            continue
        texts += 1
        wrap = next(filter(None, (_find(rules, parts[:end], 'overflow-wrap') for end in range(len(parts), 0, -1))), None)
        if wrap not in ('anywhere', 'break-word'):
            stiff.append(text)
    assert texts >= 40
    assert stiff == []


@pytest.mark.parametrize('selector, is_meant', [
    ('.a .d', True), ('.a > .b', False), ('.c > .d', True), ('.c > *', True), ('.a > .d', False), ('p.d', True), ('span.d', False), ('.d .c', False), ('#x .c .d', True),
])
def test_what_a_selector_means_is_known(tmp_path, selector, is_meant):
    page = tmp_path / 'page.vue'
    page.write_text(f'<style>\n{selector}, .other:hover {{\n    width: 1rem;\n}}\n</style>\n<template lang="pug">\n#x.a\n  .b\n  .c(title="{{ }}"\n    lang="en")\n    p.d Text\n'
                    '</template>\n', encoding='utf-8')
    (parts, text), = [entry for entry in _read(page) if entry[1]]
    assert (parts, text) == ([{'#x', '.a'}, {'.c'}, {'p', '.d'}], 'Text')
    assert bool(_find(list(_rules(page)), parts, 'width')) == is_meant
