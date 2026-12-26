"""An answer of the plugin depends on what the server holds now, and not on what somebody has asked before.

A program can ask for anything right after a start or a reload, before a page was opened. And at any time another plugin with
sections for the report can be turned on, turned off or reloaded, an operation can get another name, and somebody can upload a
logo. The tests find the addresses in the router and the kinds of graphs in the service, so a new one is covered without a
change here.
"""
import copy
import importlib
import json
import os
import re
import sys

from base64 import b64encode
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiohttp
import aiohttp_jinja2
import jinja2
import pytest

from aiohttp import web
from reportlab import rl_config

import plugins.debrief.hook

from app.objects.c_ability import Ability
from app.objects.c_agent import Agent
from app.objects.c_operation import Operation
from app.objects.secondclass.c_executor import Executor
from app.objects.secondclass.c_link import Link
from app.utility.base_world import BaseWorld

PLUGIN = Path(__file__).resolve().parent.parent
PDF, SECTIONS = '/plugin/debrief/pdf', '/plugin/debrief/sections'
LOGO = 'logo.png'
# An address that takes a form in place of JSON
FORMS = {'/plugin/debrief/logo': lambda: {'header-logo': (PLUGIN / 'static' / 'img' / 'caldera.png').read_bytes()}}
TIME = re.compile(r'\d{4}[-_]\d\d[-_]\d\d([T_ ][\d:-]+Z?)?')
# The least that the plugin takes for the ATT&CK data; the file that comes with it needs seconds for each start
ATTACK = {'objects': [{'type': 'x-mitre-detection-strategy', 'id': 'one', 'name': 'one'}, {'type': 'x-mitre-analytic', 'id': 'two', 'name': 'two'}]}
SECTION = """
from reportlab.platypus import Paragraph


class DebriefReportSection:
    id, display_name = 'other', '{0}'

    async def generate_section_elements(self, styles, **kwargs):
        return [Paragraph('{0}', styles['Normal'])]
"""
# What the section of the other plugin says, at first and after a change of its file
TEXT, CHANGED = 'What we noted', 'Something else'
# The name of the operation and of a logo, at first and after somebody changed the operation and uploaded another logo
NAME, NEW_NAME, NEW_LOGO = 'Exercise', 'Renamed', 'another.png'

# Sections that make no difference to the report of this test
ADD_NOTHING = {'main-summary': 'the cover, in every report', 'attackpath-graph': 'a picture that the web page sends'}
# Counted on the day this test was written; lower one only with a reason
MIN_ADDRESSES = 9
MIN_REQUESTS = 16
MIN_WITH_SECTIONS = 4  # the page, the list of sections, and the report with and without a logo
MIN_WITH_NAME = 8  # the report with and without a logo, its data and four kinds of graphs
MIN_WITH_LOGO = 1  # the list of logos
MIN_SECTIONS = 9


def _forget(*names):
    """Forget the imported code of these plugins, as a start and a reload do. Returns what was forgotten."""
    package = re.compile(r'plugins\.(%s)(\.|$)' % '|'.join(names))
    importlib.invalidate_caches()
    return {name: sys.modules.pop(name) for name in list(sys.modules) if package.match(name)}


@pytest.fixture
def folder(needs_caldera, tmp_path, monkeypatch):
    """A folder of Caldera with two plugins: this one, with folders of its own for what it writes, and one that has a section for the report."""
    debrief, sections = tmp_path / 'plugins' / 'debrief', tmp_path / 'plugins' / 'notes' / 'app' / 'debrief-sections'
    for new in (debrief / 'downloads', debrief / 'uploads' / 'header-logos', sections):
        new.mkdir(parents=True)
    for path in PLUGIN.iterdir():
        if not (debrief / path.name).exists():
            (debrief / path.name).symlink_to(path)
    (debrief / 'uploads' / 'header-logos' / LOGO).write_bytes(FORMS['/plugin/debrief/logo']()['header-logo'])
    (sections / 'notes.py').write_text(SECTION.format(TEXT))
    (tmp_path / 'attack.json').write_text(json.dumps(ATTACK))
    monkeypatch.setenv('ATTACK_V18_CACHE', str(tmp_path / 'attack.json'))
    monkeypatch.setattr(sys, 'path', [*sys.path, str(tmp_path)])
    monkeypatch.setattr(sys, 'dont_write_bytecode', True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(plugins, 'debrief', plugins.debrief)  # puts the package of the other tests back at the end
    before = _forget('debrief', 'notes')
    yield tmp_path
    _forget('debrief', 'notes')
    vars(plugins).pop('notes', None)
    sys.modules.update(before)


@pytest.fixture
def server(folder, monkeypatch, aiohttp_client):
    """Starts Caldera's web server with this plugin and one operation, and with the other plugin on or off."""
    from app.objects.c_plugin import Plugin  # not in tests/stubs, and the tests of this file need Caldera

    for name, value in dict(invariant=1, pageCompression=0).items():  # so that the same report is the same text
        monkeypatch.setattr(rl_config, name, value)
    agent = Agent(paw='pawone', host='hostone', platform='linux')
    operation = Operation(id='one', name=NAME, agents=[agent], access=BaseWorld.Access.RED)
    link = Link(id='link-one', command=b64encode(b'whoami').decode(), paw=agent.paw, host=agent.host, status=0,
                ability=Ability(ability_id='one', name='Owner', tactic='discovery', technique_id='T1033', technique_name='Owner'),
                executor=Executor(name='sh', platform='linux'))
    link.finish, link.output = '2026-01-01T08:00:00Z', True
    operation.chain.append(link)
    operation.start = agent.created = agent.last_seen = datetime(2026, 1, 1, tzinfo=timezone.utc)
    operation.finish = link.finish  # else an answer holds the minutes since the start
    operation.report = AsyncMock(return_value={})  # Caldera writes it
    operation.all_facts = operation.all_relationships = AsyncMock(return_value=[])

    async def start(other_on):
        this, other = (Plugin(name=name) for name in ('debrief', 'notes'))
        this.enabled, other.enabled = True, other_on
        held = dict(plugins=[this, other], operations=[operation])

        async def locate(kind, match=None):
            return [thing for thing in held.get(kind, []) if thing.match({k: v for k, v in (match or {}).items() if k != 'access'})]
        app = web.Application()
        aiohttp_jinja2.setup(app, loader=jinja2.FileSystemLoader(folder / 'plugins' / 'debrief' / 'templates'))
        _forget('debrief', 'notes')
        await importlib.import_module('plugins.debrief.hook').enable(dict(
            data_svc=SimpleNamespace(locate=locate), knowledge_svc=AsyncMock(get_facts=AsyncMock(return_value=[])),
            app_svc=SimpleNamespace(application=app, find_op_with_link=AsyncMock(return_value=operation)),
            auth_svc=AsyncMock(get_permissions=AsyncMock(return_value=[BaseWorld.Access.RED])),
            file_svc=SimpleNamespace(read_result_file=lambda _: b64encode(json.dumps(dict(stdout='somebody', stderr='', exit_code='0')).encode()))))
        return SimpleNamespace(client=await aiohttp_client(app), other=other, held=held)
    return start


def _requests(server, sections):
    """Every way to ask the plugin something: each of its addresses, for each kind of graph if it takes one, and with and without a logo if
    it takes a body."""
    kinds = [name[len('build_'):-len('_d3')] for name in dir(sys.modules['plugins.debrief.app.debrief_svc'].DebriefService)
             if name.startswith('build_') and name.endswith('_d3')]
    for route in server.client.app.router.routes():
        path = route.resource.canonical
        if path.startswith('/plugin/debrief/') and route.method != 'HEAD':
            method = 'GET' if route.method == '*' else route.method
            for kind in kinds if path.endswith('/graph') else ['', LOGO] if method != 'GET' and path not in FORMS else ['']:
                body = {} if method == 'GET' else dict(data=FORMS[path]) if path in FORMS else dict(
                    json={'operations': ['one'], 'graphs': {}, 'report-sections': sections, 'header-logo': kind})
                yield (method, path, kind), dict(body, params=dict(operations='one', type=kind))


async def _ask(server, request, filename=LOGO):
    (method, path, _), options = request
    data = options.get('data')
    if data:
        form = aiohttp.FormData()
        for name, content in data().items():
            form.add_field(name, content, filename=filename)
        options = dict(options, data=form)
    answer = await server.client.request(method, path, **options)
    assert answer.status == 200, (path, await answer.text())
    return TIME.sub('', await answer.text())


async def _all_sections(start):
    """The sections that the report can have when both plugins are on."""
    answer = await (await (await start(True)).client.get(SECTIONS)).json()
    return [section['key'] for section in answer['report_sections']]


async def _first_answers(start, other_on, sections):
    """The answer to each request when it is the first one after a start."""
    answers = {}
    for number, _ in enumerate(list(_requests(await start(other_on), sections))):
        server = await start(other_on)
        request = list(_requests(server, sections))[number]
        answers[request[0]] = await _ask(server, request)
    return answers


def _different(answers, first):
    """By request: the first place where the answer is another one, of both."""
    places = {name: len(os.path.commonprefix([answer, first[name]])) for name, answer in answers.items() if answer != first[name]}
    return {name: (answers[name][max(place - 60, 0):place + 60], first[name][max(place - 60, 0):place + 60]) for name, place in places.items()}


async def test_every_answer_is_the_same_right_after_a_start_and_later(server):
    sections = await _all_sections(server)
    first = await _first_answers(server, False, sections)
    running = await server(False)
    requests = list(_requests(running, sections))
    for request in requests:
        await _ask(running, request)

    later = {request[0]: await _ask(running, request) for request in requests}

    assert len({path for _, path, _ in first}) >= MIN_ADDRESSES and len(first) >= MIN_REQUESTS
    assert first['POST', PDF, LOGO] != first['POST', PDF, ''], 'the logo is not in the report'
    assert _different(later, first) == {}


@pytest.mark.parametrize('change', ['on', 'off', 'reload'])
async def test_every_answer_counts_a_plugin_that_was_changed(server, folder, change):
    """Everything was asked before the change, and each request is the first one after it. The answers are those of a start with the
    plugins that are on now, and they hold the section of the other plugin as it is now, or nothing of it when that plugin is off."""
    sections, before = await _all_sections(server), []
    notes = folder / 'plugins' / 'notes' / 'app' / 'debrief-sections' / 'notes.py'
    number, answers = 0, {}
    while not number or number < len(before):
        notes.write_text(SECTION.format(TEXT))
        running = await server(change != 'on')
        before = list(_requests(running, sections))
        for request in before:
            await _ask(running, request)
        running.other.enabled = change != 'off'
        if change == 'reload':
            notes.write_text(SECTION.format(CHANGED))
            _forget('notes')
        answers[before[number][0]] = await _ask(running, before[number])
        number += 1

    first = await _first_answers(server, change != 'off', sections)

    assert len(answers) >= MIN_REQUESTS
    assert _different(answers, first) == {}
    with_text, with_change = ({name for name, answer in answers.items() if text in answer} for text in (TEXT, CHANGED))
    now, gone = (with_change, with_text) if change == 'reload' else (with_text, with_change)
    assert gone == set()
    assert now == set() if change == 'off' else len(now) >= MIN_WITH_SECTIONS


async def _rename_the_operation(server):
    [operation] = server.held['operations']
    server.held['operations'] = [copy.copy(operation)]  # another object, so that one that the plugin has kept is found
    server.held['operations'][0].name = NEW_NAME


async def _upload_a_logo(server):
    for path, data in FORMS.items():
        await _ask(server, (('POST', path, ''), dict(data=data)), NEW_LOGO)


@pytest.mark.parametrize('change, text, least', [(_rename_the_operation, NEW_NAME, MIN_WITH_NAME), (_upload_a_logo, NEW_LOGO, MIN_WITH_LOGO)],
                         ids=['operation', 'logo'])
async def test_every_answer_counts_what_somebody_changed(server, folder, change, text, least):
    """Each request is the first one after the change, once when everything was asked before the change and once when nothing was."""
    sections, answers = await _all_sections(server), {True: {}, False: {}}
    for asked_before, found in answers.items():
        number, requests = 0, []
        while not number or number < len(requests):
            (folder / 'plugins' / 'debrief' / 'uploads' / 'header-logos' / NEW_LOGO).unlink(missing_ok=True)
            running = await server(False)
            requests = list(_requests(running, sections))
            for request in requests if asked_before else []:
                assert text not in await _ask(running, request)
            await change(running)
            found[requests[number][0]] = await _ask(running, requests[number])
            number += 1

    assert len(answers[True]) >= MIN_REQUESTS
    assert _different(answers[True], answers[False]) == {}
    assert len([name for name, answer in answers[True].items() if text in answer]) >= least


async def test_first_report_has_the_section_that_was_asked_for(server):
    """The report is the first thing that is asked for after a start, once with each section alone."""
    sections, reports = await _all_sections(server), {}
    for section in (None, *sections):
        running = await server(True)
        request = next(request for request in _requests(running, [section] if section else []) if request[0][1] == PDF)
        reports[section] = await _ask(running, request)

    assert len(sections) >= MIN_SECTIONS
    assert {section for section in sections if reports[section] == reports[None]} == set(ADD_NOTHING)
