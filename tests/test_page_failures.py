"""What the page does when the server refuses or does not answer: it says so, and asks again for what it needs. Runs its methods with node."""
import json
import os
import re
import shutil
import subprocess

import pytest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(PLUGIN, 'gui', 'views', 'debrief.vue')
OPERATIONS = '/api/v2/operations'

# Stands in for the browser and the server. The steps are the body of a function that gets `make`: a new page, for a server that refuses an
# address when `refuses` says so. The page keeps what it asked and its messages, and what it does again and again is in `running`.
RUN = """
const script = /<script>(.*?)<\\/script>/s.exec(require('fs').readFileSync(process.argv[1], 'utf8'))[1].replace(/^import .*$/gm, '').replace('export default', 'return');
const running = new Map(), nothing = () => {};
globalThis.setInterval = (run) => { running.set(running.size + 1, run); return running.size; };
globalThis.clearInterval = (number) => running.delete(number);
globalThis.window = { addEventListener: nothing, removeEventListener: nothing };
globalThis.document = { querySelector: () => null, querySelectorAll: () => [], createElement: () => ({ setAttribute: nothing, click: nothing, remove: nothing }), body: { appendChild: nothing } };
URL.createObjectURL = nothing;
globalThis.b64DecodeUnicode = (text) => text;
globalThis.updateReportGraph = globalThis.useDialog = nothing;
console.error = nothing;
const DATA = { report_sections: [{ key: 'agents' }], logos: ['a.png'], operations: [], agents: [], ttps: {}, link: { command: 'x' }, result: '{}', filename: 'x' };
const make = (refuses) => {
  const asked = [], told = [];
  globalThis.toast = ({ message }) => told.push(message);
  const ask = async (address) => {
    asked.push(address);
    if (refuses(address)) throw new Error('refused');
    return { data: address === '%s' ? [{ id: 'one' }] : DATA };
  };
  const component = new Function(script)();
  const page = { ...component.data(), selectedOperationId: 'one', $api: { get: ask, post: ask } };
  for (const [name, method] of Object.entries(component.methods)) page[name] = method.bind(page);
  page.parts = Object.keys(component.methods).filter((name) => String(component.methods[name]).includes('$api'));
  return Object.assign(page, { asked, told, open: () => component.created.call(page), leave: () => component.beforeUnmount.call(page) });
};
const wait = () => new Promise((done) => setTimeout(done));
new (async () => {}).constructor('make', 'running', 'wait', process.argv[2])(make, running, wait).then((result) => console.log(JSON.stringify(result)));
""" % OPERATIONS

needs_node = pytest.mark.skipif(not shutil.which('node'), reason='needs node')


def _run(steps):
    done = subprocess.run(['node', '-e', RUN, PAGE, steps], capture_output=True, text=True, timeout=60)
    assert done.stderr == '', done.stderr
    return json.loads(done.stdout)


def _open(rounds):
    """What the page asked in each round, its messages and what it then knows. In a round with an x the server refuses everything."""
    return _run("""
      const rounds = %s, asked = [];
      let now;
      const page = make(() => now === 'x');
      for (now of rounds) {
        page.asked.length = 0;
        asked.length ? running.forEach((run) => run()) : page.open();
        await wait();
        asked.push([...page.asked].sort());
      }
      const { told, operations, reportSections, activeReportSections, logos } = page;
      return { asked, told, lists: [operations, reportSections, activeReportSections, logos].map((list) => list.length) };
    """ % json.dumps(rounds))


@needs_node
def test_page_starts_again_when_the_server_answers():
    """It asks for everything that has not come. A list that does not come is named once, until it has come."""
    answered, late = _open('..'), _open('xxxxxx..')
    assert (answered['told'], answered['lists']) == ([], [1, 1, 1, 1])
    assert len(answered['asked'][0]) >= 3 and answered['asked'][1] == [OPERATIONS]
    assert late['asked'] == [answered['asked'][0]] * 7 + [[OPERATIONS]]
    assert late['lists'] == answered['lists']
    assert len(late['told']) == len(set(late['told'])) == len(answered['asked'][0])

    assert _open('.xx.x.')['told'] == ['Error getting operations'] * 2


@needs_node
def test_page_asks_no_more_after_it_was_left():
    assert _run("""
      const page = make(() => false);
      page.open();
      const number = running.size;
      page.leave();
      return [number, running.size];
    """) == [1, 0]


@needs_node
def test_each_failure_is_said():
    """Finds the parts of the page that ask the server, and refuses each of their requests alone."""
    told = _run("""
      const told = {}, given = { showCommand: ['x', '', 'step'], uploadLogo: [{ target: { files: [new File([], 'x.png')] } }] };
      for (const part of make(() => false).parts) {
        const page = make(() => false);
        page[part](...(given[part] ?? []));
        await wait();
        told[`${part}: every answer`] = page.told;
        for (const refused of page.asked) {
          const again = make((address) => address === refused);
          again[part](...(given[part] ?? []));
          await wait();
          told[`${part}: ${refused}`] = again.told;
        }
      }
      return told;
    """)
    failed = {name: messages for name, messages in told.items() if not name.endswith(': every answer')}
    with open(PAGE, encoding='utf-8') as f:
        assert len(failed) == len(re.findall(r'\$api\.\w+\(', f.read())) >= 9
    assert {name: messages for name, messages in told.items() if bool(messages) != (name in failed)} == {}
