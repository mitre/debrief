"""download_pdf must leave no saved SVG in the shared downloads directory once
it returns, so a following report collects only the files that are present.

Fix test: a request that fails while saving one picture returns an error and
leaves nothing behind, and the glob that the next report uses to collect
graphs finds none of the failed request's files.

Type test: on *every* way download_pdf can exit (a save failure, a build
failure, the no-operations branch, and success) the downloads directory ends
with no leftover picture files. The subjects are the handler's own exit paths,
found by driving the handler, not a hand-picked single case.
"""
import base64
import glob
import os

import pytest
from unittest.mock import AsyncMock, MagicMock

from types import SimpleNamespace

from plugins.debrief.app.debrief_gui import DebriefGui  # noqa: F401 (import proves the module loads)

# The downloads directory the handler writes to and reads back. debrief_gui.py
# still spells this path inline in _save_svgs / _clean_downloads / _build_pdf
# (an existing deviation from "one source", reported, not reworked here); this
# test keeps a single copy. The success assertion in
# test_following_report_collects_only_present_files is the positive control that
# this really is the directory the code uses, so a wrong copy cannot pass green.
DOWNLOADS_REL = os.path.join('plugins', 'debrief', 'downloads')


class _Request:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def _b64(text):
    return base64.b64encode(text.encode()).decode()


def _collected_by_next_report():
    """Exactly what _build_pdf collects for a following report: every .svg left
    in the downloads directory (debrief_gui.py _build_pdf, the graph_files loop)."""
    return sorted(os.path.basename(f) for f in glob.glob(os.path.join(DOWNLOADS_REL, '*.svg')))


def _leftover_pictures():
    files = glob.glob(os.path.join(DOWNLOADS_REL, '*.svg'))
    files += glob.glob(os.path.join(DOWNLOADS_REL, '*.png'))
    return sorted(os.path.basename(f) for f in files)


@pytest.fixture
def gui_in_workdir(tmp_path, monkeypatch):
    """A DebriefGui whose heavy collaborators are stubbed, running in a scratch
    cwd that has an empty plugins/debrief/downloads directory."""
    downloads = tmp_path / DOWNLOADS_REL
    downloads.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)

    gui = DebriefGui.__new__(DebriefGui)
    gui.log = MagicMock()
    gui.uploads_dir = str(tmp_path / 'plugins' / 'debrief' / 'uploads')
    gui.report_section_modules = {}
    gui.report_section_names = []

    op = SimpleNamespace(id='op-A', name='Alpha')
    gui.data_svc = AsyncMock()
    gui.data_svc.locate = AsyncMock(return_value=[op])
    gui.auth_svc = AsyncMock()
    gui.auth_svc.get_permissions = AsyncMock(return_value=[])

    # Not under test here: keep them inert so only _save_svgs/_clean_downloads run for real.
    gui._get_runtime_agents = MagicMock(return_value=[])
    gui._load_report_sections = MagicMock()
    gui._build_pdf = AsyncMock(return_value='PDF-OK')
    return gui, op


class TestDownloadPdfFailedSave:
    async def test_failed_save_leaves_no_files(self, gui_in_workdir):
        gui, _op = gui_in_workdir
        # First picture is valid (written to disk), second is not valid base64 and
        # makes the save raise part-way through, after the first file is on disk.
        payload = {
            'graphs': {'topology': _b64('op-a-graph'), 'attackpath': 'A'},
            'operations': ['op-A'],
            'report-sections': ['steps-table'],
        }
        resp = await gui.download_pdf(_Request(payload))

        # The caller is told it failed...
        assert resp.status == 500
        # ...and nothing is left in the shared directory,
        assert _leftover_pictures() == []
        # so the next report's collection step finds none of the failed request's files.
        assert 'topology.svg' not in _collected_by_next_report()

    async def test_following_report_collects_only_present_files(self, gui_in_workdir):
        gui, _op = gui_in_workdir

        # A first request fails while saving a picture.
        await gui.download_pdf(_Request({
            'graphs': {'topology': _b64('op-a-graph'), 'attackpath': 'A'},
            'operations': ['op-A'],
            'report-sections': ['steps-table'],
        }))

        # A second, normal request; record what _build_pdf would collect at build time.
        seen = {}

        async def record_build(*_args, **_kwargs):
            seen['graphs'] = _collected_by_next_report()
            return 'PDF-OK'

        gui._build_pdf = AsyncMock(side_effect=record_build)
        resp = await gui.download_pdf(_Request({
            'graphs': {'attackpath': _b64('op-b-map')},
            'operations': ['op-A'],
            'report-sections': ['steps-table'],
        }))

        assert resp.status == 200
        assert 'attackpath.svg' in seen['graphs']          # the second request's own picture is there
        assert 'topology.svg' not in seen['graphs']         # the failed request's file is not collected


class TestDownloadPdfCleanupEveryExit:
    """Type test: download_pdf clears the downloads directory on every exit path."""

    async def _run(self, gui, payload):
        try:
            resp = await gui.download_pdf(_Request(payload))
            return getattr(resp, 'status', None)
        except Exception:
            # An uncaught error is itself a failed exit path; the cleanup rule
            # must still hold, which the leftover assertion below checks.
            return 'raised'

    async def test_cleans_on_every_exit_path(self, gui_in_workdir):
        gui, _op = gui_in_workdir
        good_graphs = {'g1': _b64('one'), 'g2': _b64('two')}

        # Build the matrix of exit paths by driving the handler, not by listing bugs.
        scenarios = {}

        # 1. save fails on a bad picture (valid one written first)
        scenarios['save-fails'] = {
            'graphs': {'g1': _b64('one'), 'bad': 'A'},
            'operations': ['op-A'], 'report-sections': ['steps-table'],
        }
        # 2. the build step raises after the pictures are saved
        gui_build_raises = AsyncMock(side_effect=RuntimeError('build boom'))
        # 3. no operations selected -> 400 branch
        scenarios['no-operations'] = {
            'graphs': dict(good_graphs), 'operations': [], 'report-sections': ['steps-table'],
        }
        # 4. a normal, successful report
        scenarios['success'] = {
            'graphs': dict(good_graphs), 'operations': ['op-A'], 'report-sections': ['steps-table'],
        }

        exercised = 0

        for name, payload in scenarios.items():
            # reset the directory between scenarios
            for f in glob.glob(os.path.join(DOWNLOADS_REL, '*')):
                os.remove(f)
            await self._run(gui, payload)
            assert _leftover_pictures() == [], f'{name} left files behind: {_leftover_pictures()}'
            exercised += 1

        # the build-fails path uses a different _build_pdf, run it on its own
        for f in glob.glob(os.path.join(DOWNLOADS_REL, '*')):
            os.remove(f)
        gui._build_pdf = gui_build_raises
        await self._run(gui, {
            'graphs': dict(good_graphs), 'operations': ['op-A'], 'report-sections': ['steps-table'],
        })
        assert _leftover_pictures() == [], f'build-fails left files behind: {_leftover_pictures()}'
        exercised += 1

        # Floor: the four exit paths of download_pdf (save raises, build raises,
        # no-operations, success). Lower only with a written reason.
        assert exercised >= 4
