"""Where the plugin answers, and which addresses its code and its page ask.

The tests find the addresses that are served in the router of Caldera and those that are asked in the files of the plugin, so a new one is
covered without a change here.
"""
import re

from pathlib import Path

import aiohttp
import pytest

from aiohttp.test_utils import make_mocked_request

from app.utility.base_service import BaseService
from app.utility.base_world import BaseWorld

PLUGIN = Path(__file__).resolve().parent.parent
API, PLACE = '/api/v2/', '/api/v2/plugins/debrief/'
# Where the addresses were before, with the one of a page that the plugin no longer has
PLACE_BEFORE, PAGE_BEFORE = '/plugin/debrief/', 'gui'
RED, BLUE = BaseWorld.Access.RED, BaseWorld.Access.BLUE
LOGO = 'logo.png'

# Files in which nothing asks the server. The other tests notice a wrong address by themselves, but those for a browser are run by hand.
NOT_ASKING = {'docs', 'downloads', 'uploads', 'tests', 'node_modules'}
ASKING = {'tests/e2e'}
KINDS = {'.py', '.vue', '.js', '.html', '.css', '.md'}
# What a program asks of Caldera, wherever it stands: also behind the name of a server, `http://localhost:8888/api/`. Behind a `#` the page finds it.
ASKED_FIRST = r'(?=/(?:api|plugins?|file)/)'
SERVER = rf"""(?:https?:)?//[^/\s'"`]+{ASKED_FIRST}"""
# An address in quotes, after the call that tells how it is asked, if there is one: `$api.post(`, `apiV2('POST', ` or `fetch(`. The page fills in
# the server (`*`), and the tests for a browser put `**` for it. One letter is no address, but the end of a pattern like /"/g.
ADDRESS = re.compile(rf"""(?:\$api\.(\w+)\(\s*|\w+\(\s*['"]([A-Z]+)['"],\s*|\b(fetch)\(\s*)?(?:(?:['"`]|url\()(?:\*{{0,2}}|{SERVER})"""
                     rf"""|{SERVER}|(?<![A-Za-z_.#-]){ASKED_FIRST})((?:/[A-Za-z]{{2}}|plugin/|api/)[^'"`\s)]*)""")
FILLED_IN = re.compile(r'\$\{[^{}]*\}')  # by the page, so it can be anything
# Counted on the day this test was written; lower one only with a reason
MIN_ROUTES = 9
MIN_FILES = 4
MIN_ASKED = 58


def _routes():
    """(method, address) of each route of the plugin. The folders with files that everybody may read are no routes."""
    return sorted((method, route.resource.canonical) for route in BaseService.get_service('app_svc').plugin_routes
                  if hasattr(route.resource, 'add_route') for method in (('GET', 'POST') if route.method == '*' else [route.method]))


async def _ask(caldera, method, address, headers, operations=()):
    """Asks for these operations as the page does -> status and text."""
    body = dict(json={'operations': list(operations), 'graphs': {}, 'report-sections': ['steps-table']})
    if address.endswith('/logo'):
        form = aiohttp.FormData()
        form.add_field('header-logo', (PLUGIN / 'static' / 'img' / 'caldera.png').read_bytes(), filename=LOGO)
        body = dict(data=form)
    async with caldera.client.request(method, address, headers=headers, params=dict(operations=','.join(operations), type='steps'),
                                      allow_redirects=False, **({} if method == 'GET' else body)) as answer:
        return answer.status, await answer.text()


def _written():
    return [path.name for folder in ('downloads', 'uploads/header-logos') for path in Path('plugins/debrief', folder).iterdir()]


async def test_every_route_is_in_the_place_that_the_api_has_for_the_plugin(caldera):
    routes = _routes()

    assert len(routes) >= MIN_ROUTES
    assert [address for _, address in routes if not address.startswith(PLACE)] == []


@pytest.mark.parametrize('headers', [{}, dict(KEY='wrong')], ids=['no login', 'wrong key'])
async def test_no_route_answers_without_a_login(caldera, headers):
    await caldera.run('one', b'root', RED)

    assert {route: status for route in _routes() if (status := (await _ask(caldera, *route, headers, ['one']))[0]) != 401} == {}
    assert _written() == []


async def test_nothing_answers_where_the_routes_were_before(caldera):
    await caldera.run('one', b'root', RED)
    before = {address.replace(PLACE, PLACE_BEFORE) for _, address in _routes()} | {PLACE_BEFORE + PAGE_BEFORE}

    answers = {(method, address): (await _ask(caldera, method, address, caldera.keys[RED], ['one']))[0]
               for method in ('GET', 'POST', 'PUT', 'DELETE') for address in before}

    assert {route: status for route, status in answers.items() if status != 404} == {}
    assert _written() == []


async def test_null_stands_for_an_empty_list(caldera):
    """As before: a program that leaves the choice of sections open gets the summary."""
    await caldera.run('one', b'root', RED)

    async with caldera.client.post(PLACE + 'pdf', headers=caldera.keys[RED],
                                   json={'operations': ['one'], 'graphs': None, 'report-sections': None}) as answer:
        assert answer.status == 200 and 'one' in (await answer.json())['filename']


def _asked():
    """(file, method, address) of each address in the plugin's code and texts, on its page and in its tests for a browser. No method: the file does
    not tell."""
    for path in PLUGIN.rglob('*'):
        file = path.relative_to(PLUGIN)
        if path.suffix in KINDS and (file.parts[0] not in NOT_ASKING or '/'.join(file.parts[:2]) in ASKING):
            for api_method, method, fetch, address in ADDRESS.findall(FILLED_IN.sub('*', path.read_text(encoding='utf-8'))):
                yield file.as_posix(), api_method.upper() or method or 'GET' * bool(fetch), address.split('?')[0].replace('**', '')


async def _is_served(caldera, method, path):
    """Whether Caldera's API answers this, or a file is there. Its older addresses do not count, and neither does the page that it
    shows for every address that it does not know."""
    folders = {info['prefix']: info['directory'] for resource in {route.resource for route in BaseService.get_service('app_svc').plugin_routes}
               if 'directory' in (info := resource.get_info())}
    for prefix, folder in folders.items():
        if path == prefix or path.startswith(prefix + '/'):
            return path == prefix or '*' in path or (folder / path.removeprefix(prefix + '/')).is_file()
    matches = [await caldera.router.resolve(make_mocked_request(way, path)) for way in ([method] if method else ('GET', 'POST'))]
    return path.startswith(API) and any(match.http_exception is None for match in matches)


async def test_every_address_that_the_plugin_asks_is_served(caldera):
    asked = sorted(set(_asked()))

    assert len({file for file, *_ in asked}) >= MIN_FILES and len(asked) >= MIN_ASKED
    assert [each for each in asked if not await _is_served(caldera, *each[1:])] == []
