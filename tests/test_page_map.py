"""On the map of the page no host, name or network lies on another one, and a host that somebody chooses is in sight. Runs the script of the page
with node."""
import json
import os
import re
import shutil
import subprocess

from base64 import b64encode
from pathlib import Path

import pytest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(PLUGIN, 'gui', 'views', 'debrief.vue')
LONG = 'a-very-long-machine-name-without-any-space.corp.internal.example.org'
LETTER = 9  # stands in for the browser, which measures a text: each letter is so wide

RUN = """
const script = /<script>(.*?)<\\/script>/s.exec(require('fs').readFileSync(process.argv[1], 'utf8'))[1].replace(/^import .*$/gm, '').replace('export default', 'return');
const [letter, more] = [Number(process.argv[3]), JSON.parse(process.argv[4])];
globalThis.document = { body: {}, createElement: () => ({ getContext: () => ({ measureText: (text) => ({ width: letter * text.length }) }) }) };
globalThis.getComputedStyle = () => ({ fontFamily: 'sans-serif' });
const page = new Function(script)();
const map = { ...page.data(), ...page.methods, ...more, topoData: JSON.parse(process.argv[2]) };
for (const [name, get] of Object.entries(page.computed)) Object.defineProperty(map, name, { get });
new (async () => {}).constructor('map', 'page', process.argv[5])(map, page).then((result) => console.log(JSON.stringify(result)));
"""
DRAWN = 'return { networks: map.topoSubnets, hosts: map.topoHosts, width: map.topoSvgWidth, height: map.topoSvgHeight };'

needs_node = pytest.mark.skipif(not shutil.which('node'), reason='needs node')


def _run(data, steps, letter=LETTER, **more):
    """What the steps return. They are the body of a function that gets the page with this map, on which each letter is so wide."""
    done = subprocess.run(['node', '-e', RUN, PAGE, json.dumps(data), str(letter), json.dumps(more), steps], capture_output=True, text=True, timeout=60)
    assert done.stderr == '', done.stderr
    return json.loads(done.stdout)


def _map(running, found, networks, name):
    """`running` hosts with an agent and `found` ones without, in each of the first networks. The last one is empty."""
    hosts = {'c2': dict(id='c2', hostname='C2 Server', ips=['http://192.0.2.200:8888'], platform='server', compromised=True)}
    subnets = []
    for net in range(networks):
        ids = []
        for i in range(0 if net and net == networks - 1 else running + found):
            ip = f'198.51.{100 + net}.{10 + i}'
            hosts[ip] = dict(id=ip, hostname=name if i < running else ip, ips=[ip], platform='linux', compromised=i < running)
            ids.append(ip)
        subnets.append(dict(cidr=f'198.51.{100 + net}.0/24', hosts=ids))
    return dict(hosts=hosts, subnets=subnets, edges=[])


def _boxes(host):
    """What the template draws for a host: its circle, its name and its address."""
    x, y, r = host['x'], host['y'], host['radius']
    yield x - r, y - r, x + r, y + r
    if host['isSmall']:
        yield x + 2 * r, y - 7, x + 2 * r + LETTER * len(host['shownName']), y + 7
        return
    for text, below in ((host['shownName'], 20), (host['shownAddress'], 36)):
        half = LETTER * len(text) / 2
        yield x - half, y + r + below - 11, x + half, y + r + below + 4


@needs_node
@pytest.mark.parametrize('is_for_report', [False, True], ids=['page', 'report'])
@pytest.mark.parametrize('name', ['web01', LONG], ids=['short', 'long'])
@pytest.mark.parametrize('running, found, networks', [(0, 0, 0), (0, 0, 1), (1, 0, 1), (2, 0, 3), (4, 0, 1), (3, 5, 2), (3, 6, 2), (12, 40, 7), (0, 6, 1)])
def test_nothing_lies_on_anything_else(running, found, networks, name, is_for_report):
    """In the report no name is cut, because nobody can ask for the rest there."""
    drawn = _run(_map(running, found, networks, name), DRAWN, topoIsForReport=is_for_report)
    assert not is_for_report or [host['shownName'] for host in drawn['hosts']] == [host['hostname'] for host in drawn['hosts']]

    boxes = [(host['id'], box) for host in drawn['hosts'] for box in _boxes(host)]
    assert len(boxes) >= 2 * (1 + (running + found) * max(networks - 1, min(networks, 1)))
    for i, (one, a) in enumerate(boxes):
        assert 0 <= a[0] and 0 <= a[1] and a[2] <= drawn['width'] and a[3] <= drawn['height'], one
        for other, b in boxes[i + 1:]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], f'{one} and {other}'
    bands = {host: (net['x'], net['y'], net['x'] + net['w'], net['y'] + net['h']) for net in drawn['networks'] for host in net['hosts']}
    for host, a in boxes:
        if host != 'c2':
            band = bands[host]
            assert band[0] <= a[0] and band[1] <= a[1] and a[2] <= band[2] and a[3] <= band[3], host
    for left, right in zip(drawn['networks'], drawn['networks'][1:]):
        assert left['x'] + left['w'] <= right['x']


@needs_node
@pytest.mark.parametrize('letter', [7.31, 8.07, 8.43])
@pytest.mark.parametrize('running, found', [(1, 0), (0, 6)], ids=['large', 'small'])
def test_a_name_fits_into_the_network_that_was_made_for_it(running, found, letter):
    """A letter of a browser is no whole number wide. Each network here is as wide as its own name needs."""
    names = ['x' * length for length in range(18, 32)]
    hosts, subnets = {}, []
    for name in names:
        ids = [f'{name} {number}' for number in range(running + found)]
        hosts.update({id_: dict(id=id_, hostname=name, ips=[name], platform='linux', compromised=bool(running)) for id_ in ids})
        subnets.append(dict(cidr=name, hosts=ids))
    drawn = _run(dict(hosts=hosts, subnets=subnets, edges=[]), DRAWN, letter)
    assert {host['shownName'] for host in drawn['hosts']} == set(names)


@needs_node
@pytest.mark.parametrize('running, found, networks', [(5, 0, 4), (3, 6, 4), (12, 40, 7)])
def test_a_chosen_host_is_in_sight_beside_its_panel(running, found, networks):
    """The panel opens beside the map and takes room from it. Chooses each host with the map at its beginning and at its end, and goes to it with
    the Tab key: the circle, the name and the address are in the box afterwards. Finds everything that the page does with a host."""
    with open(PAGE, encoding='utf-8') as f:
        actions = set(re.findall(r'@(?:click|key\w+)[\w.]*="(\w+\(host(?:\.id)?\))"', f.read()))
    assert len(actions) == 2
    cut = _run(_map(running, found, networks, LONG), """
      const cut = [], half = map.topoSvgWidth / 2, chosen = new Set();
      for (const code of %s) for (const host of map.topoHosts) {
        for (const isAtEnd of [false, true]) {
          const box = { clientWidth: 900, clientHeight: 300, scrollLeft: isAtEnd ? half : 0, scrollTop: isAtEnd ? map.topoSvgHeight : 0 };
          box.querySelector = () => ({ getBoundingClientRect: () => ({ width: map.topoSvgWidth }) });
          map.$refs = { topoMainCanvas: box };
          map.$nextTick = async () => { box.clientWidth = map.topoSelectedHost ? 420 : 900; };
          map.topoSelectedHost = null;
          new Function('map', 'host', `with (map) { ${code}; }`)(map, host);
          await new Promise((done) => setTimeout(done));
          const [left, top] = [host.left, host.y - host.radius];
          const [right, bottom] = [host.left + host.width, host.y + (host.isSmall ? host.radius : host.radius + 40)];
          const isIn = left >= box.scrollLeft && right <= box.scrollLeft + box.clientWidth && top >= box.scrollTop && bottom <= box.scrollTop + box.clientHeight;
          if (!isIn) cut.push([code, host.id, isAtEnd]);
          if (map.topoSelectedHost) chosen.add(host.id);
        }
      }
      return [cut, chosen.size];
    """ % json.dumps(sorted(actions)))
    assert cut == [[], 1 + (running + found) * (networks - 1)]


@needs_node
def test_a_chosen_host_stays_in_sight_when_the_map_gets_less_room():
    """The window or the menu can change the room of the map while the panel about a host is open. Without a chosen host the map stays where it is, and
    after the page was left nothing looks at it."""
    running, networks = 5, 4
    result = _run(_map(running, 0, networks, LONG), """
      let resize, watched;
      globalThis.ResizeObserver = class { constructor(run) { resize = run; } observe(box) { watched = box; } disconnect() { watched = null; } };
      const box = { querySelector: () => ({ getBoundingClientRect: () => ({ width: map.topoSvgWidth }) }) };
      map.$refs = { topoMainCanvas: box };
      map.$nextTick = async () => {};
      page.mounted.call(map);
      const isWatched = watched === box, cut = [];
      const shrink = async () => {
        Object.assign(box, { clientWidth: 420, clientHeight: 200 });
        resize();
        await new Promise((done) => setTimeout(done));
      };
      for (const host of map.topoHosts) {
        Object.assign(box, { clientWidth: 900, clientHeight: 300, scrollLeft: 0, scrollTop: 0 });
        map.topoSelectHost(host);
        await new Promise((done) => setTimeout(done));
        await shrink();
        const isIn = host.left >= box.scrollLeft && host.left + host.width <= box.scrollLeft + box.clientWidth
          && host.y - host.radius >= box.scrollTop && host.y + host.radius + 40 <= box.scrollTop + box.clientHeight;
        if (!isIn) cut.push(host.id);
      }
      map.topoSelectedHost = null;
      Object.assign(box, { scrollLeft: 7, scrollTop: 7 });
      await shrink();
      globalThis.clearInterval = () => {};
      page.beforeUnmount.call(map);
      return [isWatched, map.topoHosts.length, cut, box.scrollLeft, box.scrollTop, watched];
    """)
    assert result == [True, 1 + running * (networks - 1), [], 7, 7, None]


@needs_node
def test_the_map_of_the_report_hides_the_lines_behind_the_names():
    """The program that draws the report knows no outline of a letter, so each name gets a piece of paper of its own size. The map of the page is as
    before afterwards."""
    papers, shown, before, after = _run(_map(2, 1, 3, LONG), """
      let shown;
      const make = (tag) => ({ tag, set: {}, setAttribute(name, value) { this.set[name] = value; } });
      const texts = [];
      const text = (words) => ({
        ...make('text'), words, papers: [], getBBox: () => ({ x: -1, y: 2, width: words.length, height: 4 }), before(paper) { this.papers.push(paper); },
      });
      const picture = () => {
        shown = map.topoHosts.map(({ shownName, shownAddress }) => [shownName, shownAddress]);
        texts.push(...shown.map((words) => words.filter(Boolean).map(text)));
        const none = { querySelectorAll: () => [], appendChild() {} };
        return {
          ...make('svg'), appendChild() {}, getBBox: () => ({ x: 0, y: 0, width: 9, height: 9 }),
          querySelector: () => none, querySelectorAll: (kind) => (kind === '.topo-host' ? texts.map((names) => ({ querySelectorAll: () => names })) : []),
        };
      };
      Object.assign(document, {
        querySelector: () => ({ cloneNode: picture }), getElementById: () => ({ appendChild() {} }), createElementNS: (_, tag) => make(tag),
      });
      globalThis.XMLSerializer = class { serializeToString() { return ''; } };
      globalThis.window = { btoa: () => 'picture' };
      map.$nextTick = async () => {};
      const state = () => [[...map.topoRevealedHosts], map.topoSvgWidth, map.topoHosts.map(({ shownName }) => shownName)];
      const before = state(), graphs = await map.getGraphData();
      return [texts.flat().map(({ words, papers }) => [words.length, papers.map(({ tag, set }) => [tag, set.x, set.y, set.width, set.height])]), shown, before, state()];
    """)
    assert LONG in [name for name, _ in shown] and len(papers) >= 7
    assert papers == [[length, [['rect', -1, 2, length, 4]]] for length, _ in papers]
    assert before == after and LONG not in before[2]


def test_a_line_that_comes_to_a_name_ends_before_it():
    """On the page the outline of the letters hides the lines behind them, also between two letters."""
    with open(PAGE, encoding='utf-8') as f:
        rule = re.search(r'\.topo-canvas \.topo-host-label,\n\.topo-canvas \.topo-host-ip {([^}]*)}', f.read())[1]
    assert 'paint-order: stroke' in rule
    assert int(re.search(r'stroke-width: (\d+);', rule)[1]) >= 8


@needs_node
@pytest.mark.parametrize('command', ['whoami', 'echo "Müller, señor, 東京"'])
def test_the_command_of_a_step_is_shown_with_all_its_letters(command):
    """Beside the map, where the template shows the command of a step of the chosen host."""
    with open(PAGE, encoding='utf-8') as f:
        shown = re.findall(r'v-if="step\.command"\) {{ (.+?) }}', f.read())
    encoded = dict(command=b64encode(command.encode()).decode())
    assert shown
    assert _run(_map(1, 0, 1, 'host'), """
      globalThis.atob ??= (text) => Buffer.from(text, 'base64').toString('latin1');
      globalThis.b64DecodeUnicode = (text) => Buffer.from(text, 'base64').toString();
      return %s.map((code) => new Function('page', 'step', `with (page) { return ${code}; }`)(map, %s));
    """ % (json.dumps(shown), json.dumps(encoded))) == [command] * len(shown)


def test_no_script_of_the_page_reads_base64_letter_by_letter():
    """The server encodes texts as UTF-8, where a letter such as ü takes two bytes. Magma's b64DecodeUnicode puts them together, atob alone does not."""
    pages = [path for folder in ('gui', 'static') for path in Path(PLUGIN, folder).rglob('*')
             if path.suffix in ('.vue', '.js', '.html') and not path.name.endswith('.min.js')]
    texts = {path.name: path.read_text(encoding='utf-8') for path in pages}
    assert any('b64DecodeUnicode(' in text for text in texts.values())
    assert [name for name, text in texts.items() if re.search(r'\batob\b', text)] == []
