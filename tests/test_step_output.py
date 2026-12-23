"""The Step Output section of the PDF report prints what Caldera has stored for a step.

A link only knows whether there is any output. The text is in the result file of the link, so the tests write that file.
"""
import base64
import importlib
import json
import os
import pathlib
import re
import zlib

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate

import plugins.debrief.app.debrief_gui as debrief_gui

from app.objects.c_ability import Ability
from app.objects.secondclass.c_link import Link
from app.service.file_svc import FileSvc
from app.utility.base_service import BaseService
from app.utility.base_world import BaseWorld
from plugins.debrief.app.utility.base_report_section import MAX_CELL_TEXT

step_output = importlib.import_module('plugins.debrief.app.debrief-sections.step_output')

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(debrief_gui.__file__)))
CUT = '(output truncated)'
UNREADABLE = '(the stored output cannot be read)'


def _encode(text):
    return base64.b64encode(text if isinstance(text, bytes) else text.encode()).decode()


def _result(stdout, stderr=''):
    """The content of a result file as Caldera writes it. Older versions wrote only the output, encoded."""
    return _encode(json.dumps(dict(stdout=stdout, stderr=stderr, exit_code='0')))


def _drawn(pdf):
    """The texts in a PDF file, one for each line of a cell."""
    pages = [zlib.decompress(base64.a85decode(stream)) for stream in re.findall(rb'stream\s+(\S+?)~>\s*endstream', pdf)]
    texts = re.findall(r'\(((?:\\.|[^\\)])*)\) Tj', b'\n'.join(pages).decode('latin-1'))
    return [re.sub(r'\\([0-7]{3}|.)', lambda m: chr(int(m[1], 8)) if m[1].isdigit() else m[1], text) for text in texts]


@pytest.fixture
def file_svc(monkeypatch, tmp_path):
    (tmp_path / 'data' / 'results').mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(BaseService, '_services', {}, raising=False)
    return FileSvc()


@pytest.fixture
def report(file_svc, make_operation):
    """Builds the section for steps with these result files and returns the texts of its table. None: there is no file.
    Bytes: what is in the file is not what Caldera writes."""
    async def build(*stored, output=True):
        chain = []
        for number, content in enumerate(stored):
            link = Link(command=_encode('id'), paw='paw', ability=Ability(ability_id='one', name='Step name'), id=f'link-{number}', status=0)
            link.output = output
            if isinstance(content, bytes):
                pathlib.Path('data', 'results', link.unique).write_bytes(content)
            elif content is not None:
                file_svc.write_result_file(link.unique, content)
            chain.append(link)
        flowables = await step_output.DebriefReportSection().generate_section_elements(
            getSampleStyleSheet(), operations=[make_operation(chain=chain)], file_svc=file_svc)
        if not flowables:
            return None
        pdf = BytesIO()
        SimpleDocTemplate(pdf).build(flowables)
        texts = _drawn(pdf.getvalue())
        return texts[texts.index('Output') + 1:]
    return build


class TestStoredResults:

    @pytest.mark.parametrize('stored,lines', [
        (_result('root'), ['root']),
        (_result('one\r\ntwo\nthree\n'), ['one', 'two', 'three']),
        (_result('<b>a</b> & <br/>', 'an error'), ['<b>a</b> & <br/>']),
        (_result('{"stdout": "inner"}'), ['{"stdout": "inner"}']),
        (_encode('root\nadmin\n'), ['root', 'admin']),
        (_encode('{"user": "root"}'), ['{"user": "root"}']),
        (_encode('12\n34\n'), ['12', '34']),
        (_encode('"text"'), ['"text"']),
    ], ids=['text', 'lines', 'markup', 'json', 'older text', 'older json', 'older numbers', 'older string'])
    async def test_output_is_printed_as_it_was(self, report, stored, lines):
        assert await report(stored) == ['Step name', 'success', 'paw', *lines]

    @pytest.mark.parametrize('stored', [_result(''), _result(' \n'), _result('', 'an error'), _encode('')],
                             ids=['empty', 'blank', 'only an error', 'older empty'])
    async def test_step_without_output_is_left_out(self, report, stored):
        assert await report(stored) is None
        assert await report(_result('root'), output=False) is None
        assert await report(stored, _result('root')) == ['Step name', 'success', 'paw', 'root']

    @pytest.mark.parametrize('stored', [None, b'\xff\xfe'], ids=['missing', 'damaged'])
    async def test_a_file_that_cannot_be_read_stops_nothing(self, report, stored):
        texts = ' '.join(await report(stored, _result('root')))

        assert UNREADABLE in texts
        assert texts.endswith('Step name success paw root')

    async def test_output_that_is_no_text(self, report):
        """What the font lacks is drawn as a square."""
        codes = [*range(32), 0x7f, 0x85, 0xa0, 0x200b, 0x2028, 0x65e5, 0xd800, 0xfeff, 0xffff, 0x1f600]
        text = ' '.join(await report(*[_result(f'before {chr(code)}\x1b[31m after') for code in codes]))

        assert text.count('before') == text.count(' after') == len(codes)

    @pytest.mark.parametrize('text', ['x', '&', '\n', 'x\n', '\x00'])
    async def test_long_output_is_cut(self, report, text):
        texts = ''.join(await report(_result('first' + text * 10 ** 6 + 'last')))

        assert 'first' in texts and CUT in texts and 'last' not in texts
        assert texts.count(text) <= step_output.OUTPUT_CHAR_LIMIT < MAX_CELL_TEXT


@pytest.fixture
async def caldera(needs_caldera, file_svc):
    """Caldera's own services in an empty folder, with the web routes of this plugin.

    `run` makes an operation of one step and lets its agent report the result; `pdf` asks for the report of operations."""
    from app.objects.c_agent import Agent
    from app.objects.c_operation import Operation
    from app.objects.c_plugin import Plugin
    from app.objects.secondclass.c_executor import Executor
    from app.service.app_svc import AppService
    from app.service.auth_svc import AuthService
    from app.service.contact_svc import ContactService
    from app.service.data_svc import DataService
    from plugins.debrief import hook

    folder = pathlib.Path('plugins', 'debrief')
    (folder / 'downloads').mkdir(parents=True)
    for name in ('app', 'conf', 'static', 'uploads'):
        (folder / name).symlink_to(os.path.join(PLUGIN, name))
    keys = dict(api_key_red='RED key', api_key_blue='BLUE key')
    BaseWorld.apply_config('main', {**BaseWorld.get_config(), **keys}, apply_hash=True)
    application = web.Application()
    AppService(application)
    data_svc, contact_svc, auth_svc = DataService(), ContactService(), AuthService()
    data_svc.add_service('event_svc', AsyncMock())  # sends events to a port
    await auth_svc.apply(application, {})
    await hook.enable(BaseService.get_services())
    await data_svc.store(Plugin(name='debrief', enabled=True))

    async def run(name, output, access, stderr=b''):
        agent = await data_svc.store(Agent(paw=f'{name}-paw'))
        ability = Ability(ability_id=name, name=f'{name} step', tactic='discovery')
        link = Link(command=_encode('id'), paw=agent.paw, ability=ability, executor=Executor('sh', 'linux'), id=f'{name}-link')
        operation = Operation(name=name, id=name, agents=[agent], access=access, use_learning_parsers=False)
        operation.add_link(link)
        await data_svc.store(operation)
        await contact_svc.handle_heartbeat(paw=agent.paw, results=[
            dict(id=link.id, output=_encode(output), stderr=_encode(stderr), exit_code='0', pid='1', status='0')])
        return link

    async def pdf(access, *operations):
        headers = dict(KEY=f'{access.name} key')
        await client.get('/plugin/debrief/sections', headers=headers)  # the web page asks for them first
        answer = await client.post('/plugin/debrief/pdf', headers=headers, json={
            'operations': operations, 'graphs': {}, 'report-sections': ['steps-table', 'step-output']})
        assert answer.status == 200
        return ' '.join(_drawn((await answer.json())['pdf_bytes'].encode()))

    async with TestClient(TestServer(application)) as client:
        yield SimpleNamespace(run=run, pdf=pdf)


class TestResultsOfAgents:

    async def test_report_prints_what_the_agent_sent(self, caldera):
        link = await caldera.run('one', b'uid=0(root) <&>\r\ngid=0\n', BaseWorld.Access.RED, stderr=b'a warning')
        await caldera.run('two', b'\x89PNG\r\n\x1a\n\xff\x00 not a text', BaseWorld.Access.RED)
        await caldera.run('three', b'y' * 10 ** 6, BaseWorld.Access.RED)

        text = await caldera.pdf(BaseWorld.Access.RED, 'one', 'two', 'three')

        assert link.output is True
        assert text.count('STEP OUTPUT FOR OPERATION') == 3
        assert 'one step success one-paw uid=0(root) <&> gid=0' in text
        assert 'PNG' in text and 'not a text' in text
        assert text.count('y' * 50) and CUT in text

    async def test_report_prints_only_operations_of_the_caller(self, caldera):
        teams = {BaseWorld.Access.RED: 'red', BaseWorld.Access.BLUE: 'blue'}
        for access, name in teams.items():
            await caldera.run(name, f'{name}-result'.encode(), access)

        for access, name in teams.items():
            text = await caldera.pdf(access, 'red', 'blue')

            assert [team for team in teams.values() if f'{team}-result' in text] == [name]
