"""The script of the page asks the server for the graphs that the page shows, and for no other. Runs the script with node."""
import json
import os
import re
import shutil
import subprocess

import pytest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(PLUGIN, 'static', 'js')
MIN_GRAPHS = 4

# Stands in for the browser: the page holds only the elements whose ids are given
RUN = """
const { readFileSync } = require('fs');
const [d3File, script, ...ids] = process.argv.slice(1);
const found = (id) => ids.includes(id) ? { offsetWidth: 800, append() {} } : null;
global.document = {
  documentElement: {}, getElementById: found, querySelector: (selector) => found(selector.slice(1)),
  querySelectorAll: () => [], getElementsByClassName: () => [],
};
global.fetch = (address) => {
  const type = new URL(address, 'http://caldera').searchParams.get('type');
  if (type) console.log(type);
  return new Promise(() => {});
};
global.d3 = require(d3File);
require('vm').runInThisContext(readFileSync(script, 'utf8') + ';updateReportGraph(["operation"])');
"""


@pytest.mark.skipif(not shutil.which('node'), reason='needs node')
def test_page_asks_for_the_graphs_it_shows():
    with open(os.path.join(PLUGIN, 'gui', 'views', 'debrief.vue'), encoding='utf-8') as f:
        page = f.read()
    ids = re.findall(r'#([\w-]+)', page[page.index('<template'):page.index('</template>')])
    shown = [match[1] for match in (re.fullmatch(r'debrief-(\w+)-svg', id_) for id_ in ids) if match]

    files = [os.path.join(SCRIPTS, name) for name in ('d3.v4.min.js', 'graph.js')]
    done = subprocess.run(['node', '-e', RUN, *files, *ids], capture_output=True, text=True, timeout=60)

    assert done.stderr == ''
    assert len(shown) >= MIN_GRAPHS
    assert sorted(done.stdout.split()) == sorted(shown)


# Stands in for the browser. Some pictures are not there, in several ways. Prints the icons that the page then has, the errors that nobody
# took care of, and the kind of the icon for each thing that a graph can hold.
PICTURES = """
const { readFileSync } = require('fs');
const icons = {}, lost = [];
const node = (tag) => ({ tag, classList: { add() {} }, cloneNode() { return { tag: this.tag }; } });
process.on('unhandledRejection', (error) => lost.push(String(error)));
console.error = () => {};
global.CSS = { escape: (text) => text };
global.document = { getElementById: (id) => (id === 'images' ? { append(icon) { icons[icon.id] = icon; } } : icons[id] ?? null), createElementNS: (_, tag) => node(tag) };
global.DOMParser = class { parseFromString(text) { return { body: { firstChild: text.startsWith('<svg') ? node('picture') : node('an error') } }; } };
const missing = process.argv.slice(2);
global.fetch = async (address) => {
  if (!missing.some((name) => address.endsWith(`/${name}.svg`))) return { ok: true, text: async () => '<svg/>' };
  if (missing.indexOf(address.split('/').pop().replace('.svg', '')) % 2) throw new TypeError('no answer');
  return { ok: false, status: 404, text: async () => '404: Not Found' };
};
require('vm').runInThisContext(readFileSync(process.argv[1], 'utf8'));
(async () => {
  getImages();
  await new Promise((done) => setTimeout(done, 20));
  const drawn = Object.keys(global().GRAPH_IMAGE_URLS).flatMap((name) => [{ type: name, img: name }, { type: name, img: 'nobody has this' }, { type: 'nor this', img: name }])
    .map((thing) => cloneImgIcon(thing).tag);
  console.log(JSON.stringify({ icons: Object.values(icons).map(({ tag }) => tag), lost, drawn }));
})();
"""


@pytest.mark.skipif(not shutil.which('node'), reason='needs node')
@pytest.mark.parametrize('missing', [[], ['linux', 'windows'], ['unknown'], ['unknown', 'linux', 'star', 'link']], ids=lambda names: ', '.join(names) or 'none')
def test_a_missing_picture_stops_no_graph(missing):
    """Each thing gets its picture, or the one for unknown things, or an empty one."""
    done = subprocess.run(['node', '-e', PICTURES, os.path.join(SCRIPTS, 'graph.js'), *missing], capture_output=True, text=True, timeout=60)
    assert done.stderr == ''
    page = json.loads(done.stdout)
    assert page['lost'] == [] and set(page['icons']) == {'picture'}
    assert set(page['drawn']) == ({'picture', 'svg'} if 'unknown' in missing else {'picture'})
