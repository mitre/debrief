"""Exhaustive tests for app/debrief_svc.py — DebriefService."""
import itertools
import pytest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.objects.c_ability import Ability
from app.objects.c_agent import Agent
from app.objects.secondclass.c_executor import Executor
from app.objects.secondclass.c_link import Link
from app.utility.config_util import CONTACT_SECRETS
from plugins.debrief.app.debrief_svc import DebriefService
from plugins.debrief.app.utility.operation_agents import agents_of


# ---------------------------------------------------------------------------
# Helper builders (lightweight, no Caldera imports)
# ---------------------------------------------------------------------------
def _svc(mock_services):
    with patch.object(DebriefService, 'get_config', return_value={'app.name': 'caldera', 'app.port': '8888'}):
        svc = DebriefService(mock_services)
    return svc


# ===========================================================================
# generate_ttps — static method, no async
# ===========================================================================
class TestGenerateTtps:
    def test_empty_operations(self):
        assert DebriefService.generate_ttps([]) == {}

    def test_single_operation_single_link(self, sample_operation):
        ttps = DebriefService.generate_ttps([sample_operation])
        assert 'discovery' in ttps
        entry = ttps['discovery']
        assert entry['name'] == 'discovery'
        assert 'System Information Discovery' in entry['techniques']
        assert 'TestOp' in entry['steps']
        assert 'Test ability' in entry['steps']['TestOp']

    def test_cleanup_links_excluded(self, make_ability, make_link, make_operation):
        ab = make_ability(tactic='execution')
        link_clean = make_link(ability=ab, cleanup=1, unique='clean1')
        op = make_operation(chain=[link_clean])
        ttps = DebriefService.generate_ttps([op])
        assert ttps == {}

    def test_multiple_operations_merge(self, multi_op_operations):
        ttps = DebriefService.generate_ttps(multi_op_operations)
        assert 'discovery' in ttps
        assert 'collection' in ttps
        disc = ttps['discovery']
        assert 'Op1' in disc['steps']
        assert 'Op2' in disc['steps']

    def test_key_by_tid(self, sample_operation):
        ttps = DebriefService.generate_ttps([sample_operation], key_by_tid=True)
        entry = ttps['discovery']
        assert 'T1082' in entry['techniques']

    def test_sorted_output(self, multi_op_operations):
        ttps = DebriefService.generate_ttps(multi_op_operations)
        keys = list(ttps.keys())
        assert keys == sorted(keys)

    def test_duplicate_ability_not_repeated(self, make_ability, make_link, make_operation):
        ab = make_ability(tactic='discovery', name='Same ability')
        l1 = make_link(ability=ab, unique='u1')
        l2 = make_link(ability=ab, unique='u2')
        op = make_operation(chain=[l1, l2])
        ttps = DebriefService.generate_ttps([op])
        assert len(ttps['discovery']['steps']['TestOp']) == 1

    def test_multiple_techniques_same_tactic(self, make_ability, make_link, make_operation):
        ab1 = make_ability(tactic='discovery', technique_id='T1082', technique_name='SysInfo', name='A1')
        ab2 = make_ability(tactic='discovery', technique_id='T1016', technique_name='System Network Config', name='A2')
        l1 = make_link(ability=ab1, unique='u1')
        l2 = make_link(ability=ab2, unique='u2')
        op = make_operation(chain=[l1, l2])
        ttps = DebriefService.generate_ttps([op])
        assert len(ttps['discovery']['techniques']) == 2


# ===========================================================================
# _generate_new_tactic_entry / _update_tactic_entry — static helpers
# ===========================================================================
class TestTacticEntryHelpers:
    def test_generate_new_tactic_entry(self, sample_operation, sample_link):
        entry = DebriefService._generate_new_tactic_entry(
            sample_operation, 'discovery', sample_link)
        assert entry['name'] == 'discovery'
        assert 'System Information Discovery' in entry['techniques']
        assert entry['techniques']['System Information Discovery'] == 'T1082'

    def test_generate_new_tactic_entry_key_by_tid(self, sample_operation, sample_link):
        entry = DebriefService._generate_new_tactic_entry(
            sample_operation, 'discovery', sample_link, key_by_tid=True)
        assert 'T1082' in entry['techniques']

    def test_update_tactic_entry_new_technique(self, make_ability, make_link):
        entry = {'name': 'discovery', 'techniques': {'SysInfo': 'T1082'}, 'steps': {'Op': ['A1']}}
        ab = make_ability(technique_id='T1016', technique_name='NetConfig', name='A2')
        lnk = make_link(ability=ab)
        DebriefService._update_tactic_entry(entry, 'Op', lnk)
        assert 'NetConfig' in entry['techniques']
        assert 'A2' in entry['steps']['Op']

    @pytest.mark.parametrize('key_by_tid', [True, False])
    def test_step_without_a_technique(self, key_by_tid, make_ability, make_link, make_operation):
        bare = make_ability(technique_id=None, technique_name=None, name='A2')
        op = make_operation(chain=[make_link(ability=bare), make_link(), make_link(ability=bare)])

        ttps = DebriefService.generate_ttps([op], key_by_tid=key_by_tid)

        assert ttps['discovery']['steps'] == {'TestOp': ['A2', 'Test ability']}
        assert len(ttps['discovery']['techniques']) == 2

    def test_update_tactic_entry_new_op(self, sample_link):
        entry = {'name': 'discovery', 'techniques': {'SysInfo': 'T1082'}, 'steps': {'Op1': ['A1']}}
        DebriefService._update_tactic_entry(entry, 'Op2', sample_link)
        assert 'Op2' in entry['steps']

    def test_update_tactic_entry_tid_stripped_and_uppercased(self, make_ability, make_link):
        ab = make_ability(technique_id='  t1082  ', technique_name='SysInfo')
        lnk = make_link(ability=ab)
        entry = DebriefService._generate_new_tactic_entry(
            SimpleNamespace(name='Op'), 'discovery', lnk, key_by_tid=True)
        assert 'T1082' in entry['techniques']


# ===========================================================================
# _add_agents_to_d3 — static method
# ===========================================================================
class TestAddAgentsToD3:
    def test_adds_agent_node_and_link(self, sample_agent):
        id_store = {'c2': 0}
        graph = {'nodes': [], 'links': []}
        DebriefService._add_agents_to_d3([sample_agent], id_store, graph)
        assert len(graph['nodes']) == 1
        assert graph['nodes'][0]['type'] == 'agent'
        assert len(graph['links']) == 1
        assert graph['links'][0]['source'] == 0

    def test_no_duplicate_agents(self, sample_agent):
        id_store = {'c2': 0}
        graph = {'nodes': [], 'links': []}
        DebriefService._add_agents_to_d3([sample_agent, sample_agent], id_store, graph)
        assert len(graph['nodes']) == 1

    def test_multiple_agents(self, sample_agent, sample_agent_linux):
        id_store = {'c2': 0}
        graph = {'nodes': [], 'links': []}
        DebriefService._add_agents_to_d3([sample_agent, sample_agent_linux], id_store, graph)
        assert len(graph['nodes']) == 2
        assert len(graph['links']) == 2


# ===========================================================================
# _format_timestamp
# ===========================================================================
class TestFormatTimestamp:
    def test_replaces_space_with_t(self):
        assert DebriefService._format_timestamp('2021-01-01 08:00:00') == '2021-01-01T08:00:00'

    def test_already_formatted(self):
        assert DebriefService._format_timestamp('2021-01-01T08:00:00') == '2021-01-01T08:00:00'


# ===========================================================================
# _get_by_prop_order
# ===========================================================================
class TestGetByPropOrder:
    def test_single_link(self, sample_link):
        result = DebriefService._get_by_prop_order([sample_link], 'tactic')
        assert len(result) == 1
        assert result[0][0] == 'discovery'
        assert result[0][1] == [sample_link]

    def test_two_different_tactics(self, two_op_chain):
        result = DebriefService._get_by_prop_order(two_op_chain, 'tactic')
        assert len(result) == 2
        assert result[0][0] == 'discovery'
        assert result[1][0] == 'collection'

    def test_same_tactic_grouped(self, make_ability, make_link):
        ab1 = make_ability(tactic='discovery', name='A1')
        ab2 = make_ability(tactic='discovery', name='A2')
        l1 = make_link(ability=ab1, unique='u1', cleanup=0)
        l2 = make_link(ability=ab2, unique='u2', cleanup=0)
        result = DebriefService._get_by_prop_order([l1, l2], 'tactic')
        assert len(result) == 1
        assert len(result[0][1]) == 2

    @pytest.mark.parametrize('prop', ['tactic', 'technique_name'])
    def test_every_order_of_steps_is_kept(self, make_ability, make_link, prop):
        """Whatever comes back later in the chain, the groups hold the steps in the order of the chain, and two groups
        that follow each other differ."""
        for values in itertools.product('abc', repeat=5):
            chain = [make_link(ability=make_ability(**{prop: value}), unique=str(n), cleanup=0) for n, value in enumerate(values)]
            groups = DebriefService._get_by_prop_order(chain, prop)
            assert [link for _, links in groups for link in links] == chain, values
            assert all(getattr(link.ability, prop) == value for value, links in groups for link in links), values
            assert all(one[0] != two[0] for one, two in zip(groups, groups[1:])), values

    def test_prop_technique_name(self, two_op_chain):
        result = DebriefService._get_by_prop_order(two_op_chain, 'technique_name')
        assert len(result) == 2


# ===========================================================================
# _link_nontargeted_facts
# ===========================================================================
class TestLinkNontargetedFacts:
    def test_untargeted_fact_gets_link(self):
        nodes = [{'id': 10, 'name': 'fact1'}, {'id': 11, 'name': 'fact2'}]
        links = [{'source': 1, 'target': 10, 'type': 'relationship'}]
        DebriefService._link_nontargeted_facts(nodes, links, op_id=1)
        assert len(links) == 2
        assert links[1]['target'] == 11
        assert links[1]['source'] == 1

    def test_all_targeted_no_extra_links(self):
        nodes = [{'id': 10, 'name': 'fact1'}]
        links = [{'source': 1, 'target': 10, 'type': 'relationship'}]
        DebriefService._link_nontargeted_facts(nodes, links, op_id=1)
        assert len(links) == 1


# ===========================================================================
# build_steps_d3 — async
# ===========================================================================
class TestBuildStepsD3:
    @pytest.mark.asyncio
    async def test_empty_operations(self, mock_services):
        svc = _svc(mock_services)
        mock_services['data_svc'].locate.return_value = []
        result = await svc.build_steps_d3([])
        assert result['nodes'][0]['type'] == 'c2'
        assert len(result['links']) == 0

    @pytest.mark.asyncio
    async def test_single_operation(self, mock_services, sample_operation):
        svc = _svc(mock_services)
        mock_services['data_svc'].locate.return_value = [sample_operation]
        result = await svc.build_steps_d3(['op-1'])
        node_types = [n['type'] for n in result['nodes']]
        assert 'c2' in node_types
        assert 'agent' in node_types
        assert 'link' in node_types

    @pytest.mark.asyncio
    async def test_cleanup_link_labeled(self, mock_services, make_ability, make_link, make_operation):
        svc = _svc(mock_services)
        ab = make_ability(name='DoClean')
        lnk = make_link(ability=ab, cleanup=1, unique='cl1')
        op = make_operation(chain=[lnk])
        mock_services['data_svc'].locate.return_value = [op]
        result = await svc.build_steps_d3(['op-1'])
        link_nodes = [n for n in result['nodes'] if n['type'] == 'link']
        assert any('(cleanup)' in n['attrs']['name'] for n in link_nodes)

    @pytest.mark.asyncio
    async def test_multiple_links_chained(self, mock_services, make_operation, two_op_chain):
        svc = _svc(mock_services)
        op = make_operation(chain=two_op_chain)
        mock_services['data_svc'].locate.return_value = [op]
        result = await svc.build_steps_d3(['op-1'])
        next_links = [l for l in result['links'] if l['type'] == 'next_link']
        assert len(next_links) >= 2


# ===========================================================================
# build_tactic_d3 / build_technique_d3 — async
# ===========================================================================
class TestBuildTacticAndTechniqueD3:
    @pytest.mark.asyncio
    async def test_tactic_d3(self, mock_services, sample_operation):
        svc = _svc(mock_services)
        mock_services['data_svc'].locate.return_value = [sample_operation]
        result = await svc.build_tactic_d3(['op-1'])
        tactic_nodes = [n for n in result['nodes'] if n['type'] == 'tactic']
        assert len(tactic_nodes) >= 1

    @pytest.mark.asyncio
    async def test_technique_d3(self, mock_services, sample_operation):
        svc = _svc(mock_services)
        mock_services['data_svc'].locate.return_value = [sample_operation]
        result = await svc.build_technique_d3(['op-1'])
        technique_nodes = [n for n in result['nodes'] if n['type'] == 'technique_name']
        assert len(technique_nodes) >= 1

    @pytest.mark.asyncio
    async def test_empty_chain(self, mock_services, make_operation):
        svc = _svc(mock_services)
        op = make_operation(chain=[])
        mock_services['data_svc'].locate.return_value = [op]
        result = await svc.build_tactic_d3(['op-1'])
        # Only operation node, no tactic nodes
        assert len([n for n in result['nodes'] if n['type'] == 'tactic']) == 0


# ===========================================================================
# build_fact_d3 — async
# ===========================================================================
class TestBuildFactD3:
    @pytest.mark.asyncio
    async def test_fact_graph_with_facts(self, mock_services, make_operation, make_fact, make_source):
        svc = _svc(mock_services)
        f1 = make_fact(trait='host.user', value='admin', unique='f1')
        src = make_source(facts=[f1])
        op = make_operation(facts=[f1], source=src)
        mock_services['data_svc'].locate.return_value = [op]
        result = await svc.build_fact_d3(['op-1'])
        fact_nodes = [n for n in result['nodes'] if n['type'] == 'fact']
        assert len(fact_nodes) == 1

    @pytest.mark.asyncio
    async def test_fact_graph_no_facts(self, mock_services, make_operation):
        svc = _svc(mock_services)
        op = make_operation(facts=[], relationships=[])
        mock_services['data_svc'].locate.return_value = [op]
        result = await svc.build_fact_d3(['op-1'])
        fact_nodes = [n for n in result['nodes'] if n['type'] == 'fact']
        assert len(fact_nodes) == 0

    @pytest.mark.asyncio
    async def test_fact_relationship_links(self, mock_services, make_operation, make_fact, make_source):
        svc = _svc(mock_services)
        f1 = make_fact(trait='host.user', value='admin', unique='f1')
        f2 = make_fact(trait='host.password', value='pass', unique='f2')
        rel = SimpleNamespace(edge='has_password', source=f1, target=f2)
        src = make_source(facts=[f1])
        op = make_operation(facts=[f1, f2], relationships=[rel], source=src)
        mock_services['data_svc'].locate.return_value = [op]
        result = await svc.build_fact_d3(['op-1'])
        rel_links = [l for l in result['links'] if l['type'] == 'relationship']
        assert 'has_password' in [l.get('edge') for l in rel_links]

    @pytest.mark.asyncio
    async def test_relationship_of_a_fact_that_is_gone(self, mock_services, make_operation, make_fact, make_source):
        """Caldera keeps the relationship when one of its facts is deleted or gets the score 0. The facts that are left are drawn,
        and no line goes to the same fact of another operation."""
        svc = _svc(mock_services)
        facts = [make_fact(trait='host.user', unique='f1'), make_fact(trait='host.password', unique='f2')]
        rel = SimpleNamespace(edge='has_password', source=facts[0], target=facts[1])
        operations = {'whole': make_operation(op_id='whole', facts=facts, relationships=[rel], source=make_source())}
        mock_services['data_svc'].locate.side_effect = lambda _, match: [operations[match['id']]]

        for left in ([facts[0]], [facts[1]], []):
            operations['op-1'] = make_operation(op_id='op-1', facts=left, relationships=[rel], source=make_source())
            for shown in (['op-1'], ['whole', 'op-1']):
                graph = await svc.build_fact_d3(shown)
                ids = [n['id'] for n in graph['nodes'] if n['type'] == 'fact' and n['operation'] == 'op-1']
                lines = [(lnk['source'], lnk['target']) for lnk in graph['links']]
                assert len(ids) == len(left)
                assert [line for line in lines if line[0] == 'op-1' or line[1] in ids] == [('op-1', id_) for id_ in ids]
                assert len(lines) == len(left) + (2 if 'whole' in shown else 0)

    @pytest.mark.asyncio
    async def test_a_fact_that_is_held_twice_is_drawn_once(self, mock_services, make_operation, make_fact, make_source):
        """The fact source gives a fact, and the operation holds it too when a user adds a relationship of it. Its node has the lists of both, and the
        relationship begins there. The same fact of another operation has a node of its own."""
        svc = _svc(mock_services)
        given = [make_fact(trait='host.user', unique='f1', links=['one']), make_fact(trait='host.password', unique='f2')]
        own = [make_fact(trait='host.user', unique='f1', source='op-1', links=['one', 'two'], collected_by=['paw']),
               make_fact(trait='host.password', unique='f2', source='op-1')]
        rel = SimpleNamespace(edge='has_password', source=own[0], target=own[1])
        operations = {name: make_operation(op_id=name, facts=given + own, relationships=[rel], source=make_source(facts=given)) for name in ('op-1', 'op-2')}
        mock_services['data_svc'].locate.side_effect = lambda _, match: [operations[match['id']]]

        graph = await svc.build_fact_d3(list(operations))
        for name in operations:
            nodes = [node for node in graph['nodes'] if node['type'] == 'fact' and node['operation'] == name]
            assert [node['name'] for node in nodes] == ['host.user', 'host.password']
            assert (nodes[0]['attrs']['links'], nodes[0]['attrs']['collected_by']) == (['one', 'two'], ['paw'])
            ids = [node['id'] for node in nodes]
            assert [(lnk['source'], lnk['target']) for lnk in graph['links'] if lnk['target'] in ids] == [(name, ids[0]), (name, ids[1]), tuple(ids)]
        assert (given[0].links, given[0].collected_by) == (['one'], []), 'the stored fact stays as it is'

    @pytest.mark.asyncio
    async def test_operation_without_fact_source(self, mock_services, make_operation, make_fact):
        """Its facts are drawn all the same, each with a line from the operation."""
        svc = _svc(mock_services)
        op = make_operation(facts=[make_fact(unique='f1'), make_fact(unique='f2')])
        op.source = None
        mock_services['data_svc'].locate.return_value = [op]
        graph = await svc.build_fact_d3(['op-1'])
        ids = [n['id'] for n in graph['nodes'] if n['type'] == 'fact']
        assert len(ids) == 2
        assert [(lnk['source'], lnk['target']) for lnk in graph['links']] == [('op-1', id_) for id_ in ids]

    @pytest.mark.asyncio
    async def test_fact_without_origin_type(self, mock_services, make_operation, make_fact, make_source):
        """Users can take the origin type of a fact away. The fact is drawn all the same, with None there."""
        svc = _svc(mock_services)
        facts = [make_fact(unique='f1'), make_fact(unique='f2'), make_fact(unique='f3')]
        facts[1].origin_type, facts[2].origin_type = None, ''
        mock_services['data_svc'].locate.return_value = [make_operation(facts=facts, source=make_source(facts=facts))]
        graph = await svc.build_fact_d3(['op-1'])
        assert [n['attrs']['origin_type'] for n in graph['nodes'] if n['type'] == 'fact'] == ['LEARNED', None, None]

    @pytest.mark.asyncio
    async def test_relationship_without_target(self, mock_services, make_operation, make_fact):
        """An operation that an older Caldera saved may hold one."""
        svc = _svc(mock_services)
        fact = make_fact()
        rel = SimpleNamespace(edge='has_password', source=fact, target=None)
        mock_services['data_svc'].locate.return_value = [make_operation(facts=[fact], relationships=[rel])]
        graph = await svc.build_fact_d3(['op-1'])
        assert [n['type'] for n in graph['nodes']] == ['operation', 'fact']
        assert len(graph['links']) == 1


# ===========================================================================
# the settings of the server node
# ===========================================================================
class TestServerNode:
    @pytest.mark.asyncio
    @pytest.mark.parametrize('build', ['build_steps_d3', 'build_attackpath_d3'])
    async def test_shows_contact_settings(self, mock_services, build):
        svc = _svc(mock_services)
        settings = {'app.contact.http': 'http://localhost:8888', 'port': 8888, **dict.fromkeys(CONTACT_SECRETS, 'x')}
        with patch.object(DebriefService, 'get_config', return_value=settings):
            result = await getattr(svc, build)([])
        server = next(node for node in result['nodes'] if node['type'] == 'c2')
        assert server['attrs'] == {'app.contact.http': 'http://localhost:8888'}


# ===========================================================================
# build_attackpath_d3 — async
# ===========================================================================
class TestBuildAttackpathD3:
    @pytest.mark.asyncio
    async def test_empty_operations(self, mock_services):
        svc = _svc(mock_services)
        mock_services['data_svc'].locate.return_value = []
        result = await svc.build_attackpath_d3([])
        assert result['nodes'][0]['type'] == 'c2'

    @pytest.mark.asyncio
    async def test_agent_with_origin_link(self, mock_services, make_operation, make_agent, make_link, make_ability):
        svc = _svc(mock_services)
        ab = make_ability(tactic='lateral-movement', technique_id='T1021',
                          technique_name='Remote Services')
        # link paw must match parent_agent.paw, and agent.unique used as id_store key
        parent_agent = make_agent(paw='paw1', unique='paw1')
        lnk = make_link(paw='paw1', ability=ab, unique='origin-lnk', link_id='origin-lnk')
        spawned_agent = make_agent(paw='paw2', unique='paw2', origin_link_id='origin-lnk')
        op = make_operation(agents=[parent_agent, spawned_agent], chain=[lnk])
        mock_services['data_svc'].locate.return_value = [op]
        mock_services['app_svc'].find_op_with_link.return_value = op
        result = await svc.build_attackpath_d3(['op-1'])
        link_nodes = [n for n in result['nodes'] if n['type'] == 'link']
        assert len(link_nodes) >= 1

    async def test_starter_is_not_in_the_operation_any_more(self, mock_services, make_operation):
        """The path still leads from the agent that ran the step, with the name that the step tells, to the one it started."""
        link = Link(id='start', paw='gone', host='first-host', executor=Executor(name='sh', platform='linux'),
                    ability=Ability(ability_id='one', name='Start an agent', technique_name='Remote Services'))
        link.decide = datetime(2021, 1, 1, 8, 0, 0)
        op = make_operation(agents=[Agent(paw='started', host='second-host', origin_link_id=link.id)], chain=[link])
        mock_services['data_svc'].locate.return_value = [op]
        mock_services['app_svc'].find_op_with_link.return_value = op

        svc = _svc(mock_services)
        graph, topology = await svc.build_attackpath_d3([op.id]), await svc.build_topology([op.id])

        names = {node['id']: node['name'] for node in graph['nodes']}
        gone, started = 'gone (first-host$unknown)', 'started (second-host$unknown)'
        assert sorted((names[line['source']], names[line['target']]) for line in graph['links']) == sorted([
            ('C2 Server', gone), ('C2 Server', started), (gone, 'Remote Services'), ('Remote Services', started)])
        node = next(node for node in graph['nodes'] if node['name'] == gone)
        assert node['attrs'] == dict(paw='gone', host='first-host', platform='linux', group=None)
        assert node['timestamp'] == link.decide.strftime('%Y-%m-%dT%H:%M:%S')
        assert topology['hosts']['gone']['privilege'] == ''
        assert agents_of([op])['gone'].last_seen == link.decide

    async def test_step_that_started_the_agent_is_only_suggested(self, mock_services, make_operation, make_link):
        """Caldera finds an operation also by a suggested step. Such a step did not run: the agent is drawn without it."""
        op = make_operation(agents=[Agent(paw='started', host='second-host', origin_link_id='suggested')], chain=[])
        op.potential_links = [make_link(unique='suggested')]
        mock_services['data_svc'].locate.return_value = [op]
        mock_services['app_svc'].find_op_with_link.return_value = op

        graph = await _svc(mock_services).build_attackpath_d3([op.id])

        assert [node['name'] for node in graph['nodes']] == ['C2 Server', 'started (second-host$unknown)']
        assert [line['type'] for line in graph['links']] == ['agent_contact']

    async def test_topology_and_path_agree_who_started_an_agent(self, mock_services, make_operation):
        """For two operations, whichever of them still lists each agent and has steps of it."""
        def step(step_id, paw):
            return Link(id=step_id, paw=paw, ability=Ability(ability_id='one', name='Start an agent'))

        starter, started = Agent(paw='a'), Agent(paw='b', origin_link_id='start')
        lists = [[], [starter], [started], [starter, started]]
        with_line = 0
        for first, second, *has_step in itertools.product(lists, lists, [False, True], [False, True]):
            steps = [[step(f'step {number}', 'b')] if has else [] for number, has in enumerate(has_step)]
            operations = {'one': make_operation(op_id='one', agents=first, chain=[step('start', 'a')] + steps[0]),
                          'two': make_operation(op_id='two', agents=second, chain=steps[1])}
            mock_services['data_svc'].locate.side_effect = [[op] for op in operations.values()] * 2
            mock_services['app_svc'].find_op_with_link.return_value = operations['one']
            svc = _svc(mock_services)
            graph, topology = await svc.build_attackpath_d3(operations), await svc.build_topology(operations)

            lines = [(line['source'], line['target']) for line in graph['links'] if line['type'] == 'next_link']
            paws = {node['id']: node['attrs']['paw'] for node in graph['nodes'] if node['type'] == 'agent'}
            path = [(paws[start], paws[end]) for start, step in lines for again, end in lines if step == again]
            assert path == [(edge['source'], edge['target']) for edge in topology['edges'] if edge['type'] == 'lateral_movement']
            assert path == ([('a', 'b')] if started in first + second else [])
            with_line += len(path)

        assert with_line >= 48


# ===========================================================================
# _get_pub_attrs — static
# ===========================================================================
class TestGetPubAttrs:
    def test_filters_private_attrs(self, make_fact):
        f = make_fact()
        # add a private attr
        f._private = 'hidden'
        result = DebriefService._get_pub_attrs(f)
        assert '_private' not in result
        assert 'trait' in result

    def test_origin_type_name(self, make_fact):
        f = make_fact()
        result = DebriefService._get_pub_attrs(f)
        assert result['origin_type'] == 'LEARNED'
