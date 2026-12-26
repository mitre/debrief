"""Tests for DebriefGui.graph and DebriefGui.topology: only operations the caller's access matches are used."""
import pytest
from unittest.mock import AsyncMock, MagicMock

from aiohttp.test_utils import make_mocked_request

from app.utility.base_world import BaseWorld
from plugins.debrief.app.debrief_gui import DebriefGui
from plugins.debrief.app.debrief_svc import DebriefService


OWN_ACCESS = [BaseWorld.Access.BLUE, BaseWorld.Access.APP]
OTHER_ACCESS = [BaseWorld.Access.RED, BaseWorld.Access.APP]

# (handler, query prefix) for every graph type and for topology
ROUTES = [
    ('graph', 'type=steps&'),
    ('graph', 'type=attackpath&'),
    ('graph', 'type=fact&'),
    ('graph', 'type=tactic&'),
    ('graph', 'type=technique&'),
    ('topology', ''),
]
ROUTE_IDS = ['graph-steps', 'graph-attackpath', 'graph-fact', 'graph-tactic', 'graph-technique', 'topology']

# Values that only appear in a response built from the given operation
BLUE_OP_MARKERS = ('blue-operation-1', 'blue-host-1', 'bluepaw1')
RED_OP_MARKERS = ('red-operation-1', 'red-host-1', 'redpaw1')


def _locate(operations):
    """Stand-in for data_svc.locate: a tuple criterion matches any of its values, any other value must be equal."""
    async def locate(object_name, match=None):
        assert object_name == 'operations'
        return [op for op in operations
                if all(getattr(op, k) in v if isinstance(v, tuple) else getattr(op, k) == v
                       for k, v in (match or {}).items())]
    return locate


def _operation(make_operation, make_agent, make_link, prefix, access):
    agent = make_agent(paw=f'{prefix}paw1', host=f'{prefix}-host-1', unique=f'{prefix}agent1')
    operation = make_operation(name=f'{prefix}-operation-1', op_id=f'{prefix}-op-1', agents=[agent],
                               chain=[make_link(paw=agent.paw, unique=f'{prefix}link1')])
    operation.access = access
    return operation


@pytest.fixture
def gui(mock_services, make_operation, make_agent, make_link):
    operations = [_operation(make_operation, make_agent, make_link, 'blue', BaseWorld.Access.BLUE),
                  _operation(make_operation, make_agent, make_link, 'red', BaseWorld.Access.RED)]
    mock_services['data_svc'].locate = AsyncMock(side_effect=_locate(operations))
    gui = DebriefGui.__new__(DebriefGui)
    gui.services = mock_services
    gui.auth_svc = mock_services['auth_svc']
    gui.data_svc = mock_services['data_svc']
    gui.debrief_svc = DebriefService(mock_services)
    gui.log = MagicMock()
    return gui


async def _call(gui, handler, query, op_ids, access):
    gui.auth_svc.get_permissions = AsyncMock(return_value=access)
    request = make_mocked_request('GET', f'/api/v2/plugins/debrief/{handler}?{query}operations={op_ids}')
    response = await getattr(gui, handler)(request)
    return response.status, response.text


def _mentions(text, markers):
    return any(marker in text for marker in markers)


class TestGraphAndTopologyScope:
    @pytest.mark.parametrize('handler,query', ROUTES, ids=ROUTE_IDS)
    async def test_caller_gets_own_operation(self, gui, handler, query):
        status, text = await _call(gui, handler, query, 'blue-op-1', OWN_ACCESS)
        assert status == 200
        assert _mentions(text, BLUE_OP_MARKERS)

    @pytest.mark.parametrize('handler,query', ROUTES, ids=ROUTE_IDS)
    async def test_operation_with_other_access_is_treated_as_unknown(self, gui, handler, query):
        listed = await _call(gui, handler, query, 'blue-op-1', OTHER_ACCESS)
        unknown = await _call(gui, handler, query, 'no-such-op', OTHER_ACCESS)
        assert listed == unknown
        assert not _mentions(listed[1], BLUE_OP_MARKERS)

    @pytest.mark.parametrize('handler,query', ROUTES, ids=ROUTE_IDS)
    async def test_mixed_request_uses_only_matching_operations(self, gui, handler, query):
        status, text = await _call(gui, handler, query, 'blue-op-1,red-op-1', OTHER_ACCESS)
        assert status == 200
        assert _mentions(text, RED_OP_MARKERS)
        assert not _mentions(text, BLUE_OP_MARKERS)

    @pytest.mark.parametrize('handler,query', ROUTES, ids=ROUTE_IDS)
    async def test_caller_without_access_gets_no_operation(self, gui, handler, query):
        status, text = await _call(gui, handler, query, 'blue-op-1,red-op-1', [])
        assert status == 200
        assert not _mentions(text, BLUE_OP_MARKERS + RED_OP_MARKERS)
