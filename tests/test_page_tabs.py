"""What the page shows of one operation or several, above all in its tabs. Runs the script of the page with node, and the code that its template names."""
import json
import os
import re
import shutil
import subprocess

from types import SimpleNamespace

import pytest

from plugins.debrief.app.debrief_svc import DebriefService

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(PLUGIN, 'gui', 'views', 'debrief.vue')

# Stands in for the browser and the server. The steps are the body of a function that gets the page, what it asked, a way to wait, and a way to read
# code of the template with the names that it has there.
RUN = """
const script = /<script>(.*?)<\\/script>/s.exec(require('fs').readFileSync(process.argv[1], 'utf8'))[1].replace(/^import .*$/gm, '').replace('export default', 'return');
globalThis.toast = ({ message }) => { throw new Error(message); };
globalThis.updateReportGraph = () => {};
globalThis.b64DecodeUnicode = (text) => text;
const operations = JSON.parse(process.argv[2]), asked = [];
const chosen = (ids) => operations.filter(({ id }) => ids.includes(id));
const answer = (address, body) => {
  if (address.endsWith('/report')) return { operations: chosen(body.operations), agents: [], ttps: {} };
  if (address.endsWith('/result')) return { link: { command: 'x' }, result: '{}' };
  return address.includes('type=fact') ? graph : {};
};
const ask = async (address, body) => {
  asked.push(body ? `${address} ${body.operations}` : address);
  return { data: structuredClone(answer(address, body)) };
};
const graph = JSON.parse(process.argv[4] ?? 'null');
const component = new Function(script)();
const page = { ...component.data(), ...component.methods, $api: { get: ask, post: ask }, operations };
for (const [name, get] of Object.entries(component.computed)) Object.defineProperty(page, name, { get });
const wait = () => new Promise((done) => setTimeout(done));
const read = (code, names) => new Function('names', 'page', `with (page) { with (names) { return (${code}); } }`)(names, page);
new (async () => {}).constructor('page', 'asked', 'wait', 'read', process.argv[3])(page, asked, wait, read).then((result) => console.log(JSON.stringify(result)));
"""

needs_node = pytest.mark.skipif(not shutil.which('node'), reason='needs node')


def _step(number, operation, **more):
    ability = dict(name=f'step {number}', tactic='discovery', technique_name='System Owner/User Discovery')
    return dict(dict(id=f'{operation}/{number}', paw='paw', status=0, finish='', cleanup=0, ability=ability), **more)


def _operation(name, chain):
    return dict(id=name, name=name, chain=chain)


def _run(operations, steps, graph=None):
    done = subprocess.run(['node', '-e', RUN, PAGE, json.dumps(operations), steps, json.dumps(graph or dict(nodes=[], links=[]), default=str)],
                          capture_output=True, text=True, timeout=60)
    assert done.stderr == '', done.stderr
    return json.loads(done.stdout)


def _tab(name):
    """The part of the template that belongs to a tab."""
    with open(PAGE, encoding='utf-8') as f:
        parts = re.split(r"""^    [\w.-]+\(v-show="activeTab === '(\w+)'"\)$""", f.read().partition('<template')[2], flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))[name]


def test_every_tab_has_its_part():
    """A tab without a part would show nothing, and a part without a tab is never seen."""
    with open(PAGE, encoding='utf-8') as f:
        text = f.read()
    tabs = re.search(r'v-for="\(name, tab\) in {([^}]*)}"', text)[1]
    assert sorted(re.findall(r'(\w+):', tabs)) == sorted(re.findall(r"""v-show="activeTab === '(\w+)'""", text))


@needs_node
def test_each_step_opens_its_own_command():
    """The list has every step, and its button asks for the result of this step in its operation."""
    rows, press = re.search(r'tr\(v-for="step in (\w+)"', _tab('steps'))[1], re.search(r'@click="(showCommand[^"]*)"', _tab('steps'))[1]
    operations = [_operation('one', [_step(1, 'one'), _step(2, 'one', status=1), _step(3, 'one', cleanup=1)]), _operation('two', [_step(1, 'two')])]
    shown, asked = _run(operations, """
      page.selectedOperationId = 'one';
      page.addOperation({ target: { value: 'two' } });
      await wait();
      asked.length = 0;
      const steps = page[%s];
      for (const step of steps) read(%s, { step });
      return [steps.map(({ id }) => id), asked];
    """ % (json.dumps(rows), json.dumps(press)))
    assert shown == [step['id'] for operation in operations for step in operation['chain']]
    assert asked == [f"/api/v2/operations/{operation['id']}/links/{step['id'].replace('/', '%2F')}/result" for operation in operations for step in operation['chain']]


@needs_node
def test_several_operations_are_shown_together():
    """Whatever the page asks about the operation that is selected, it asks about those that were added, too. A step belongs to one of them. Finds
    the parts of the page that ask the server."""
    operations = [_operation(name, [_step(1, name)]) for name in ('one', 'two', 'three')]
    asked, names, steps, left, alone = _run(operations, """
      const parts = Object.keys(page).filter((name) => typeof page[name] === 'function' && /operations(=\\${|'?: )/.test(page[name]) && String(page[name]).includes('$api'));
      URL.createObjectURL = () => {};
      const element = () => ({ setAttribute() {}, click() {}, remove() {} });
      globalThis.document = { querySelector: () => null, querySelectorAll: () => [], createElement: element, body: { appendChild() {} } };
      const target = { value: 'three' };
      page.selectedOperationId = 'one';
      page.addOperation({ target });
      page.addOperation({ target: { value: 'two' } });
      const names = [target.value, page.topoOperationName, page.moreOperations.length];
      await wait();
      asked.length = 0;
      const questions = {};
      for (const name of parts) { page[name](); await wait(); await wait(); questions[name] = asked.splice(0); }
      const steps = page.steps.map(({ id, operation_id, operation_name }) => [id, operation_id, operation_name]);
      page.takeOutOperation('three');
      await wait();
      const left = [page.stats.map(({ id }) => id), page.moreOperations.map(({ id }) => id)];
      page.selectedOperationId = 'three';
      read(%s, {});
      await wait();
      return [questions, names, steps, left, [page.stats.map(({ id }) => id), page.moreOperations.map(({ id }) => id)]];
    """ % json.dumps('(() => { %s })()' % _changes_the_selected_operation()))
    assert asked.keys() == {'loadOperation', 'downloadPDF', 'downloadJSON'}
    questions = [question for all_of_one in asked.values() for question in all_of_one]
    assert len(questions) >= 4 and [question for question in questions if 'one,three,two' not in question] == []
    assert names == ['', 'one, two, three', 0]
    assert sorted(steps) == [[f'{name}/1', name, name] for name in ('one', 'three', 'two')]
    assert left == [['one', 'two'], ['three']]
    assert alone == [['three'], ['one', 'two']], 'a new choice begins anew'


def _changes_the_selected_operation():
    with open(PAGE, encoding='utf-8') as f:
        return re.search(r'select\(v-model="selectedOperationId"[^)]*@change="([^"]*)"', f.read())[1]


@needs_node
async def test_the_facts_say_what_the_graph_said(mock_services, make_operation, make_fact, make_source):
    """Every fact of the real answer is in the list, with its value, who found it, each relationship and its operation, also when two operations
    know the same fact."""
    user, password = make_fact(trait='host.user.name', value='svc-web', unique='f1'), make_fact(trait='host.user.password', value='x', unique='f2', collected_by=['paw'])
    known = {name: make_operation(name=f'{name} name', op_id=name, facts=facts, source=make_source(facts=[user]), relationships=relationships)
             for name, facts, relationships in (('one', [user, password], [SimpleNamespace(edge='has_password', source=user, target=password)]), ('two', [user], []))}
    mock_services['data_svc'].locate.side_effect = lambda _, match: [known[match['id']]]
    graph = await DebriefService(mock_services).build_fact_d3(list(known))

    facts = _run([_operation(name, []) for name in known], """
      page.selectedOperationId = 'one';
      page.addOperation({ target: { value: 'two' } });
      await wait();
      await wait();
      return page.facts.map(({ name, attrs, leadsTo, operation_name }) => (
        [name, attrs.value, attrs.collected_by, leadsTo.map(({ edge, fact }) => [edge, fact.name, fact.attrs.value]), operation_name]
      ));
    """, graph)
    assert facts == [
        ['host.user.name', 'svc-web', [], [['has_password', 'host.user.password', 'x']], 'one name'],
        ['host.user.password', 'x', ['paw'], [], 'one name'],
        ['host.user.name', 'svc-web', [], [], 'two name'],
    ]


@needs_node
def test_the_order_of_the_tactics_is_the_order_of_the_steps():
    """A tactic that comes twice stands there twice. Steps of the cleanup do not count, and each operation has an order of its own."""
    def step(number, tactic, technique, **more):
        return _step(number, 'one', ability=dict(name='step', tactic=tactic, technique_name=technique), **more)

    chain = [step(1, 'discovery', 'a'), step(2, 'discovery', 'b'), step(3, 'discovery', 'a'), step(4, 'collection', 'c'), step(5, 'impact', 'd', cleanup=1),
             step(6, 'collection', 'e'), step(7, 'discovery', 'a')]
    assert _run([_operation('one', chain), _operation('two', [])], """
      page.selectedOperationId = 'one';
      page.addOperation({ target: { value: 'two' } });
      await wait();
      return page.tacticOrders.map(({ id, order }) => [id, order.map(({ tactic, techniques }) => [tactic, [...techniques]])]);
    """) == [['one', [['discovery', ['a', 'b']], ['collection', ['c', 'e']], ['discovery', ['a']]]], ['two', []]]
