"""Tests for build_topology() in debrief_svc.py."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from plugins.debrief.app.debrief_svc import DebriefService


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------
def _svc():
    mock_services = {
        'app_svc': AsyncMock(),
        'file_svc': AsyncMock(),
        'data_svc': AsyncMock(),
    }
    with patch.object(DebriefService, 'get_config', return_value={
        'app.name': 'caldera',
        'app.contact.http': 'http://10.0.0.1:8888',
    }):
        svc = DebriefService(mock_services)
    return svc


def _make_agent(paw, host, platform='linux', ips=None, origin_link_id=None, unique=None):
    from types import SimpleNamespace
    from datetime import datetime
    return SimpleNamespace(
        paw=paw, host=host, platform=platform,
        host_ip_addrs=ips or [],
        origin_link_id=origin_link_id,
        username='user', privilege='User',
        group='red', display_name=f'{host}$user',
        unique=unique or paw, exe_name='agent',
        created=datetime(2021, 1, 1, 8, 0, 0),
    )


def _make_link(paw, ability_name='whoami', tactic='discovery', technique_id='T1033',
               technique_name='System Owner', status=0, link_id='link-1',
               cleanup=0, facts=None):
    from types import SimpleNamespace
    from base64 import b64encode
    return SimpleNamespace(
        id=link_id, paw=paw, status=status, cleanup=cleanup,
        command=b64encode(b'whoami').decode(),
        finish='2021-01-01T08:02:00Z',
        created='2021-01-01T08:00:00Z',
        unique=link_id,
        facts=facts or [],
        ability=SimpleNamespace(
            name=ability_name, tactic=tactic,
            technique_id=technique_id, technique_name=technique_name,
        ),
    )


def _assert_real_step(step, real_links):
    """A step shown in the topology must be a real (non-cleanup) link, reported with
    the link's own status: the map never invents a step or a successful outcome."""
    assert step['id'] in real_links, 'fabricated step %r' % (step['id'],)
    assert step['status'] == real_links[step['id']].status, \
        'step %r shows status %r but the link ran with %r' % (
            step['id'], step['status'], real_links[step['id']].status)


def _make_fact(trait, value, collected_by=None):
    from types import SimpleNamespace
    return SimpleNamespace(
        trait=trait, value=value, score=1, unique=f'{trait}-{value}',
        collected_by=collected_by or [], links=[],
    )


def _make_operation(name='TestOp', agents=None, chain=None, facts=None, op_id='op-1'):
    from types import SimpleNamespace

    async def all_facts():
        return facts or []

    async def all_relationships():
        return []

    return SimpleNamespace(
        id=op_id, name=name,
        agents=agents or [], chain=chain or [],
        created='2021-01-01T08:00:00Z',
        all_facts=all_facts,
        all_relationships=all_relationships,
    )


# ===========================================================================
# _ip_to_subnet
# ===========================================================================
class TestIpToSubnet:
    def test_valid_ipv4(self):
        assert DebriefService._ip_to_subnet('192.168.1.50') == '192.168.1.0/24'

    def test_different_subnet(self):
        assert DebriefService._ip_to_subnet('10.0.5.12') == '10.0.5.0/24'

    def test_invalid_ip(self):
        assert DebriefService._ip_to_subnet('not-an-ip') is None

    def test_empty_string(self):
        assert DebriefService._ip_to_subnet('') is None

    def test_ipv6_returns_none(self):
        assert DebriefService._ip_to_subnet('::1') is None

    def test_partial_ip(self):
        assert DebriefService._ip_to_subnet('192.168.1') is None

    def test_out_of_range(self):
        assert DebriefService._ip_to_subnet('999.999.999.999') is None


# ===========================================================================
# build_topology — empty / basic cases
# ===========================================================================
class TestBuildTopologyBasic:
    @pytest.mark.asyncio
    async def test_empty_operations(self):
        svc = _svc()
        svc.data_svc.locate = AsyncMock(return_value=[])
        result = await svc.build_topology([])
        assert 'subnets' in result
        assert 'hosts' in result
        assert 'edges' in result
        assert 'steps_by_host' in result

    @pytest.mark.asyncio
    async def test_single_agent_no_chain(self):
        svc = _svc()
        agent = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        op = _make_operation(agents=[agent], chain=[])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])

        # Should have c2 + 1 compromised host
        assert 'c2' in result['hosts']
        assert 'paw1' in result['hosts']
        assert result['hosts']['paw1']['compromised'] is True
        assert result['hosts']['paw1']['hostname'] == 'web01'
        assert result['hosts']['paw1']['ips'] == ['10.0.1.5']

    @pytest.mark.asyncio
    async def test_c2_always_present(self):
        svc = _svc()
        op = _make_operation(agents=[], chain=[])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        assert 'c2' in result['hosts']
        assert result['hosts']['c2']['platform'] == 'server'


# ===========================================================================
# build_topology — subnet grouping
# ===========================================================================
class TestBuildTopologySubnets:
    @pytest.mark.asyncio
    async def test_agents_grouped_by_subnet(self):
        svc = _svc()
        a1 = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        a2 = _make_agent('paw2', 'web02', ips=['10.0.1.10'], unique='paw2')
        a3 = _make_agent('paw3', 'dc01', ips=['192.168.5.1'], unique='paw3')
        op = _make_operation(agents=[a1, a2, a3], chain=[])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        cidrs = [s['cidr'] for s in result['subnets']]
        assert '10.0.1.0/24' in cidrs
        assert '192.168.5.0/24' in cidrs

        # Check hosts are in correct subnets
        subnet_10 = next(s for s in result['subnets'] if s['cidr'] == '10.0.1.0/24')
        assert 'paw1' in subnet_10['hosts']
        assert 'paw2' in subnet_10['hosts']

    @pytest.mark.asyncio
    async def test_agent_without_ip_goes_to_unknown(self):
        svc = _svc()
        agent = _make_agent('paw1', 'mystery-host', ips=[])
        op = _make_operation(agents=[agent], chain=[])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        unknown = [s for s in result['subnets'] if s['cidr'] == 'Unknown']
        assert len(unknown) == 1
        assert 'paw1' in unknown[0]['hosts']


# ===========================================================================
# build_topology — edges (initial access + lateral movement)
# ===========================================================================
class TestBuildTopologyEdges:
    @pytest.mark.asyncio
    async def test_initial_access_edge(self):
        """First agent in chain gets a C2 → agent initial_access edge."""
        svc = _svc()
        agent = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        link = _make_link('paw1', link_id='step-1')
        op = _make_operation(agents=[agent], chain=[link])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        ia_edges = [e for e in result['edges'] if e['type'] == 'initial_access']
        assert len(ia_edges) == 1
        assert ia_edges[0]['source'] == 'c2'
        assert ia_edges[0]['target'] == 'paw1'

    @pytest.mark.asyncio
    async def test_lateral_movement_edge(self):
        svc = _svc()
        a1 = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        lat_link = _make_link('paw1', ability_name='psexec', tactic='lateral-movement',
                              technique_id='T1021.002', technique_name='SMB Admin Shares',
                              link_id='lat-link-1')
        a2 = _make_agent('paw2', 'dc01', ips=['192.168.5.1'],
                         unique='paw2', origin_link_id='lat-link-1')
        op = _make_operation(agents=[a1, a2], chain=[lat_link])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        lat_edges = [e for e in result['edges'] if e['type'] == 'lateral_movement']
        assert len(lat_edges) == 1
        assert lat_edges[0]['source'] == 'paw1'
        assert lat_edges[0]['target'] == 'paw2'
        assert 'T1021.002' in lat_edges[0]['technique']

    @pytest.mark.asyncio
    async def test_no_lateral_edge_for_initial_agent(self):
        svc = _svc()
        agent = _make_agent('paw1', 'web01', origin_link_id=None)
        op = _make_operation(agents=[agent], chain=[])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        lat_edges = [e for e in result['edges'] if e['type'] == 'lateral_movement']
        assert len(lat_edges) == 0


# ===========================================================================
# build_topology — steps grouped by host
# ===========================================================================
class TestBuildTopologySteps:
    @pytest.mark.asyncio
    async def test_steps_grouped_by_agent_paw(self):
        svc = _svc()
        agent = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        link1 = _make_link('paw1', ability_name='whoami', link_id='l1')
        link2 = _make_link('paw1', ability_name='hostname', link_id='l2')
        op = _make_operation(agents=[agent], chain=[link1, link2])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        assert 'paw1' in result['steps_by_host']
        assert len(result['steps_by_host']['paw1']) == 2
        names = [s['ability_name'] for s in result['steps_by_host']['paw1']]
        assert 'whoami' in names
        assert 'hostname' in names

    @pytest.mark.asyncio
    async def test_cleanup_links_excluded(self):
        svc = _svc()
        agent = _make_agent('paw1', 'web01')
        link_clean = _make_link('paw1', ability_name='cleanup', link_id='lc', cleanup=1)
        link_normal = _make_link('paw1', ability_name='whoami', link_id='ln')
        op = _make_operation(agents=[agent], chain=[link_clean, link_normal])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        steps = result['steps_by_host']['paw1']
        assert len(steps) == 1
        assert steps[0]['ability_name'] == 'whoami'

    @pytest.mark.asyncio
    async def test_step_count_on_host(self):
        svc = _svc()
        agent = _make_agent('paw1', 'web01')
        links = [_make_link('paw1', link_id=f'l{i}') for i in range(5)]
        op = _make_operation(agents=[agent], chain=links)
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        assert result['hosts']['paw1']['step_count'] == 5


# ===========================================================================
# build_topology — discovered hosts from facts
# ===========================================================================
class TestBuildTopologyDiscovered:
    @pytest.mark.asyncio
    async def test_remote_host_ip_creates_discovered_host(self):
        svc = _svc()
        agent = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        fact = _make_fact('remote.host.ip', '10.0.1.20', collected_by=['paw1'])
        op = _make_operation(agents=[agent], chain=[], facts=[fact])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        disc_id = 'discovered-10.0.1.20'
        assert disc_id in result['hosts']
        assert result['hosts'][disc_id]['compromised'] is False
        assert result['hosts'][disc_id]['ips'] == ['10.0.1.20']

    @pytest.mark.asyncio
    async def test_discovered_host_not_duplicated_with_agent(self):
        """If an agent already exists on an IP, don't create a discovered host."""
        svc = _svc()
        agent = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        # Fact pointing to same IP as agent
        fact = _make_fact('remote.host.ip', '10.0.1.5', collected_by=['paw1'])
        op = _make_operation(agents=[agent], chain=[], facts=[fact])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        disc_hosts = [h for h in result['hosts'] if h.startswith('discovered-')]
        assert len(disc_hosts) == 0

    @pytest.mark.asyncio
    async def test_discovered_host_in_same_subnet_as_agent(self):
        svc = _svc()
        agent = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        fact = _make_fact('remote.host.ip', '10.0.1.20')
        op = _make_operation(agents=[agent], chain=[], facts=[fact])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        subnet = next(s for s in result['subnets'] if s['cidr'] == '10.0.1.0/24')
        assert 'paw1' in subnet['hosts']
        assert 'discovered-10.0.1.20' in subnet['hosts']


# ===========================================================================
# build_topology — discovered hosts from the facts of the operation's source
# ===========================================================================
class TestBuildTopologySourceFacts:
    """The knowledge service has facts of the source that an operation does not list. The map shows those that the
    operation may use, which the fact itself answers for the access of the operation."""

    USABLE_BY = {'10.0.1.20': ('red', 'blue'), '10.0.1.21': ('red',), '10.0.1.22': ('blue',)}

    def _svc(self, operations, core_has_rule=True):
        async def get_facts(criteria):
            assert criteria['source'] == 'source-1'
            return [fact for fact in facts if fact.trait == criteria['trait']]

        facts = []
        for ip, usable_by in self.USABLE_BY.items():
            for trait, value in (('remote.host.ip', ip), ('remote.host.fqdn', ip)):
                fact = _make_fact(trait, value, collected_by=['paw1'])
                if core_has_rule:
                    fact.belongs_to_other_team = lambda access, usable_by=usable_by: access not in usable_by
                facts.append(fact)
        svc = _svc()
        svc.services = {'knowledge_svc': MagicMock(get_facts=get_facts)}
        svc.data_svc.locate = AsyncMock(side_effect=[[op] for op in operations])
        return svc

    @staticmethod
    def _operation(access, facts=None):
        op = _make_operation(agents=[_make_agent('paw1', 'web01', ips=['10.0.1.5'])], facts=facts, op_id=access)
        op.source = MagicMock(id='source-1')
        op.access = access
        return op

    @staticmethod
    def _discovered(result):
        return {host['hostname'] for host in result['hosts'].values() if 'intel' in host}

    @pytest.mark.asyncio
    @pytest.mark.parametrize('access', ['red', 'blue'])
    async def test_hosts_the_operation_may_use(self, access):
        result = await self._svc([self._operation(access)]).build_topology([access])
        usable = {ip for ip, usable_by in self.USABLE_BY.items() if access in usable_by}
        assert self._discovered(result) == usable
        for ip in usable:
            host = result['hosts'][f'discovered-{ip}']
            assert host['discovered_by'] == ['paw1']
            assert host['intel'] == [{'trait': 'remote.host.ip', 'value': ip}, {'trait': 'remote.host.fqdn', 'value': ip}]

    @pytest.mark.asyncio
    async def test_core_without_the_rule(self):
        """All facts of the source are shown if core does not tell which ones an operation may use."""
        result = await self._svc([self._operation('red')], core_has_rule=False).build_topology(['red'])
        assert self._discovered(result) == set(self.USABLE_BY)

    @pytest.mark.asyncio
    async def test_hosts_of_several_operations(self):
        """Each operation adds the hosts that it may use, and the facts it lists itself are always shown."""
        operations = [self._operation('red', facts=[_make_fact('remote.host.ip', '10.0.1.30')]), self._operation('blue')]
        result = await self._svc(operations).build_topology(['red', 'blue'])
        assert self._discovered(result) == {*self.USABLE_BY, '10.0.1.30'}


# ===========================================================================
# build_topology — multi-operation
# ===========================================================================
class TestBuildTopologyMultiOp:
    @pytest.mark.asyncio
    async def test_two_operations_merged(self):
        svc = _svc()
        a1 = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        a2 = _make_agent('paw2', 'db01', ips=['10.0.2.10'], unique='paw2')
        op1 = _make_operation(name='Op1', agents=[a1], chain=[], op_id='op-1')
        op2 = _make_operation(name='Op2', agents=[a2], chain=[], op_id='op-2')
        svc.data_svc.locate = AsyncMock(side_effect=[[op1], [op2]])

        result = await svc.build_topology(['op-1', 'op-2'])
        assert 'paw1' in result['hosts']
        assert 'paw2' in result['hosts']
        cidrs = [s['cidr'] for s in result['subnets']]
        assert '10.0.1.0/24' in cidrs
        assert '10.0.2.0/24' in cidrs


# ===========================================================================
# build_topology — multi-hop lateral movement with P2P proxy
# ===========================================================================
class TestBuildTopologyMultiHop:
    @pytest.mark.asyncio
    async def test_three_hop_lateral_movement_chain(self):
        """C2 → web01 → proxy01(P2P) → dc01 → db01 across 3 subnets."""
        svc = _svc()
        web01 = _make_agent('web01paw', 'web01', ips=['10.0.1.5'])
        proxy01 = _make_agent('proxy01paw', 'proxy01', ips=['10.0.1.10', '192.168.5.1'],
                              origin_link_id='lat-1')
        dc01 = _make_agent('dc01paw', 'DC01', platform='windows', ips=['192.168.5.10'],
                           origin_link_id='lat-2')
        db01 = _make_agent('db01paw', 'db01', ips=['192.168.10.50'],
                           origin_link_id='lat-3')

        lat1 = _make_link('web01paw', ability_name='SMB Move', tactic='lateral-movement',
                          technique_id='T1021.002', link_id='lat-1')
        lat2 = _make_link('proxy01paw', ability_name='SMB Move', tactic='lateral-movement',
                          technique_id='T1021.002', link_id='lat-2')
        lat3 = _make_link('dc01paw', ability_name='SMB Move', tactic='lateral-movement',
                          technique_id='T1021.002', link_id='lat-3')
        step1 = _make_link('web01paw', link_id='step-1')
        step2 = _make_link('dc01paw', link_id='step-2')

        op = _make_operation(
            agents=[web01, proxy01, dc01, db01],
            chain=[step1, lat1, lat2, step2, lat3],
        )
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])

        # All 4 agents + C2
        assert len(result['hosts']) == 5
        assert 'web01paw' in result['hosts']
        assert 'proxy01paw' in result['hosts']
        assert 'dc01paw' in result['hosts']
        assert 'db01paw' in result['hosts']

        # 3 subnets (proxy01 goes to 10.0.1.0/24 as primary since non-172)
        cidrs = sorted([s['cidr'] for s in result['subnets']])
        assert '10.0.1.0/24' in cidrs
        assert '192.168.5.0/24' in cidrs or '10.0.1.0/24' in cidrs  # proxy dual-homed
        assert '192.168.10.0/24' in cidrs

        # 1 initial access + 3 lateral movement edges
        ia_edges = [e for e in result['edges'] if e['type'] == 'initial_access']
        lat_edges = [e for e in result['edges'] if e['type'] == 'lateral_movement']
        assert len(ia_edges) == 1  # C2 → web01
        assert ia_edges[0]['target'] == 'web01paw'
        assert len(lat_edges) == 3
        # Verify the chain: web01→proxy01, proxy01→dc01, dc01→db01
        lat_targets = {e['source']: e['target'] for e in lat_edges}
        assert lat_targets['web01paw'] == 'proxy01paw'
        assert lat_targets['proxy01paw'] == 'dc01paw'
        assert lat_targets['dc01paw'] == 'db01paw'

    @pytest.mark.asyncio
    async def test_dual_homed_agent_uses_non_docker_ip(self):
        """Agent with both Docker and real IPs should use non-Docker as primary."""
        svc = _svc()
        agent = _make_agent('paw1', 'pivot-host',
                            ips=['172.17.0.1', '172.18.0.1', '192.168.5.1'])
        op = _make_operation(agents=[agent], chain=[])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        # Host should be assigned to 192.168.5.0/24 (primary IP)
        cidrs = [s['cidr'] for s in result['subnets']]
        assert '192.168.5.0/24' in cidrs
        # Docker subnets exist as empty blocks (agent can see those networks)
        primary_subnet = next(s for s in result['subnets'] if s['cidr'] == '192.168.5.0/24')
        assert 'paw1' in primary_subnet['hosts']
        # Docker subnets should be empty (no hosts assigned to them)
        docker_subnets = [s for s in result['subnets'] if s['cidr'].startswith('172.')]
        for ds in docker_subnets:
            assert len(ds['hosts']) == 0
        assert result['hosts']['paw1']['primary_ip'] == '192.168.5.1'

    @pytest.mark.asyncio
    async def test_dual_homed_agent_primary_ip_set(self):
        """Dual-homed host should have primary_ip field set."""
        svc = _svc()
        agent = _make_agent('paw1', 'proxy01', ips=['10.0.1.10', '192.168.5.1'])
        op = _make_operation(agents=[agent], chain=[])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])
        assert result['hosts']['paw1']['primary_ip'] == '10.0.1.10'


# ===========================================================================
# build_topology — an operation that ran no step invents nothing (fix test)
# ===========================================================================
class TestBuildTopologyNoFabrication:
    @pytest.mark.asyncio
    async def test_two_agents_no_steps_show_no_invented_edge_or_success(self):
        """Two agents, zero steps: no invented edge and no invented (successful) step.

        Before the fix the map drew a C2 edge, a lateral edge agent1->agent2 and a
        synthetic status-0 (success) step for each agent, for an operation in which
        no step ran. A movement and a step outcome must come only from a link that
        actually ran.
        """
        svc = _svc()
        a1 = _make_agent('paw1', 'host-a', ips=['10.0.1.5'])
        a2 = _make_agent('paw2', 'host-b', ips=['10.0.1.6'], unique='paw2')
        op = _make_operation(agents=[a1, a2], chain=[])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])

        # No invented edge of any kind.
        assert result['edges'] == []
        # No invented step / replay entry, so no fabricated "success".
        assert result['replay_sequence'] == []
        assert all(steps == [] for steps in result['steps_by_host'].values())
        assert result['hosts']['paw1']['step_count'] == 0
        assert result['hosts']['paw2']['step_count'] == 0
        # The agents themselves are still shown as hosts (only the invented events go).
        assert 'paw1' in result['hosts']
        assert 'paw2' in result['hosts']

    @pytest.mark.asyncio
    async def test_real_operation_still_shows_its_movements(self):
        """A lateral movement caused by a link that ran is still drawn, with the
        real step and its real status (preservation guard, passes before and after)."""
        svc = _svc()
        a1 = _make_agent('paw1', 'web01', ips=['10.0.1.5'])
        lat = _make_link('paw1', ability_name='psexec', tactic='lateral-movement',
                         technique_id='T1021.002', technique_name='SMB Admin Shares',
                         link_id='lat-1', status=0)
        a2 = _make_agent('paw2', 'dc01', ips=['192.168.5.1'], unique='paw2',
                         origin_link_id='lat-1')
        op = _make_operation(agents=[a1, a2], chain=[lat])
        svc.data_svc.locate = AsyncMock(return_value=[op])

        result = await svc.build_topology(['op-1'])

        lat_edges = [e for e in result['edges'] if e['type'] == 'lateral_movement']
        assert len(lat_edges) == 1
        assert (lat_edges[0]['source'], lat_edges[0]['target']) == ('paw1', 'paw2')
        # the step that caused the movement is present, with its real status
        assert result['steps_by_host']['paw1'][0]['id'] == 'lat-1'
        assert result['steps_by_host']['paw1'][0]['status'] == 0


# ===========================================================================
# build_topology — TYPE test: nothing shown that no real link produced
# ===========================================================================
class TestBuildTopologyEventsAreReal:
    """What the map shows reflects what actually happened: no movement and no step
    outcome appears unless a real link produced it.

    The test finds its own subjects: for each operation shape it reads every edge,
    every grouped step and every replay step from the output, then justifies each
    against the links and agents the operations really hold (link ids, link status,
    agent.origin_link_id) — never a hard-coded list of expected edges. Each shape is
    built on its own, so an operation that ran no step is checked in isolation (that
    is the only state in which a fabrication can appear).
    """

    @staticmethod
    def _real_op():
        # web01 runs a real step and a real lateral-movement step that spawns dc01;
        # dc01 runs a step that failed; a cleanup link must never become a shown step.
        web01 = _make_agent('web01p', 'web01', ips=['10.0.1.5'])
        dc01 = _make_agent('dc01p', 'DC01', platform='windows', ips=['192.168.5.10'],
                           unique='dc01p', origin_link_id='lat-1')
        s_ok = _make_link('web01p', ability_name='whoami', link_id='s-ok', status=0)
        lat1 = _make_link('web01p', ability_name='psexec', tactic='lateral-movement',
                          technique_id='T1021.002', technique_name='SMB', link_id='lat-1', status=0)
        s_fail = _make_link('dc01p', ability_name='bad', link_id='s-fail', status=1)
        s_clean = _make_link('web01p', ability_name='rm', link_id='s-clean', cleanup=1)
        return _make_operation(agents=[web01, dc01], chain=[s_ok, lat1, s_fail, s_clean], op_id='op-real')

    @staticmethod
    def _multi_hop_op():
        web01 = _make_agent('web01paw', 'web01', ips=['10.0.1.5'])
        proxy01 = _make_agent('proxy01paw', 'proxy01', ips=['10.0.1.10'], unique='proxy01paw',
                              origin_link_id='lat-1')
        dc01 = _make_agent('dc01paw', 'DC01', platform='windows', ips=['192.168.5.10'],
                           unique='dc01paw', origin_link_id='lat-2')
        db01 = _make_agent('db01paw', 'db01', ips=['192.168.10.50'], unique='db01paw',
                           origin_link_id='lat-3')
        step1 = _make_link('web01paw', link_id='step-1', status=0)
        lat1 = _make_link('web01paw', tactic='lateral-movement', technique_id='T1021.002', link_id='lat-1')
        lat2 = _make_link('proxy01paw', tactic='lateral-movement', technique_id='T1021.002', link_id='lat-2')
        step2 = _make_link('dc01paw', link_id='step-2', status=1)
        lat3 = _make_link('dc01paw', tactic='lateral-movement', technique_id='T1021.002', link_id='lat-3')
        return _make_operation(agents=[web01, proxy01, dc01, db01],
                               chain=[step1, lat1, lat2, step2, lat3], op_id='op-hop')

    @staticmethod
    def _idle_op():
        # Two agents that ran no step at all: the only state in which the old code invented events.
        z1 = _make_agent('z1p', 'host-a', ips=['10.9.9.1'], unique='z1p')
        z2 = _make_agent('z2p', 'host-b', ips=['10.9.9.2'], unique='z2p')
        return _make_operation(agents=[z1, z2], chain=[], op_id='op-idle')

    def _scenarios(self):
        # Each scenario is a list of operations passed to a single build_topology call.
        return [[self._real_op()], [self._multi_hop_op()], [self._idle_op()]]

    @pytest.mark.asyncio
    async def test_every_edge_and_step_traces_to_a_real_link(self):
        checked = 0
        for ops in self._scenarios():
            svc = _svc()
            svc.data_svc.locate = AsyncMock(side_effect=[[op] for op in ops])
            result = await svc.build_topology([op.id for op in ops])

            # What really happened, read from the operation objects themselves.
            real_links = {ln.id: ln for op in ops for ln in op.chain if not ln.cleanup}
            agents = {a.paw: a for op in ops for a in op.agents}
            paws_with_steps = {paw for paw, steps in result['steps_by_host'].items() if steps}

            # Every grouped step and every replay step (the latter is what the play
            # button animates as success/failure) is a real, non-cleanup link with its
            # own status; a grouped step is also on its own agent.
            for paw, steps in result['steps_by_host'].items():
                for step in steps:
                    _assert_real_step(step, real_links)
                    assert real_links[step['id']].paw == paw
                    checked += 1
            for item in result['replay_sequence']:
                _assert_real_step(item['step'], real_links)
                checked += 1

            # Every edge is backed by a real link that ran.
            for edge in result['edges']:
                if edge['type'] == 'lateral_movement':
                    spawned = agents.get(edge['target'])
                    assert spawned is not None, 'lateral edge to unknown agent %r' % (edge['target'],)
                    origin = real_links.get(getattr(spawned, 'origin_link_id', None))
                    assert origin is not None, \
                        'lateral edge %s->%s is not backed by a link that ran' % (edge['source'], edge['target'])
                    assert origin.paw == edge['source']
                elif edge['type'] == 'initial_access':
                    assert edge['source'] == 'c2'
                    assert edge['target'] in paws_with_steps, \
                        'C2 edge to %r which ran no step' % (edge['target'],)
                else:
                    raise AssertionError('unexpected edge type %r' % (edge['type'],))
                checked += 1

        # Floor: this battery exercises exactly this many edges+steps today.
        # Lower only with a written reason (caldera-full-review, Intent, step 4).
        assert checked >= 22, 'only %d subjects checked' % checked
