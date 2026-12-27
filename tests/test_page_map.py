"""On the map of the page no host, name or network lies on another one. Runs the script of the page with node."""
import json
import os
import shutil
import subprocess

import pytest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(PLUGIN, 'gui', 'views', 'debrief.vue')
LONG = 'a-very-long-machine-name-without-any-space.corp.internal.example.org'
LETTER = 9  # stands in for the browser, which measures a text: each letter is so wide

RUN = """
const script = /<script>(.*?)<\\/script>/s.exec(require('fs').readFileSync(process.argv[1], 'utf8'))[1].replace(/^import .*$/gm, '').replace('export default', 'return');
const letter = Number(process.argv[3]);
globalThis.document = { body: {}, createElement: () => ({ getContext: () => ({ measureText: (text) => ({ width: letter * text.length }) }) }) };
globalThis.getComputedStyle = () => ({ fontFamily: 'sans-serif' });
const page = new Function(script)();
const map = { topoData: JSON.parse(process.argv[2]), ...page.methods };
for (const [name, get] of Object.entries(page.computed)) Object.defineProperty(map, name, { get });
console.log(JSON.stringify({ networks: map.topoSubnets, hosts: map.topoHosts, width: map.topoSvgWidth, height: map.topoSvgHeight }));
"""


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


@pytest.mark.skipif(not shutil.which('node'), reason='needs node')
@pytest.mark.parametrize('name', ['web01', LONG], ids=['short', 'long'])
@pytest.mark.parametrize('running, found, networks', [(0, 0, 0), (0, 0, 1), (1, 0, 1), (2, 0, 3), (4, 0, 1), (3, 5, 2), (3, 6, 2), (12, 40, 7), (0, 6, 1)])
def test_nothing_lies_on_anything_else(running, found, networks, name):
    done = subprocess.run(['node', '-e', RUN, PAGE, json.dumps(_map(running, found, networks, name)), str(LETTER)], capture_output=True, text=True, timeout=60)
    assert done.stderr == ''
    drawn = json.loads(done.stdout)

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
