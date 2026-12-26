"""Tests for hook.py — plugin registration, and a start that downloads nothing."""
import asyncio
import gc
import importlib
import os
import socket
import sys
import weakref
from pathlib import Path

import pytest
from unittest.mock import MagicMock, patch

import plugins.debrief.hook as hook
from plugins.debrief.attack_mapper import CACHE_PATH


class TestHookMetadata:
    def test_name(self):
        assert hook.name == 'Debrief'

    def test_description(self):
        assert hook.description == 'Operation debrief functionality'

    def test_address(self):
        # Caldera shows gui/views/debrief.vue; the plugin has no older page of its own
        assert hook.address is None

    def test_access(self):
        # Access should be RED
        assert hook.access is not None


class TestEnable:
    @pytest.mark.asyncio
    async def test_enable_registers_routes(self):
        mock_app = MagicMock()
        mock_router = MagicMock()
        mock_app.router = mock_router

        app_svc = MagicMock()
        app_svc.application = mock_app

        services = {
            'app_svc': app_svc,
            'auth_svc': MagicMock(),
            'data_svc': MagicMock(),
            'file_svc': MagicMock(),
            'knowledge_svc': MagicMock(),
        }

        with patch('plugins.debrief.hook.BaseWorld') as mock_bw, \
             patch('plugins.debrief.hook.DebriefGui') as mock_gui_cls:
            mock_bw.strip_yml.return_value = [{}]
            mock_gui_instance = MagicMock()
            mock_gui_cls.return_value = mock_gui_instance

            await hook.enable(services)

            # Check routes registered
            assert mock_router.add_route.call_count >= 7
            assert mock_router.add_static.call_count >= 2

    @pytest.mark.asyncio
    async def test_enable_applies_config(self):
        mock_app = MagicMock()
        mock_app.router = MagicMock()
        app_svc = MagicMock()
        app_svc.application = mock_app

        services = {
            'app_svc': app_svc,
            'auth_svc': MagicMock(),
            'data_svc': MagicMock(),
            'file_svc': MagicMock(),
            'knowledge_svc': MagicMock(),
        }

        with patch('plugins.debrief.hook.BaseWorld') as mock_bw, \
             patch('plugins.debrief.hook.DebriefGui'):
            mock_bw.strip_yml.return_value = [{}]
            await hook.enable(services)
            mock_bw.apply_config.assert_called_once_with(
                'debrief', mock_bw.strip_yml.return_value[0])


class TestStartDownloadsNothing:
    """`live` promises it, because then a web page can turn the plugin on."""

    @pytest.fixture
    def asked(self, monkeypatch):
        """The addresses that were asked for, by any library: each of them looks up a name or connects."""
        asked = []

        def refuse(*args, **kwargs):
            asked.append(args)
            raise OSError('no network in this test')
        monkeypatch.setattr(socket, 'getaddrinfo', refuse)
        monkeypatch.setattr(socket.socket, 'connect', refuse)
        monkeypatch.setattr(socket.socket, 'connect_ex', refuse)
        return asked

    @pytest.mark.asyncio
    @pytest.mark.parametrize('present', [True, False])
    async def test_whether_the_attack_file_is_there_or_not(self, asked, tmp_path, monkeypatch, present):
        path = tmp_path / 'attack.json'
        if present:
            path.write_text('{}')
        for module in ('plugins.debrief.hook', 'plugins.debrief.attack_mapper'):
            monkeypatch.setattr(module + '.CACHE_PATH', str(path))
        others = asyncio.all_tasks()
        with patch.object(hook, 'DebriefGui'), patch.object(hook, 'BaseWorld'), patch.object(hook.log, 'warning') as warning:
            await hook.enable(dict(app_svc=MagicMock()))
            await asyncio.gather(*(asyncio.all_tasks() - others), return_exceptions=True)
        assert asked == []
        assert path.exists() is present
        assert warning.called is not present

    def test_the_attack_file_comes_with_the_plugin(self):
        assert os.path.getsize(CACHE_PATH) > 0


class TestReloadLeavesNothing:
    """`live` promises a reload. The old code has to go then, and with it the ATT&CK data that it has read."""

    @staticmethod
    def _names():
        return [name for name in sys.modules if name == 'plugins.debrief' or name.startswith('plugins.debrief.')]

    def test_no_class_or_function_of_the_old_code_is_kept(self):
        import plugins
        loaded, package = {name: sys.modules.pop(name) for name in self._names()}, plugins.debrief
        folder, old = Path(hook.__file__).parent, {}
        paths = [path.relative_to(folder) for path in folder.rglob('*.py')]
        try:
            for path in [path for path in paths if path.parts[0] != 'tests']:
                module = importlib.import_module('.'.join(('plugins.debrief', *path.with_suffix('').parts)))
                old.update({'%s.%s' % (module.__name__, name): weakref.ref(thing) for name, thing in vars(module).items()
                            if getattr(thing, '__module__', None) == module.__name__ and callable(thing)})
            del module
        finally:
            for name in self._names():
                del sys.modules[name]
            sys.modules.update(loaded)
            plugins.debrief = package
        gc.collect()
        assert len(old) >= 30 and 'plugins.debrief.attack_mapper.Attack18Map' in old
        assert [name for name, thing in old.items() if thing() is not None] == []
