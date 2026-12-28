"""The PDF report comes out for every operation, whatever its texts hold or leave out and however big its graphs are.

The tests find the report sections in the plugin's folder and the texts in the objects themselves, so a new section or a
new field is covered without a change here.
"""
import glob
import importlib
import importlib.util
import inspect
import json
import os
import re
import shutil
import subprocess
import sys

from base64 import b64encode
from html.parser import HTMLParser
from io import BytesIO
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from aiohttp import web
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table

import plugins.debrief.app.debrief_gui as debrief_gui

from app.objects.c_ability import Ability
from app.objects.c_agent import Agent
from app.objects.c_operation import Operation
from app.objects.secondclass.c_executor import Executor
from app.objects.secondclass.c_link import Link
from app.utility.base_world import BaseWorld

ROOT = os.path.abspath(os.path.join(os.path.dirname(debrief_gui.__file__), '..', '..', '..'))
SECTION_DIR = os.path.join(ROOT, 'plugins', 'debrief', 'app', 'debrief-sections')

STAND_IN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stubs', 'app', 'objects')
MADE_ANEW, MISSING = '<made anew>', '<missing>'

# Counted on the day this test was written; lower one only with a reason
MIN_SECTIONS = 13
MIN_TEXTS = 44
MIN_GRAPH_SECTIONS = 5
MIN_COLUMNS = 44
MIN_GRAPHS = 5
MIN_GRAPH_TEXTS = 30
MIN_SHOWN_TEXTS = 29
MIN_LINE_CASES = 26
# Was 1370: build_topology no longer invents a C2 edge and a lateral edge for an
# operation that ran no step, so the 'chain are all gone' case draws two fewer lines.
MIN_LINES = 1368
MIN_LINES_DRAWN_ONCE = 1
MIN_STAND_INS = 6
MIN_VIEWS = 23
MIN_VIEWS_WITH_AGENTS = 10
MIN_LISTS_OF_STEPS = 2
MIN_PAGES = 1
MIN_WAYS_TO_HOLD_NOTHING = 7
NEVER_LEFT_OUT = {'source': 'Caldera takes no relationship without it'}
SECTIONS_WITHOUT_TABLE = {'main-summary': 'the cover', 'attackpath-graph': 'a picture that the web page sends'}

# Longer than a page in the widest column of any table
LONG = 'long text ' * 500
LONG_WORD = 'N' * 120
MARKUP = '</para><b>&<br/>'
# Width and height of the picture that the web page sends: few and many agents, in one network and in many
GRAPH_SIZES = [(76, 112), (274, 218), (274, 410), (274, 1400), (270, 4480), (790, 410), (2150, 225)]


def _encode(text):
    return b64encode(text.encode()).decode()


def _texts(obj):
    """Names of the attributes that hold a text, or nothing yet."""
    return [k for k, v in vars(obj).items() if not k.startswith('_') and (v is None or isinstance(v, str))]


@pytest.fixture
def pages(monkeypatch):
    """The pages of the reports built in a test: their size and the text drawn on them."""
    drawn = []
    show_page = Canvas.showPage

    def record(self):
        text = ''.join(re.findall(r'\((.*?)(?<!\\)\) Tj', '\n'.join(self._code)))
        drawn.append(SimpleNamespace(size=self._pagesize, text=text))
        show_page(self)

    monkeypatch.setattr(Canvas, 'showPage', record)
    return drawn


@pytest.fixture
def gui(monkeypatch, mock_services):
    monkeypatch.chdir(ROOT)
    with patch.object(debrief_gui.BaseWorld, 'get_config', return_value=None):
        gui = debrief_gui.DebriefGui(mock_services)
    gui._load_report_sections([SimpleNamespace(name='debrief')])
    return gui


@pytest.fixture
def operation(make_operation, make_fact):
    """Makes an operation of two steps: one filled in completely, one with what the classes give it."""
    def make():
        agent, ability = Agent(paw='pawone'), Ability(ability_id='one')
        for obj in (agent, ability):
            for name in _texts(obj):
                if name != 'paw':
                    setattr(obj, name, f'{name} of {type(obj).__name__}')
        ability.technique_id = 'T1082'
        link = Link(command=_encode('whoami'), paw=agent.paw, ability=ability, id='link-one')
        link.finish, link.output = '2026-01-01T08:00:00Z', True
        bare_link = Link(command=_encode('id'), paw='pawtwo', ability=Ability(ability_id='two'))
        facts = [make_fact(links=[link.id], collected_by=[agent.paw])]
        op = make_operation(agents=[agent, Agent(paw='pawtwo')], chain=[link, bare_link], facts=facts)
        op.facts = facts
        op.result = SimpleNamespace(stdout='root', stderr='a warning', exit_code='0')  # what the file of the first step holds
        return op
    return make


# Every kind of object the report reads, and where it stands in an operation
OBJECTS = {
    'operation': lambda o: o,
    'planner': lambda o: o.planner,
    'objective': lambda o: o.objective,
    'agent': lambda o: o.agents[0],
    'step': lambda o: o.chain[0],
    'ability': lambda o: o.chain[0].ability,
    'fact': lambda o: o.facts[0],
    'result': lambda o: o.result,
}
# The same kinds as their class makes them when nothing is given; the others are plain stand-ins without a class
BARE_OBJECTS = {'agent': lambda o: o.agents[1], 'step': lambda o: o.chain[1], 'ability': lambda o: o.chain[1].ability}


def _set(operation, kind, name, value):
    obj = OBJECTS[kind](operation)
    if name == 'paw':
        operation.agents[0].paw = operation.chain[0].paw = value
    elif name == 'command' and value:
        setattr(obj, name, _encode(value))
    else:
        setattr(obj, name, value)


async def _build(gui, operation, sections=None):
    sections = sections or [s['key'] for s in gui.report_section_names]
    gui.file_svc = SimpleNamespace(read_result_file=lambda _: _encode(json.dumps(vars(operation.result))))
    return await gui._build_pdf([operation], gui._get_runtime_agents([operation]), 'report', sections, None)


def _assert_pages_marked(pages):
    """Every page has its number, and every upright page after the first the title line."""
    assert pages
    for number, page in enumerate(pages, start=1):
        assert f'Page {number}' in page.text, f'page {number} has no page number'
        if number > 1 and page.size[0] < page.size[1]:
            assert 'OPERATIONS DEBRIEF' in page.text, f'page {number} has no title line'


def test_every_section_file_is_in_the_report(gui):
    files = [f for f in os.listdir(SECTION_DIR) if f.endswith('.py')]

    assert len(files) >= MIN_SECTIONS
    assert len(gui.report_section_modules) == len(files)


def _data_tables(flowables):
    """The tables that start with column names. The others are title bars."""
    for flowable in flowables:
        if isinstance(flowable, Table) and len(flowable._cellvalues[0]) > 1 and isinstance(flowable._cellvalues[0][0], str):
            yield flowable
        yield from _data_tables(getattr(flowable, '_content', []))


async def test_every_table_is_filled(gui, operation, monkeypatch):
    """A table that is missing, or has a column that is always empty, does not find what the operation holds."""
    op, story, failures, columns = operation(), [], [], 0
    op.agents[0].platform = 'windows'  # as in the ATT&CK data
    monkeypatch.setattr(debrief_gui.TemplateSwitchDoc, 'build', lambda doc, flowables, **_: story.extend(flowables))

    for section in [s['key'] for s in gui.report_section_names]:
        story.clear()
        await _build(gui, op, [section])
        tables = list(_data_tables(story))
        if bool(tables) == (section in SECTIONS_WITHOUT_TABLE):
            failures.append(f'{section}: {len(tables)} tables')
        for table in tables:
            for number, column in enumerate(zip(*table._cellvalues)):
                cells = [cell.getPlainText() if isinstance(cell, Paragraph) else cell for cell in column[table.repeatRows or 1:]]
                columns += 1
                if not any(cells):
                    failures.append(f'{section}: column {number + 1} is empty')

    assert failures == []
    assert columns >= MIN_COLUMNS


async def test_every_heading_fits_its_column(gui, operation, monkeypatch):
    """However long the texts below it are. A heading does not break, so in a column that is too narrow it runs over the next one."""
    story, failures, headings = [], set(), 0
    monkeypatch.setattr(debrief_gui.TemplateSwitchDoc, 'build', lambda doc, flowables, **_: story.extend(flowables))
    for kind, name in [(kind, name) for kind, find in OBJECTS.items() for name in _texts(find(operation()))]:
        changed = operation()
        changed.agents[0].platform = 'windows'  # as in the ATT&CK data
        _set(changed, kind, name, LONG_WORD)
        for section in [s['key'] for s in gui.report_section_names]:
            story.clear()
            await _build(gui, changed, [section])
            for table in _data_tables(story):
                table.wrap(*letter)
                for names, styles in zip(table._cellvalues[:table.repeatRows or 1], table._cellStyles):
                    room = []  # each heading, its style and its width. One without a text is a part of the one before it
                    for heading, style, width in zip(names, styles, table._colWidths):
                        if heading == '' and room:
                            room[-1][2] += width
                        elif isinstance(heading, str):
                            room.append([heading, style, width])
                    headings += len(room)
                    failures.update(f'{section}: {heading}, with a long {name} of the {kind}' for heading, style, width in room
                                    if style.leftPadding + stringWidth(heading, style.fontname, style.fontsize) > width)

    assert headings >= MIN_COLUMNS
    assert sorted(failures) == []


async def test_every_text_may_be_long_or_left_out(gui, operation, pages):
    failures, sample = {}, operation()
    texts = [(kind, name) for kind, find in OBJECTS.items() for name in _texts(find(sample))]

    for kind, name in texts:
        values = {'long': LONG, 'markup': MARKUP}
        if kind in BARE_OBJECTS:
            values['left out'] = getattr(BARE_OBJECTS[kind](sample), name, None)
        for label, value in values.items():
            changed = operation()
            _set(changed, kind, name, value)
            pages.clear()
            try:
                await _build(gui, changed)
                _assert_pages_marked(pages)
            except Exception as e:
                failures[f'{kind} {name}, {label}'] = repr(e)[:200]

    assert len(texts) >= MIN_TEXTS
    assert failures == {}


def _stand_ins():
    """Each class of tests/stubs/app/objects, with the class of core that it stands in for."""
    for file in glob.glob(os.path.join(STAND_IN_DIR, '**', 'c_*.py'), recursive=True):
        path = os.path.relpath(file, STAND_IN_DIR)[:-len('.py')].replace(os.sep, '.')
        spec = importlib.util.spec_from_file_location(path, file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        core = importlib.import_module(f'app.objects.{path}')
        yield from ((cls, getattr(core, name)) for name, cls in vars(module).items() if getattr(cls, '__module__', None) == path)


def _new_texts(cls, given):
    """The texts of a new object, with a mark in place of those that each object gets of its own, such as an id."""
    one, other = cls(**given), cls(**given)
    return {name: getattr(one, name) if getattr(one, name) == getattr(other, name) else MADE_ANEW for name in _texts(one)}


def test_stand_ins_hold_the_same_texts_as_core(needs_caldera):
    """Where core is missing, a class in tests/stubs must hold the texts that core's class holds, with the same values.

    What core works out from other fields has to be worked out there too: a test that fills in every text must not set it."""
    pairs, different = list(_stand_ins()), {}
    for stand_in, core in pairs:
        given = {name: name for name, parameter in inspect.signature(core).parameters.items()
                 if parameter.default is parameter.empty and parameter.kind is parameter.POSITIONAL_OR_KEYWORD}
        held, wanted = _new_texts(stand_in, given), _new_texts(core, given)
        for name in {*held, *wanted}:
            values = held.get(name, MISSING), wanted.get(name, MISSING)
            if values[0] != values[1]:
                different[f'{core.__name__}.{name}'] = values

    assert len(pairs) >= MIN_STAND_INS
    assert different == {}, 'first the value in tests/stubs, then the value in core'


async def test_every_graph_is_built_when_a_text_is_left_out(gui, operation):
    """Each graph for the page is built, with a text as the picture of each node, whatever a step or an agent leaves out."""
    service, failures = gui.debrief_svc, {}
    builders = [name for name in dir(service) if name.startswith('build_') and name.endswith('_d3')]
    texts = [(kind, name) for kind in BARE_OBJECTS for name in _texts(OBJECTS[kind](operation())) if name != 'paw']

    for kind, name in texts:
        changed = operation()
        changed.agents[1].origin_link_id = changed.chain[0].id  # the first step started the second agent
        _set(changed, kind, name, getattr(BARE_OBJECTS[kind](changed), name))
        service.data_svc.locate.return_value = [changed]
        operations = {link.id: changed for link in changed.chain}
        service.app_svc.find_op_with_link.side_effect = operations.get
        for builder in builders:
            try:
                nodes = (await getattr(service, builder)([changed.id]))['nodes']
                bad = [node for node in nodes if not isinstance(node['img'], str)]
            except Exception as e:
                bad = repr(e)
            if bad:
                failures[f'{builder}: {kind} {name}'] = str(bad)[:200]

    assert len(builders) >= MIN_GRAPHS
    assert len(texts) >= MIN_GRAPH_TEXTS
    assert failures == {}


async def test_fact_with_nothing_but_its_trait(needs_caldera, gui, operation, pages):
    """Each graph and the report come out for a fact as Caldera makes it when nothing else is given, whatever it leaves empty."""
    from app.objects.secondclass.c_fact import Fact

    op, service = operation(), gui.debrief_svc
    op.facts[:] = [Fact(trait='host.user.name')]
    assert op.facts[0].origin_type is None
    op.source.facts = list(op.facts)
    service.data_svc.locate.return_value = [op]
    builders = [name for name in dir(service) if name.startswith('build_') and name.endswith('_d3')]
    graphs = {name: await getattr(service, name)([op.id]) for name in builders}
    assert len(graphs) >= MIN_GRAPHS
    assert [node['name'] for node in graphs['build_fact_d3']['nodes'] if node['type'] == 'fact'] == ['host.user.name']
    await _build(gui, op)
    _assert_pages_marked(pages)


# Stands in for the browser and d3: draws each graph with the script of the page, holds the mouse over each node, and prints
# everything that the script then writes into the page
DRAW = """
const [script, graphs] = process.argv.slice(1).map((file) => require('fs').readFileSync(file, 'utf8'));
const element = () => ({ children: [{ setAttribute() {} }], classList: { add() {} }, style: {}, innerHTML: '', outerHTML: '',
  getAttribute: () => '0', setAttribute() {}, cloneNode: element });
global.document = { getElementById: element };
global.CSS = { escape: (text) => text };
global.fetch = () => new Promise(() => {});
global.d3 = { drag: () => selection([]) };
let written = [];
const calls = {
  data: (_, data) => selection(data),
  html: (data, value) => { written.push(...data.map((d) => String(typeof value === 'function' ? value.call(element(), d) : value))); return selection(data); },
  on: (data, event, run) => { if (event !== 'mouseout') data.forEach((d, i) => run(d, i)); return selection(data); },
};
const selection = (data) => new Proxy({}, { get: (_, name) => (...given) => calls[name] ? calls[name](data, ...given) : selection(data) });
require('vm').runInThisContext(script);
console.log(JSON.stringify(JSON.parse(graphs).map((graph) => {
  written = [];
  writeGraph({ ...graph, svg: selection([{}]), tooltip: selection([{}]), simulation: selection([{}]) });
  return written;
})));
"""


class _PageCode(HTMLParser):
    """The names of the elements in a piece of the page, and the text that a reader sees."""
    def __init__(self, code):
        super().__init__()
        self.elements, self.text = set(), ''
        self.feed(code)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.add(tag)

    def handle_data(self, data):
        self.text += data


@pytest.mark.skipif(not shutil.which('node'), reason='needs node')
@pytest.mark.parametrize('value', ['<mark id="a">', '&lt;mark id=&quot;a&quot;&gt;', "&amp;lt;mark id='a'&amp;gt;"])
async def test_every_graph_shows_every_text_as_it_is(gui, operation, tmp_path, value):
    """A reader sees each text the way that a user, an agent or a fact gave it, whatever signs are in it."""
    service, graphs, failures = gui.debrief_svc, {}, {}
    builders = [name for name in dir(service) if name.startswith('build_') and name.endswith('_d3')]
    texts = [(kind, name) for kind, find in OBJECTS.items() for name in _texts(find(operation()))]
    for kind, name in texts:
        changed = operation()
        _set(changed, kind, name, value)
        service.data_svc.locate.return_value = [changed]
        for builder in builders:
            graph = json.dumps(await getattr(service, builder)([changed.id]), default=str)
            if json.dumps(value) in graph:
                graphs[f'{builder}: {kind} {name}'] = json.loads(graph)

    (tmp_path / 'graphs').write_text(json.dumps(list(graphs.values())))
    done = subprocess.run(['node', '-e', DRAW, os.path.join(ROOT, 'plugins', 'debrief', 'static', 'js', 'graph.js'), str(tmp_path / 'graphs')],
                          capture_output=True, text=True, timeout=60)
    assert done.stderr == ''
    shown = 0
    for way, written in zip(graphs, json.loads(done.stdout), strict=True):
        pieces = [_PageCode(code) for code in written]
        shown += any(value in piece.text for piece in pieces)
        elements = set().union(*(piece.elements for piece in pieces)) - {'br'}
        if elements or not pieces:
            failures[way] = elements or 'nothing was drawn'

    assert failures == {}
    assert shown >= MIN_SHOWN_TEXTS


@pytest.fixture
def linked_operation(operation, make_fact):
    """Makes an operation in which everything that can name something else does: a step its agent, the second agent the step
    that started it, and a relationship its two facts."""
    def make(operation_id):
        op = operation()
        op.id = operation_id
        op.chain[1].id = 'link-two'
        op.agents[1].origin_link_id = op.chain[0].id
        op.facts.append(make_fact(trait='host.user.password', unique='fact2', links=[op.chain[1].id]))
        op.source.facts = op.facts[:1]
        op.relationships = [SimpleNamespace(source=one, edge='has', target=other) for one, other in (op.facts, op.facts[::-1])]
        op.all_relationships = AsyncMock(return_value=op.relationships)
        return op
    return make


def _lists(operation):
    return [name for name, value in vars(operation).items() if isinstance(value, list) and value]


def _may_be_missing(operation):
    """What the operation holds here, and a new operation of Caldera does not have yet, such as its fact source."""
    return [name for name, value in vars(Operation(name='new')).items() if value is None and getattr(operation, name, None)]


def _ways_to_hold_nothing(operation):
    """By name: a change that empties a list of the operation, or takes away what an operation may be without."""
    ways = {f'{name} are all gone': (lambda op, name=name: getattr(op, name).clear()) for name in _lists(operation)}
    ways.update({f'{name} is None': (lambda op, name=name: setattr(op, name, None)) for name in _may_be_missing(operation)})
    return ways


def _ways_to_lose_something(operation):
    """By name: each way to hold nothing, and each change that takes one object out of a list or leaves out what an object
    says of another."""
    def take_out(name, number):
        return lambda op: getattr(op, name).pop(number)

    def leave_out(name, number, field, value):
        return lambda op: setattr(getattr(op, name)[number], field, value)

    objects = [(name, number, obj) for name in _lists(operation) for number, obj in enumerate(getattr(operation, name))]
    ids = [agent.paw for agent in operation.agents] + [link.id for link in operation.chain]
    ways = _ways_to_hold_nothing(operation)
    for name, number, obj in objects:
        ways[f'{name} {number} is gone'] = take_out(name, number)
        for field, value in vars(obj).items():
            names_object = any(value is other for _, _, other in objects)
            if (names_object or isinstance(value, str) and value in ids) and field not in NEVER_LEFT_OUT:
                ways[f'{name} {number} without {field}'] = leave_out(name, number, field, None if names_object else '')
    return ways


async def test_every_line_of_a_graph_joins_two_nodes_of_it(gui, linked_operation):
    """The page draws nothing at all of a graph that has a line without a node at one end. So whatever an operation has lost,
    each graph is built, and both ends of each line are among its nodes. Another operation, that lost nothing, is shown too."""
    service, failures, lines = gui.debrief_svc, {}, 0
    builders = [name for name in dir(service) if name.startswith('build_')]
    ways = {'nothing is gone': lambda op: None, **_ways_to_lose_something(linked_operation('sample'))}
    operations = {}
    service.data_svc.locate = AsyncMock(side_effect=lambda _, match: [operations[match['id']]])

    for way, lose in ways.items():
        operations.update({name: linked_operation(name) for name in ('whole', 'changed')})
        lose(operations['changed'])
        for shown in (['changed'], ['whole', 'changed']):
            steps = {link.id: operations[name] for name in shown for link in operations[name].chain}
            service.app_svc.find_op_with_link.side_effect = steps.get
            for builder in builders:
                try:
                    graph = await getattr(service, builder)(shown)
                    nodes = set(graph['hosts']) if 'hosts' in graph else {node['id'] for node in graph['nodes']}
                    ends = [(line['source'], line['target']) for line in graph.get('links', graph.get('edges'))]
                    bad = [line for line in ends if not nodes.issuperset(line)]
                    lines += len(ends)
                except Exception as e:
                    bad = repr(e)
                if bad:
                    failures[f'{builder}: {way}, {len(shown)} shown'] = str(bad)[:200]

    assert len(builders) > MIN_GRAPHS
    assert len(ways) >= MIN_LINE_CASES
    assert lines >= MIN_LINES
    assert failures == {}


async def test_every_graph_draws_a_line_once(gui, linked_operation):
    """An operation can hold the same relationship twice, for example when a user adds one that a step found."""
    service, twice, lines = gui.debrief_svc, {}, 0
    builders = [name for name in dir(service) if name.startswith('build_') and name.endswith('_d3')]
    operation = linked_operation('doubled')
    operation.relationships *= 2
    service.data_svc.locate.return_value = [operation]
    service.app_svc.find_op_with_link.side_effect = {link.id: operation for link in operation.chain}.get
    for builder in builders:
        links = (await getattr(service, builder)([operation.id]))['links']
        lines += len(links)
        twice[builder] = [link for number, link in enumerate(links) if link in links[:number]]

    assert len(builders) >= MIN_GRAPHS
    assert lines >= MIN_LINES_DRAWN_ONCE
    assert not any(twice.values()), twice


@pytest.fixture
def views(gui, pages, monkeypatch):
    """Builds everything that shows an operation, each graph, each section of the report and each answer of the plugin,
    and returns the texts by name. The answer that holds the report is the text of its pages."""
    answers = [name for name in vars(type(gui)) if not name.startswith('_') and callable(getattr(gui, name))]
    monkeypatch.setattr(gui, '_save_svgs', lambda _: None)
    monkeypatch.setattr(gui, '_clean_downloads', lambda: None)
    monkeypatch.setattr(gui, '_save_uploaded_image', lambda *_: None)

    async def build(operation):
        service, shown = gui.debrief_svc, {}
        sections = [s['key'] for s in gui.report_section_names]
        request = SimpleNamespace(
            post=AsyncMock(return_value={'header-logo': web.FileField('header-logo', 'logo.png', BytesIO(), 'image/png', {})}),
            rel_url=SimpleNamespace(query=dict(operations=operation.id, type='steps')),
            json=AsyncMock(return_value={'operations': [operation.id], 'graphs': {}, 'report-sections': sections}))
        held = dict(operations=[operation], plugins=[SimpleNamespace(name='debrief')])
        service.data_svc.locate = AsyncMock(side_effect=lambda kind, match=None: held.get(kind, []))
        service.app_svc.find_op_with_link.return_value = operation
        for name in [name for name in dir(service) if name.startswith('build_')]:
            shown[name] = json.dumps(await getattr(service, name)([operation.id]), default=str)
        for section in sections:
            pages.clear()
            await _build(gui, operation, [section])
            shown[section] = ''.join(page.text for page in pages)
        for name in answers:
            pages.clear()
            answer = await getattr(gui, name)(request)
            assert answer.status == 200, name
            shown[f'answer of {name}'] = ''.join(page.text for page in pages) or answer.text
        return {name: re.sub(r'\d{4}-\d\d-\d\d[T_][\d:-]+Z?', '', text) for name, text in shown.items()}
    return build


@pytest.fixture
def two_agents(operation):
    """An operation of two agents that both ran a step. The first one started the second."""
    op = operation()
    op.access = BaseWorld.Access.RED
    op.agents = [Agent(paw=f'{name}paw', host=f'{name}host', platform=platform, username=f'{name}user', privilege='Elevated')
                 for name, platform in (('first', 'windows'), ('second', 'linux'))]
    op.agents[1].origin_link_id = op.chain[0].id
    op.chain[1].ability.technique_id = op.chain[0].ability.technique_id
    for agent, link in zip(op.agents, op.chain):
        link.paw, link.host, link.executor = agent.paw, agent.host, Executor(name='sh', platform=agent.platform)
    op.facts[0].collected_by = [op.agents[0].paw]
    op.report = AsyncMock(return_value={})  # Caldera writes it
    return op


def _found(shown, texts):
    """Which of the texts each view shows."""
    return {name: [text for text in texts if text in found.lower()] for name, found in shown.items()}


@pytest.mark.parametrize('gone', [[0], [1], [0, 1]], ids=['first', 'second', 'both'])
async def test_every_view_shows_an_agent_that_is_not_in_the_list_any_more(views, two_agents, gone):
    """Caldera takes a deleted agent out of the list of a running operation, but its steps stay. Each graph and each section
    shows it as before if the operation remembers it, and otherwise with what the step tells: its paw, host and platform."""
    lost = [two_agents.agents[number] for number in gone]
    stay = [agent for agent in two_agents.agents if agent not in lost]
    told = [text for agent in lost for text in (agent.paw, agent.host, agent.platform)]
    two_agents.agents = stay + lost
    listed = await views(two_agents)

    two_agents.agents, two_agents.agents_used = stay, {agent.paw: agent for agent in lost}
    for agent in lost:
        agent.belongs_to_other_team = lambda access: False
    remembered = await views(two_agents)
    for agent in lost:
        agent.belongs_to_other_team = lambda access: access == two_agents.access
    other_team = await views(two_agents)
    del two_agents.agents_used
    unknown = await views(two_agents)

    assert len(listed) >= MIN_VIEWS
    assert sum(map(bool, _found(listed, told).values())) >= MIN_VIEWS_WITH_AGENTS
    assert remembered == listed
    assert _found(unknown, told) == _found(listed, told)
    assert not any(agent.username in text for agent in lost for text in unknown.values())
    assert other_team == unknown


async def test_every_view_is_built_when_an_operation_holds_nothing(views, two_agents):
    """Each view is built when a list of the operation is empty, or when it has no fact source, planner or objective. As long as
    the lists are filled, each view also shows the agents as before."""
    told = [text for agent in two_agents.agents for text in (agent.paw, agent.host)]
    whole, ways, failures = _found(await views(two_agents), told), _ways_to_hold_nothing(two_agents), {}
    held, lists = dict(vars(two_agents)), {name: list(getattr(two_agents, name)) for name in _lists(two_agents)}

    for way, lose in ways.items():
        lose(two_agents)
        try:
            shown = _found(await views(two_agents), told)
            bad = [view for view in whole if shown[view] != whole[view]] if set(lists) <= set(_lists(two_agents)) else []
        except Exception as e:
            bad = repr(e)
        if bad:
            failures[way] = str(bad)[:200]
        vars(two_agents).update(held)
        for name, items in lists.items():
            held[name][:] = items

    assert len(ways) >= MIN_WAYS_TO_HOLD_NOTHING
    assert failures == {}


async def test_operation_of_caldera_remembers_an_agent(needs_caldera, two_agents, views):
    """The operation class of Caldera keeps the agents of its steps under the name that the plugin reads."""
    first, second = two_agents.agents
    remembering = Operation(name='remembering', agents=[first, second], access=two_agents.access)
    for link in two_agents.chain:
        remembering.add_link(link)
    two_agents.agents, two_agents.agents_used = [second], remembering.agents_used

    assert first.username in (await views(two_agents))['agents']
    first.access = BaseWorld.Access.BLUE
    assert first.username not in (await views(two_agents))['agents']


async def test_every_view_is_built_wherever_the_step_is_that_started_an_agent(needs_caldera, two_agents, views):
    """An agent tells itself which step started it. Caldera finds the operation of that step also when the step stands in another
    list than the chain, for example as a suggestion. Each view then shows the agents as without such a step."""
    def holds_step(name):
        operation = Operation(name='holds a step')
        setattr(operation, name, [two_agents.chain[0]])
        return operation.has_link(two_agents.chain[0].id)

    first, second = two_agents.agents
    second.origin_link_id = ''
    told = [text for agent in (first, second) for text in (agent.paw, agent.host)]
    without = _found(await views(two_agents), told)
    lists = [name for name, value in vars(Operation(name='empty')).items() if isinstance(value, list) and holds_step(name)]

    assert len(lists) >= MIN_LISTS_OF_STEPS
    for name in lists:
        step = Link(id=f'step in {name}', paw=first.paw, host=first.host, ability=two_agents.chain[0].ability,
                    executor=two_agents.chain[0].executor)
        setattr(two_agents, name, [*getattr(two_agents, name, []), step])
        second.origin_link_id = step.id
        assert _found(await views(two_agents), told) == without, name


# Stands in for the browser: loads an operation as the page does, with the given answer, and prints what the page keeps
LOAD_OPERATION = """
const [script, answer] = process.argv.slice(1).map((file) => require('fs').readFileSync(file, 'utf8'));
global.toast = (text) => { throw new Error(text); };
const page = new Function(script)();
Object.assign(page, { selectedOperationId: 'operation',
  $api: { post: async () => ({ data: JSON.parse(answer) }), get: () => new Promise(() => {}) } });
page.loadOperation();
setTimeout(() => console.log(JSON.stringify({ agents: page.agents, steps: page.steps,
  icons: page.steps.map((step) => page.replayPlatformIcon?.(step)) })), 50);
"""


def _pages_that_load_an_operation():
    """The script of each page that asks for the report, as the body of a function that returns the page."""
    for path in (os.path.join(folder, name) for folder, _, names in os.walk(os.path.join(ROOT, 'plugins', 'debrief')) for name in names):
        if os.path.splitext(path)[1] != '.vue':
            continue
        with open(path, encoding='utf-8') as f:
            scripts = [script for script in re.findall(r'<script>(.*?)</script>', f.read(), re.DOTALL) if '/api/v2/plugins/debrief/report' in script]
        for script in scripts:
            script = re.sub(r'^import .*$', '', script, flags=re.MULTILINE)
            yield path, script.replace('export default', 'const page =') + '\nreturn { ...page.data(), ...page.methods };'


@pytest.mark.skipif(not shutil.which('node'), reason='needs node')
async def test_every_page_lists_the_agent_of_each_step(gui, two_agents, tmp_path):
    """Also of an agent that is not in the list of the operation any more. The script of the page runs with the real answer."""
    gone, stays = two_agents.agents
    two_agents.agents = [stays]
    two_agents.display = dict(two_agents.display, host_group=[stays.display], chain=[dict(paw=link.paw) for link in two_agents.chain])
    gui.data_svc.locate.return_value = [two_agents]
    answer = await gui.report(SimpleNamespace(json=AsyncMock(return_value=dict(operations=[two_agents.id]))))
    (tmp_path / 'answer').write_text(answer.text)
    pages_found = list(_pages_that_load_an_operation())

    assert len(pages_found) >= MIN_PAGES
    for path, script in pages_found:
        (tmp_path / 'script').write_text(script)
        done = subprocess.run(['node', '-e', LOAD_OPERATION, str(tmp_path / 'script'), str(tmp_path / 'answer')],
                              capture_output=True, text=True, timeout=60)
        assert done.stderr == '', path
        page = json.loads(done.stdout)
        listed = {agent['paw']: (agent['host'], agent['platform']) for agent in page['agents']}
        assert [step['paw'] for step in page['steps']] == [gone.paw, stays.paw], path
        assert listed == {agent.paw: (agent.host, agent.platform) for agent in (gone, stays)}, path
        assert page['icons'] in ([None, None], ['fab fa-windows', 'fab fa-linux']), path


async def test_a_long_command_is_printed_in_full(gui, operation, pages):
    op = operation()
    _set(op, 'step', 'command', '~' * 5000)

    await _build(gui, op, ['steps-table'])

    assert ''.join(page.text for page in pages).count('~') == 5000


async def test_an_endless_text_of_an_agent_is_cut(gui, operation, pages):
    op = operation()
    for name in _texts(op.agents[0]):
        _set(op, 'agent', name, 'x' * 20000)
    op.facts[0].collected_by = [op.agents[0].paw]

    await _build(gui, op)

    assert 0 < len(pages) < 100
    assert 'Text exceeds table cell character limit' in ''.join(page.text for page in pages)


async def test_a_row_that_fits_on_a_page_is_not_cut(gui, operation, pages):
    op = operation()
    _set(op, 'step', 'command', '~' * 500)
    op.chain = op.chain * 20

    await _build(gui, op, ['steps-table'])

    assert len(pages) > 2
    assert [page.text.count('~') % 500 for page in pages] == [0] * len(pages)
    assert max(page.text.count('TimeStatusAgent') for page in pages) == 1


async def test_every_page_is_marked_when_there_are_many_steps(gui, operation, pages):
    op = operation()
    op.chain = op.chain * 60

    await _build(gui, op)

    assert len(pages) > 5
    _assert_pages_marked(pages)


@pytest.fixture
def drawn_graphs(monkeypatch):
    """Without svglib, draw a picture of the same size in its place."""
    try:
        import svglib.svglib  # noqa: F401
    except ImportError:
        def svg2rlg(path):
            with open(path) as f:
                width, height = re.search(r'viewBox="0 0 (\d+) (\d+)"', f.read()).groups()
            return Drawing(int(width), int(height), String(5, 5, 'PICTURE'))

        stand_in = ModuleType('svglib.svglib')
        stand_in.svg2rlg = svg2rlg
        monkeypatch.setitem(sys.modules, 'svglib', ModuleType('svglib'))
        monkeypatch.setitem(sys.modules, 'svglib.svglib', stand_in)


@pytest.mark.parametrize('width,height', GRAPH_SIZES)
async def test_every_graph_is_drawn_at_any_size(width, height, gui, operation, pages, drawn_graphs, tmp_path):
    sections = [key for key in gui.report_section_modules if key.endswith('-graph')]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">'
           f'<rect width="{width}" height="{height}" fill="#eee"/><text x="5" y="15">PICTURE</text></svg>')

    assert len(sections) >= MIN_GRAPH_SECTIONS
    for section in sections:
        path = tmp_path / f'{section}.svg'
        path.write_text(svg)
        pages.clear()
        flowables = await gui.report_section_modules[section].generate_section_elements(
            getSampleStyleSheet(), graph_files={section[:-len('-graph')]: str(path)})
        debrief_gui.SimpleDocTemplate(BytesIO(), pagesize=letter, leftMargin=debrief_gui.LEFT_MARGIN,
                                      rightMargin=debrief_gui.RIGHT_MARGIN, topMargin=debrief_gui.TOP_MARGIN,
                                      bottomMargin=debrief_gui.BOTTOM_MARGIN).build(flowables)

        assert ''.join(page.text for page in pages).count('PICTURE') == 1, section
