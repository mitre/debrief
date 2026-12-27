"""What the page does when the server refuses, or answers late or not at all: it says so, asks again for what it needs, and keeps what somebody has
chosen in the meantime. Runs its methods with node."""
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
# address when `refuses` says so. The page keeps what it asked and its messages, and what it does later is in `running`.
RUN = """
const script = /<script>(.*?)<\\/script>/s.exec(require('fs').readFileSync(process.argv[1], 'utf8'))[1].replace(/^import .*$/gm, '').replace('export default', 'return');
const running = new Map(), nothing = () => {};
globalThis.setInterval = (run) => { running.set(running.size + 1, run); return running.size; };
globalThis.clearInterval = (number) => running.delete(number);
globalThis.window = { addEventListener: (_, run) => running.set(run, run), removeEventListener: (_, run) => running.delete(run) };
const element = () => ({ setAttribute: nothing, click: nothing, remove: nothing });
globalThis.document = { querySelector: () => null, querySelectorAll: () => [], createElement: element, body: { appendChild: nothing } };
URL.createObjectURL = nothing;
globalThis.b64DecodeUnicode = (text) => text;
globalThis.useDialog = nothing;
console.error = nothing;
const DATA = {
  report_sections: [{ key: 'agents' }, { key: 'statistics' }], logos: ['a.png'], operations: [], agents: [], ttps: {}, link: { command: 'x' }, result: '{}', filename: 'x',
  nodes: [], links: [],
};
const make = (refuses) => {
  const asked = [], told = [];
  globalThis.toast = ({ message }) => told.push(message);
  const ask = async (address) => {
    asked.push(address);
    if (refuses(address)) throw new Error('refused');
    return { data: structuredClone(address === '%s' ? [{ id: 'one' }] : DATA) };
  };
  const component = new Function(script)();
  const page = { ...component.data(), selectedOperationId: 'one', $api: { get: ask, post: ask } };
  for (const [name, method] of Object.entries(component.methods)) page[name] = method.bind(page);
  page.parts = Object.keys(component.methods).filter((name) => String(component.methods[name]).includes('$api'));
  for (const [, name] of script.matchAll(/this\\.(_\\w+) = /g)) page[name] = null; // what the page keeps, but does not draw
  Object.assign(page, { asked, told, open: () => component.created.call(page), leave: () => component.beforeUnmount.call(page) });
  return Object.preventExtensions(page); // it draws anew only for what is in its data from the start
};
const wait = () => new Promise((done) => setTimeout(done));
// Keeps each question open until the steps answer it: `open` holds [the question, how to answer it, how to refuse it]
const hold = (page) => {
  const open = [];
  page.$api.get = page.$api.post = (address, body) => new Promise((give, refuse) => open.push([`${address} ${JSON.stringify(body)}`, give, refuse]));
  return open;
};
const stateOf = (page) => JSON.stringify(page, (_, value) => (value instanceof Set ? [...value] : value));
new (async () => {}).constructor('make', 'running', 'wait', 'hold', 'stateOf', 'DATA', process.argv[2])(make, running, wait, hold, stateOf, DATA)
  .then((result) => console.log(JSON.stringify(result)));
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
    assert (answered['told'], answered['lists']) == ([], [1, 2, 2, 1])
    assert len(answered['asked'][0]) >= 3 and answered['asked'][1] == [OPERATIONS]
    assert late['asked'] == [answered['asked'][0]] * 7 + [[OPERATIONS]]
    assert late['lists'] == answered['lists']
    assert len(late['told']) == len(set(late['told'])) == len(answered['asked'][0])

    assert _open('.xx.x.')['told'] == ['Error getting operations'] * 2


@needs_node
@pytest.mark.parametrize('order', [[0, 1], [1, 0]], ids=['in order', 'the older one last'])
def test_the_list_of_operations_never_goes_back_to_an_older_answer(order):
    """A slow server may answer the question of now before the one of five seconds ago."""
    assert _run("""
      const page = make(() => false), open = hold(page);
      page.open();
      running.forEach((run) => run());
      const both = open.filter(([question]) => question.startsWith('%s '));
      for (const number of %s) {
        both[number][1]({ data: [{ id: ['older', 'newer'][number] }] });
        await wait();
      }
      return [both.length, page.operations];
    """ % (OPERATIONS, json.dumps(order))) == [2, [{'id': 'newer'}]]


@needs_node
def test_page_asks_no_more_after_it_was_left():
    assert _run("""
      const page = make(() => false);
      page.open();
      await wait();
      const number = running.size;
      page.leave();
      return [number, running.size];
    """) == [1, 0]


@needs_node
@pytest.mark.parametrize('early', [True, False], ids=['a logo at once', 'a logo later'])
@pytest.mark.parametrize('late', ['give', 'refuse'])
def test_a_late_answer_keeps_what_was_chosen(late, early):
    """A slow server has two questions about each list before it answers the first. What somebody chooses then is still there after the second."""
    before, after, told = _run("""
      const page = make(() => false), upload = () => page.uploadLogo({ target: { files: [new File([], 'own.png')] } });
      const send = page.$api.post, open = hold(page);
      page.$api.post = send;
      page.open();
      running.forEach((run) => run());
      const later = open.splice(open.length / 2);
      if (%(early)s) upload();
      await wait();
      open.forEach(([question, give]) => give({ data: structuredClone(question.startsWith('%(operations)s') ? [{ id: 'one' }] : DATA) }));
      await wait();
      if (!%(early)s) upload();
      page.moveReportSectionOrder(0, 1);
      page.toggleReportSection('agents');
      await wait();
      const lists = () => [page.reportSections.map(({ key }) => key), page.activeReportSections, page.logos, page.logoFilename];
      const before = structuredClone(lists());
      later.forEach(([question, give, refuse]) => (question.startsWith('%(operations)s') ? null : { give, refuse }.%(late)s({ data: structuredClone(DATA) })));
      await wait();
      return [before, lists(), page.told];
    """ % dict(late=late, early=json.dumps(early), operations=OPERATIONS))
    assert before == [['agents', 'statistics'], ['statistics'], ['a.png', 'x'], 'x']
    assert (after, told) == (before, [])


@needs_node
def test_the_last_choice_counts():
    """Somebody chooses one thing and then another, and the answer about the first comes last. Finds the parts of the page that ask the server."""
    parts, changed, late = _run("""
      const choose = {
        loadOperation: (page, id) => { page.selectedOperationId = id; page.loadOperation(); },
        addOperation: (page, id) => page.addOperation({ target: { value: id } }),
        showCommand: (page, id) => page.showCommand(id, '', id),
      };
      const answer = (questions) => questions.forEach(([question, give]) => give({ data: {
        ...structuredClone(DATA), operations: [{ name: question, chain: [{ id: question }] }], agents: [question], link: { command: question }, result: JSON.stringify(question),
        nodes: [{ id: 'one', name: question }, { id: 1, type: 'fact', operation: 'one' }],
      } }));
      const changed = [];
      let late = 0;
      for (const [part, pick] of Object.entries(choose)) {
        for (let given = 0, earlier = [part]; earlier.length; given += 1) {
          const page = make(() => false), open = hold(page);
          pick(page, 'first');
          for (let count = 0; count < given; count += 1) { answer(open.splice(0)); await wait(); }
          earlier = open.splice(0);
          pick(page, 'second');
          const shown = JSON.stringify(open[0][0]);
          while (open.length) { answer(open.splice(0)); await wait(); }
          const before = stateOf(page);
          answer(earlier);
          await wait();
          late += earlier.length;
          if (stateOf(page) !== before || !before.includes(shown)) changed.push([part, given]);
        }
      }
      return [make(() => false).parts, changed, late];
    """)
    others = {'readOperations', 'readSections', 'readLogos', 'downloadPDF', 'downloadJSON'}  # they show nothing that somebody has chosen before
    # uploadLogo also fills the list of the logos, see test_a_late_upload_keeps_the_logo_chosen_since
    assert set(parts) == {'loadOperation', 'showCommand', 'uploadLogo'} | others
    assert (changed, late) == ([], 7)


@needs_node
def test_a_late_upload_keeps_the_logo_chosen_since():
    """Somebody uploads a logo, and before the answer comes takes another one or none. Finds the controls of the page that choose the logo, or
    whether there is one, and does what each of them does at a change. The list has the uploaded logo all the same."""
    with open(PAGE, encoding='utf-8') as f:
        controls = [dict(re.findall(r'([@\w-]+)="([^"]*)"', attributes)) for attributes in re.findall(r'(?:select|input)\(((?:[^()"]|"[^"]*")*)\)', f.read())]
    changes = {control['v-model']: control.get('@change', '') for control in controls if 'logo' in control.get('v-model', '').lower()}
    assert changes.keys() == {'logoFilename', 'useCustomLogo'}

    assert _run("""
      const changes = %s, results = {};
      const upload = (page, name) => page.uploadLogo({ target: { files: [new File([], name)] } });
      // As Vue does it: the page has the value first, then it runs the code, or calls the method that the code names
      const change = (page, name, value) => {
        page[name] = value;
        const result = new Function('page', `with (page) { return (${changes[name] || null}); }`)(page);
        if (typeof result === 'function') result();
      };
      const choices = {
        nothing: () => {},
        'another upload': (page) => upload(page, 'second'),
        'a logo of the list': (page) => change(page, 'logoFilename', 'other.png'),
        'no logo': (page) => change(page, 'useCustomLogo', false),
      };
      for (const [name, choose] of Object.entries(choices)) {
        const page = make(() => false), open = hold(page);
        Object.assign(page, { useCustomLogo: true, logos: ['other.png'] });
        upload(page, 'first');
        choose(page);
        const answers = open.map(([, give], number) => () => give({ data: { filename: `${number}.png` } }));
        for (const answer of answers.reverse()) { answer(); await wait(); }
        results[name] = [page.logoFilename, [...page.logos].sort()];
      }
      return results;
    """ % json.dumps(changes)) == {
        'nothing': ['0.png', ['0.png', 'other.png']],
        'another upload': ['1.png', ['0.png', '1.png', 'other.png']],
        'a logo of the list': ['other.png', ['0.png', 'other.png']],
        'no logo': ['', ['0.png', 'other.png']],
    }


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
    assert {name: messages for name, messages in told.items() if any(messages) != (name in failed)} == {}


@needs_node
def test_output_is_shown_only_when_there_is_some():
    """An agent can send only one of the two streams, or nothing. Finds the places that show a part of the output."""
    with open(PAGE, encoding='utf-8') as f:
        places = re.findall(r'template\(v-if="([^"]*commandOutput[^"]*)"\)\n +pre\S* {{ ([\w.]+) }}', f.read())
    assert len(places) >= 2
    wrong = _run("""
      const read = (code, commandOutput) => new Function('commandOutput', `return ${code};`)(commandOutput);
      const outputs = ['', {}, { stdout: '' }, { stderr: '' }, { stdout: 'a' }, { stderr: 'b' }, { stdout: 'a', stderr: 'b' }];
      return %s.flatMap(([shown, text]) => outputs.filter((output) => Boolean(read(shown, output)) !== Boolean(read(text, output))));
    """ % json.dumps(places))
    assert wrong == []
