"""What the tabs of the page show of an operation. Runs the script of the page with node, and the code that its template names."""
import json
import os
import re
import shutil
import subprocess

import pytest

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
  return {};
};
const ask = async (address, body) => {
  asked.push(body ? `${address} ${body.operations}` : address);
  return { data: structuredClone(answer(address, body)) };
};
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


def _run(operations, steps):
    done = subprocess.run(['node', '-e', RUN, PAGE, json.dumps(operations), steps], capture_output=True, text=True, timeout=60)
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
    operations = [_operation('one', [_step(1, 'one'), _step(2, 'one', status=1), _step(3, 'one', cleanup=1)])]
    shown, asked = _run(operations, """
      page.selectedOperationId = 'one';
      page.loadOperation();
      await wait();
      asked.length = 0;
      const steps = page[%s];
      for (const step of steps) read(%s, { step });
      return [steps.map(({ id }) => id), asked];
    """ % (json.dumps(rows), json.dumps(press)))
    assert shown == [step['id'] for operation in operations for step in operation['chain']]
    assert asked == [f"/api/v2/operations/{operation['id']}/links/{step['id'].replace('/', '%2F')}/result" for operation in operations for step in operation['chain']]
