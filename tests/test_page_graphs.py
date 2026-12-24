"""The script of the page asks the server for the graphs that the page shows, and for no other. Runs the script with node."""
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
