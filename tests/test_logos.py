"""Which files the plugin takes as a logo, and which logos a report can have, asked through the routes of Caldera."""
from pathlib import Path

import aiohttp
import pytest

from app.utility.base_world import BaseWorld
from plugins.debrief.app.debrief_gui import DebriefGui

PLUGIN = Path(__file__).resolve().parent.parent
PLACE = '/api/v2/plugins/debrief/'
PICTURE = (PLUGIN / 'static' / 'img' / 'caldera.png').read_bytes()
LOGO = 'logo.png'
MOST = DebriefGui._MAX_LOGO_SIZE


@pytest.fixture
def plugin(caldera):
    """Asks the plugin as the page does -> status and answer. `files` holds the folder of the plugin in this test."""
    class Asked:
        files = Path('plugins', 'debrief')

        async def ask(self, method, route, **options):
            async with caldera.client.request(method, PLACE + route, headers=caldera.keys[BaseWorld.Access.RED], **options) as answer:
                return answer.status, await answer.json()

        async def upload(self, name, content=PICTURE):
            form = aiohttp.FormData(quote_fields=False)  # else it writes another name than a browser
            form.add_field('header-logo', content, filename=name)
            return await self.ask('POST', 'logo', data=form)

        async def report(self, **logo):
            return await self.ask('POST', 'pdf', json={'operations': ['one'], 'graphs': {}, 'report-sections': [], **logo})

        def written(self):
            return {path.relative_to(self.files).as_posix() for folder in ('downloads', 'uploads') for path in (self.files / folder).rglob('*') if path.is_file()}
    return Asked()


@pytest.mark.parametrize('name, content', [
    (LOGO, PICTURE.ljust(MOST + 1)), ('logo.html', PICTURE), ('logo.png.html', PICTURE), ('logo', PICTURE), ('.png', PICTURE), ('#', PICTURE),
], ids=['too large', 'other ending', 'two endings', 'no ending', 'only an ending', 'no name'])
async def test_what_is_no_logo_is_refused_and_leaves_nothing(plugin, name, content):
    before = plugin.written()

    status, answer = await plugin.upload(name, content)

    assert status == 400 and answer['error']
    assert plugin.written() == before


@pytest.mark.parametrize('name', [LOGO, 'LOGO.PNG', '.logo.png', 'my logo (1).png', 'folder/logo.png'])
async def test_a_logo_that_is_taken_is_in_the_list_and_in_the_report(plugin, caldera, name):
    await caldera.run('one', b'root', BaseWorld.Access.RED)
    before = plugin.written()

    status, answer = await plugin.upload(name)

    assert status == 200
    assert plugin.written() - before == {f'uploads/header-logos/{answer["filename"]}'}
    assert await plugin.ask('GET', 'logos') == (200, {'logos': [answer['filename']]})
    assert (await plugin.report(**{'header-logo': answer['filename']}))[0] == 200


@pytest.mark.parametrize('ending', sorted(DebriefGui._ALLOWED_LOGO_EXTENSIONS))
async def test_a_logo_can_have_each_ending_and_the_largest_size(plugin, ending):
    status, answer = await plugin.upload(f'logo{ending}', PICTURE.ljust(MOST))

    assert (status, answer) == (200, {'filename': f'logo{ending}'})
    assert (plugin.files / 'uploads' / 'header-logos' / answer['filename']).stat().st_size == MOST


async def test_a_report_takes_only_a_logo_of_the_list(plugin, caldera):
    await caldera.run('one', b'root', BaseWorld.Access.RED)
    logos = plugin.files / 'uploads' / 'header-logos'
    (logos / 'other').mkdir()
    for path in (LOGO, '.hidden.png', f'other/{LOGO}'):
        (logos / path).write_bytes(PICTURE)
    before = plugin.written()
    not_listed = ['gone.png', '.hidden.png', 'other', f'other/{LOGO}', f'./{LOGO}', str(PLUGIN / 'static' / 'img' / 'caldera.png'),
                  5, True, [LOGO], {LOGO: LOGO}]

    refused = [(value, *await plugin.report(**{'header-logo': value})) for value in not_listed]
    taken = [await plugin.report(**logo) for logo in ({}, {'header-logo': None}, {'header-logo': ''}, {'header-logo': LOGO})]

    assert [each for each in refused if each[1] != 400 or not each[2]['error']] == []
    assert [status for status, _ in taken] == [200] * len(taken)
    assert plugin.written() == before
