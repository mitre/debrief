"""The page asks the server for what it shows, saves and downloads, and works with the answers.

The test finds the parts of the page that ask the server in its script, and runs each of them with node against Caldera's own API.
"""
import asyncio
import json
import os
import re
import shutil

import pytest

from app.utility.base_world import BaseWorld

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(PLUGIN, 'gui', 'views', 'debrief.vue')
LOGO = os.path.join(PLUGIN, 'static', 'img', 'caldera.png')
SCRIPTS = [os.path.join(PLUGIN, 'static', 'js', name) for name in ('d3.v4.min.js', 'graph.js')]
# Counted on the day this test was written; lower one only with a reason
MIN_PARTS = 7
MIN_ADDRESSES = 32

# Stands in for the browser. The page holds only the elements whose ids are given, and nothing is drawn.
RUN = """
const { readFileSync } = require('fs');
const { page: file, scripts: [d3File, graphFile], server, headers, operation, link, logo, ids } = JSON.parse(process.argv[1]);
const [asked, waiting, told, saved] = [[], [], [], []];
const browserFetch = fetch;
const found = (id) => ids.includes(id) ? { offsetWidth: 800, append() {} } : null;
global.window = { addEventListener() {} };
global.document = {
  documentElement: {}, body: { appendChild() {} }, getElementById: found, querySelector: (selector) => found(selector.slice(1)),
  querySelectorAll: () => [], getElementsByClassName: () => [],
  createElement: () => ({ setAttribute(name, value) { if (name === 'download') saved.push(value); }, click() {}, remove() {} }),
};
global.toast = ({ message }) => told.push(message);
global.b64DecodeUnicode = (text) => Buffer.from(text, 'base64').toString();

function ask(method, path, options = {}) {
  const request = { method, path };
  asked.push(request);
  const answer = browserFetch(server + path, { method, redirect: 'manual', ...options, headers: { ...headers, ...options.headers } }).then((given) => {
    request.status = given.status;
    if (!given.ok) throw new Error(`${method} ${path}: ${given.status}`);
    return given;
  });
  waiting.push(answer);
  return answer;
}
const $api = {
  get: (path) => ask('GET', path).then(async (answer) => ({ data: await answer.json() })),
  post: (path, body) => ask('POST', path, body instanceof FormData ? { body } : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(async (answer) => ({ data: await answer.json() })),
};
global.fetch = (path, options = {}) => {
  ask(options.method ?? 'GET', path).catch(() => {});
  return new Promise(() => {});
};
global.d3 = require(d3File);
require('vm').runInThisContext(readFileSync(graphFile, 'utf8'));

const script = /<script>(.*?)<\\/script>/s.exec(readFileSync(file, 'utf8'))[1].replace(/^import .*$/gm, '').replace('export default', 'return');
const { data, methods } = new Function(script)();
const page = { ...data(), ...methods, $api, selectedOperationId: operation };
const given = { showCommand: [link, operation, 'step'], uploadLogo: [{ target: { files: [new File([readFileSync(logo)], 'own.png')] } }] };
const parts = Object.keys(methods).filter((name) => String(methods[name]).includes('$api'));
(async () => {
  for (const name of parts) {
    page[name](...(given[name] ?? []));
    do {
      await Promise.allSettled(waiting.splice(0));
      await new Promise((resolve) => setTimeout(resolve, 20));
    } while (waiting.length);
  }
  const { command, commandOutput, showCommandModal, agents, reportSections, operations, logos, logoFilename, topoData } = page;
  console.log(JSON.stringify({ parts, asked, told, saved, command, commandOutput, showCommandModal, agents, reportSections, operations, logos, logoFilename, topoData }));
  process.exit();
})();
"""


@pytest.mark.skipif(not shutil.which('node'), reason='needs node')
async def test_every_part_of_the_page_gets_what_it_asks_for(caldera, tmp_path):
    link = await caldera.run('one', b'root', BaseWorld.Access.RED, stderr=b'a warning')
    with open(PAGE, encoding='utf-8') as f:
        text = f.read()
    ids = re.findall(r'#([\w-]+)', text[text.index('<template'):text.index('</template>')])

    node = await asyncio.create_subprocess_exec('node', '-e', RUN, json.dumps(dict(
        page=PAGE, scripts=SCRIPTS, server=str(caldera.client.make_url('')).rstrip('/'), headers=caldera.keys[BaseWorld.Access.RED],
        operation='one', link=link.id, logo=LOGO, ids=ids)), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    done, errors = await asyncio.wait_for(node.communicate(), 60)

    assert errors.decode() == ''
    page = json.loads(done)
    assert len(page['parts']) >= MIN_PARTS and len({request['path'].split('?')[0] for request in page['asked']}) >= MIN_ADDRESSES
    assert [request for request in page['asked'] if request.get('status') != 200] == []
    assert [request['path'] for request in page['asked'] if not request['path'].startswith(('/api/v2/', '/debrief/'))] == []
    assert page['told'] == []
    assert page['showCommandModal'] and page['command'] == link.display['command']
    assert (page['commandOutput']['stdout'], page['commandOutput']['stderr']) == ('root', 'a warning')
    assert [agent['paw'] for agent in page['agents']] == [link.paw]
    assert [operation['id'] for operation in page['operations']] == ['one']
    assert page['reportSections'] and page['topoData']['hosts']
    assert page['logoFilename'] == 'own.png' and page['logos'] == ['own.png']
    assert [os.path.splitext(name)[1] for name in page['saved']] == ['.pdf', '.json']
