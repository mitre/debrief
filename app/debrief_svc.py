import logging

from app.utility.base_service import BaseService
from app.utility.config_util import CONTACT_SECRETS
from plugins.debrief.app.utility.operation_agents import agents_of


class DebriefService(BaseService):
    """Turns operations into the data of the Debrief page and report: graphs of nodes and links for D3, the network map, and tactics with their techniques."""

    def __init__(self, services):
        self.services = services
        self.app_svc = services.get('app_svc')
        self.file_svc = services.get('file_svc')
        self.data_svc = services.get('data_svc')
        self.log = logging.getLogger('debrief_svc')

    def _contact_settings(self):
        """The contact settings that the server node shows."""
        return {k: v for k, v in self.get_config().items() if k.startswith('app.') and k not in CONTACT_SECRETS}

    async def build_steps_d3(self, operation_ids):
        """Build the graph of the steps: the server, and for each operation its agents and its links in the order of the chain, cleanup included.

        :param operation_ids: ids of the operations; one that does not exist is left out
        :return: dictionary with the lists nodes and links
        """
        graph_output = dict(nodes=[], links=[])
        id_store = dict(c2=0)
        graph_output['nodes'].append(dict(name="C2 Server", type='c2', label='server', id=0, img='server',
                                          attrs=self._contact_settings()))

        operations = []
        for op_id in operation_ids:
            matches = await self.data_svc.locate('operations', match=dict(id=op_id))
            if matches:
                operations.append(matches[0])

        all_agents = agents_of(operations)
        for operation in operations:
            # Add operation node
            graph_output['nodes'].append(dict(name=operation.name, type='operation', id=operation.id, img='operation',
                                              timestamp=self._format_timestamp(operation.created)))

            # Add agents for this operation
            agents = [all_agents[paw] for paw in agents_of([operation])]
            self._add_agents_to_d3(agents, id_store, graph_output)
            for agent in agents:
                graph_output['links'].append(dict(source=operation.id,
                                                  target=id_store['agent' + agent.unique],
                                                  type='has_agent'))

            # Add steps
            previous_link_graph_id = None
            for link in operation.chain:
                link_graph_id = id_store['link' + link.unique] = max(id_store.values()) + 1
                display_name = (link.ability.name or '') + (' (cleanup)' if link.cleanup else '')
                graph_output['nodes'].append(dict(type='link', name='link:'+link.unique, id=link_graph_id,
                                                  status=link.status, operation=operation.id, img=link.ability.tactic or '',
                                                  attrs=dict(status=link.status, name=display_name),
                                                  timestamp=self._format_timestamp(link.created)))

                if not previous_link_graph_id:
                    graph_output['links'].append(dict(source=operation.id, target=link_graph_id, type='next_link'))
                else:
                    graph_output['links'].append(dict(source=previous_link_graph_id, target=link_graph_id,
                                                      type='next_link'))
                previous_link_graph_id = link_graph_id

                # Link the step to the corresponding agent
                for agent in agents:
                    if agent.paw == link.paw:
                        graph_output['links'].append(dict(source=id_store['agent' + agent.unique], target=link_graph_id,
                                                          type='next_link'))

        return graph_output

    async def build_attackpath_d3(self, operation_ids):
        """Build the graph that shows which step on which agent started another agent.

        :param operation_ids: ids of the operations; only their agents and steps are shown
        :return: dictionary with the lists nodes and links
        """
        graph_output = dict(nodes=[], links=[])
        id_store = dict(c2=0)
        graph_output['nodes'].append(dict(name="C2 Server", type='c2', label='server', id=0, img='server',
                                          attrs=self._contact_settings()))

        operations = [op for op_id in operation_ids for op in await self.data_svc.locate('operations',
                                                                                         match=dict(id=op_id))]

        agents = agents_of(operations)
        self._add_agents_to_d3(agents.values(), id_store, graph_output)

        for agent in agents.values():
            if agent.origin_link_id:
                operation = await self.app_svc.find_op_with_link(agent.origin_link_id)
                if operation in operations:
                    link = next((lnk for lnk in operation.chain if lnk.id == agent.origin_link_id), None)
                    # Caldera also finds steps that are only suggested; they started no agent. A step may name no agent.
                    if not link or link.paw not in agents:
                        continue
                    link_graph_id = id_store['link' + link.unique] = max(id_store.values()) + 1
                    graph_output['nodes'].append(dict(type='link', name=link.ability.technique_name, id=link_graph_id,
                                                      status=link.status, operation=operation.id,
                                                      img=link.ability.tactic or '',
                                                      attrs=dict(status=link.status, name=link.ability.name),
                                                      timestamp=self._format_timestamp(link.created)))
                    graph_output['links'].append(dict(source=id_store['agent' + agents[link.paw].unique], target=link_graph_id,
                                                      type='next_link'))
                    graph_output['links'].append(dict(source=link_graph_id, target=id_store['agent' + agent.unique],
                                                      type='next_link'))
        return graph_output

    async def build_fact_d3(self, operation_ids):
        """Build the graph of the facts of operations and the relationships between them. A fact that no other one leads to hangs on its operation.

        :param operation_ids: ids of operations that exist
        :return: dictionary with the lists nodes and links
        :raises IndexError: there is no operation with one of the ids
        """
        graph_output = dict(nodes=[], links=[])
        id_store = dict(default=0)

        for op_id in operation_ids:
            operation = (await self.data_svc.locate('operations', match=dict(id=op_id)))[0]
            graph_output['nodes'].append(dict(name=operation.name, type='operation', id=op_id, img='operation',
                                              timestamp=self._format_timestamp(operation.created)))
            op_nodes, op_links = [], []
            nodes_by_fact = {}
            all_facts = await operation.all_facts()
            for fact in all_facts:
                node = nodes_by_fact.get(fact.unique)
                if node:
                    # the fact source and the operation may both hold it, for example when a user adds a relationship
                    self._add_lists(node['attrs'], self._get_pub_attrs(fact))
                else:
                    id_store['fact' + fact.unique] = node_id = max(id_store.values()) + 1
                    node = dict(name=fact.trait, id=node_id, type='fact', operation=op_id,
                                attrs=self._get_pub_attrs(fact), img='fact',
                                timestamp=fact.created.strftime('%Y-%m-%dT%H:%M:%S'))
                    op_nodes.append(node)
                    nodes_by_fact[fact.unique] = node

                if operation.source and fact in operation.source.facts:
                    d3_link = dict(source=op_id, target=node['id'], type='relationship')
                    op_links.append(d3_link)

            all_relationships = await operation.all_relationships()
            node_ids = {node['id'] for node in op_nodes}
            for relationship in all_relationships:
                # an operation that an older Caldera saved may hold a relationship without a target
                if relationship.edge and relationship.target and relationship.target.value:
                    d3_link = dict(source=id_store.get('fact' + relationship.source.unique),
                                   target=id_store.get('fact' + relationship.target.unique),
                                   type='relationship', edge=relationship.edge)
                    # Caldera keeps the relationship of a fact that is deleted or has the score 0
                    if d3_link['source'] in node_ids and d3_link['target'] in node_ids:
                        op_links.append(d3_link)

            self._link_nontargeted_facts(op_nodes, op_links, op_id)

            graph_output['nodes'].extend([n for n in op_nodes if n not in graph_output['nodes']])
            # an operation may hold a relationship twice, once from a step and once from a user
            for d3_link in op_links:
                if d3_link not in graph_output['links']:
                    graph_output['links'].append(d3_link)

        return graph_output

    async def build_tactic_d3(self, operation_ids):
        return await self._build_prop_d3(operation_ids, 'tactic')

    async def build_technique_d3(self, operation_ids):
        return await self._build_prop_d3(operation_ids, 'technique_name')

    async def _build_prop_d3(self, operation_ids, prop):
        """Build a graph of each operation in which steps that follow each other with the same tactic or technique share a node.

        :param operation_ids: ids of operations that exist
        :param prop: attribute of an ability to group by, 'tactic' or 'technique_name'
        :return: dictionary with the lists nodes and links
        :raises IndexError: there is no operation with one of the ids
        """
        graph_output = dict(nodes=[], links=[])
        id_store = dict(default=0)

        for op_id in operation_ids:
            operation = (await self.data_svc.locate('operations', match=dict(id=op_id)))[0]
            graph_output['nodes'].append(dict(name=operation.name, type='operation', id=op_id, img='operation',
                                              timestamp=self._format_timestamp(operation.created)))
            previous_prop_graph_id = None
            if len(operation.chain) > 0:
                for p, lnks in self._get_by_prop_order(operation.chain, prop):
                    i = max(id_store.values()) + 1
                    p = p or ''  # as for the other graphs: an ability can leave it out, the page needs a text
                    prop_graph_id = id_store[prop + p + str(i)] = i
                    p_attrs = {prop: p}
                    p_attrs.update({lnk.unique: lnk.ability.name for lnk in lnks})
                    graph_output['nodes'].append(dict(type=prop, name=p, id=prop_graph_id, operation=op_id,
                                                      attrs=p_attrs, img=p,
                                                      timestamp=self._format_timestamp(lnks[0].created)))

                    if not previous_prop_graph_id:
                        graph_output['links'].append(dict(source=op_id, target=prop_graph_id, type='next_link'))
                    else:
                        graph_output['links'].append(
                            dict(source=previous_prop_graph_id, target=prop_graph_id, type='next_link'))
                    previous_prop_graph_id = prop_graph_id
        return graph_output

    @staticmethod
    def _add_agents_to_d3(agents, id_store, graph_output):
        """Add a node for each agent that the graph does not have yet, with a link from the server, whose node has the id 0.

        :param agents: the agents to add
        :param id_store: {'agent' and the unique name of the agent: id of its node}; new agents are added
        :param graph_output: the graph with the lists nodes and links, which is extended
        """
        for agent in agents:
            if 'agent' + agent.unique not in id_store.keys():
                id_store['agent' + agent.unique] = max(id_store.values()) + 1
                node = dict(name=f'{agent.paw} ({agent.display_name})', id=id_store['agent' + agent.unique], group=agent.group,
                            type='agent', img=agent.platform, timestamp=agent.created.strftime('%Y-%m-%dT%H:%M:%S'),
                            attrs=dict(host=agent.host, group=agent.group, platform=agent.platform, paw=agent.paw))
                graph_output['nodes'].append(node)

                link = dict(source=0, target=id_store['agent' + agent.unique], type='agent_contact')
                graph_output['links'].append(link)

    @staticmethod
    def generate_ttps(operations, key_by_tid=False):
        """Collect the tactics that operations used, with their techniques and steps. Cleanup steps are left out.

        :param operations: the operations
        :param key_by_tid: True for techniques as {id: name}, as the report needs them, False for {name: id}
        :return: {tactic: dictionary with name, techniques and steps, the ability names by operation name}, sorted by tactic
        """
        ttps = dict()
        for op in operations:
            for link in op.chain:
                if not link.cleanup:
                    tactic_name = link.ability.tactic or ''
                    if tactic_name not in ttps.keys():
                        ttps[tactic_name] = DebriefService._generate_new_tactic_entry(op, tactic_name, link, key_by_tid=key_by_tid)
                    else:
                        DebriefService._update_tactic_entry(ttps[tactic_name], op.name, link, key_by_tid=key_by_tid)
        return dict(sorted(ttps.items()))

    @staticmethod
    def _generate_new_tactic_entry(operation, tactic_name, link, key_by_tid=False):
        """Make the entry of a tactic from the first step that has it.

        :param operation: the operation of the step
        :param tactic_name: the tactic, '' if the ability has none
        :param link: the step
        :param key_by_tid: True for techniques as {id: name}, False for {name: id}
        :return: dictionary with name, techniques and steps, the ability names by operation name
        """
        exact_tid = (link.ability.technique_id or '').strip().upper()
        return dict(
            name=tactic_name,
            techniques={exact_tid: link.ability.technique_name} if key_by_tid else {link.ability.technique_name: exact_tid},
            steps={operation.name: [link.ability.name]}
        )

    @staticmethod
    def _update_tactic_entry(tactic_entry_dict, op_name, link, key_by_tid=False):
        """Add the technique and the ability of a step to the entry of its tactic, each only once.

        :param tactic_entry_dict: the entry from _generate_new_tactic_entry, which is changed
        :param op_name: name of the operation of the step
        :param link: the step
        :param key_by_tid: as when the entry was made: True for techniques as {id: name}, False for {name: id}
        """
        technique_info = tactic_entry_dict['techniques']
        step_info = tactic_entry_dict['steps']
        exact_tid = (link.ability.technique_id or '').strip().upper()
        if not key_by_tid and link.ability.technique_name not in technique_info.keys():
            technique_info[link.ability.technique_name] = exact_tid
        if key_by_tid and exact_tid not in technique_info.keys():
            technique_info[exact_tid] = link.ability.technique_name
        if op_name not in step_info.keys():
            step_info[op_name] = [link.ability.name]
        elif link.ability.name not in step_info[op_name]:
            step_info[op_name].append(link.ability.name)

    @staticmethod
    def _get_pub_attrs(fact):
        """Return what the fact graph shows of a fact: a new dictionary of its public attributes, with a list of its own for `links`
        and the name of its origin type, or None for a fact without one."""
        filtered_fact = {k: v for k, v in vars(fact).items() if not k.startswith('_')}
        filtered_fact['origin_type'] = getattr(filtered_fact['origin_type'], 'name', None)
        temp = []
        for lnk in filtered_fact['links']:
            temp.append(lnk)
        filtered_fact['links'] = temp
        return filtered_fact

    @staticmethod
    def _add_lists(attrs, others):
        """Add what the lists of the same fact hold, such as who found it. The lists of the facts themselves stay as they are."""
        for name, value in others.items():
            if isinstance(value, list):
                attrs[name] = attrs[name] + [item for item in value if item not in attrs[name]]

    @staticmethod
    def _get_by_prop_order(chain, prop):
        """Group the steps of a chain that follow each other and have the same value of `prop`, such as the same tactic.
        A value that comes back later gets a group of its own. A clean-up step goes into the group before it.

        :return: list of (value, steps) in the order of the chain
        """
        current = getattr(chain[0].ability, prop)
        ordered = [(current, [chain[0]])]
        for lnk in chain[1:]:
            if getattr(lnk.ability, prop) != current and lnk.cleanup == 0:
                current = getattr(lnk.ability, prop)
                ordered.append((current, [lnk]))
            else:
                ordered[-1][1].append(lnk)
        return ordered

    @staticmethod
    def _format_timestamp(timestamp):
        return timestamp.replace(" ", "T")

    @staticmethod
    def _link_nontargeted_facts(op_nodes, op_links, op_id):
        for n in op_nodes:
            target_links = [lnk for lnk in op_links if lnk['target'] == n['id']]
            if not target_links:
                d3_link = dict(source=op_id, target=n['id'], type='relationship')
                op_links.append(d3_link)

    @staticmethod
    def _may_use(operation, fact):
        """Core tells which facts an operation leaves to the other team. A core without that rule uses them all."""
        belongs_to_other_team = getattr(fact, 'belongs_to_other_team', None)
        return belongs_to_other_team is None or not belongs_to_other_team(operation.access)

    async def build_topology(self, operation_ids):
        """Build network topology data: hosts, subnets, edges, steps grouped by host."""
        operations = []
        for op_id in operation_ids:
            matches = await self.data_svc.locate('operations', match=dict(id=op_id))
            if matches:
                operations.append(matches[0])

        hosts = {}       # keyed by agent paw or discovered-ip
        edges = []
        steps_by_host = {}
        all_ips = {}     # ip -> host_id mapping for subnet grouping

        # --- Compromised hosts (agents) ---
        paw_to_host = {}
        agents = agents_of(operations)
        for paw, agent in agents.items():
            ips = list(getattr(agent, 'host_ip_addrs', []) or [])
            hosts[paw] = dict(
                id=paw,
                hostname=agent.host,
                ips=ips,
                platform=agent.platform,
                compromised=True,
                agent_paw=paw,
                privilege=getattr(agent, 'privilege', ''),
                username=getattr(agent, 'username', ''),
                contact=getattr(agent, 'contact', 'HTTP'),
                is_pivot=bool(getattr(agent, 'proxy_receivers', None)),
                step_count=0,
                origin_agent=None,
            )
            paw_to_host[paw] = paw
            for ip in ips:
                all_ips[ip] = paw

        # --- C2 node ---
        c2_config = {k: v for k, v in self.get_config().items() if k.startswith('app.')}
        hosts['c2'] = dict(
            id='c2',
            hostname='C2 Server',
            ips=[c2_config.get('app.contact.http', '')],
            platform='server',
            compromised=True,
            agent_paw=None,
            privilege='',
            username='',
            step_count=0,
            origin_agent=None,
        )

        # --- Steps by host ---
        # Also build an ordered list of (step_index, paw, step_data) for replay sequencing
        replay_sequence = []  # ordered list of {paw, step, index}

        for op in operations:
            for agent in (op.agents or []):
                paw = agent.paw
                if paw not in steps_by_host:
                    steps_by_host[paw] = []

            step_idx = 0
            for link in (op.chain or []):
                if link.cleanup:
                    continue
                paw = link.paw
                if paw not in steps_by_host:
                    steps_by_host[paw] = []
                step_data = dict(
                    id=str(link.id),
                    ability_name=link.ability.name,
                    tactic=link.ability.tactic,
                    technique_id=link.ability.technique_id,
                    technique_name=link.ability.technique_name,
                    status=link.status,
                    finish=link.finish or '',
                    facts_count=len([f for f in link.facts if f.score > 0]),
                    command=link.command,
                )
                steps_by_host[paw].append(step_data)
                replay_sequence.append(dict(paw=paw, step=step_data, index=step_idx))
                step_idx += 1
                if paw in hosts:
                    hosts[paw]['step_count'] = len(steps_by_host[paw])

        # --- Build edges from chain order + origin_link_id ---
        # First: explicit lateral movement via origin_link_id
        agents_with_origin = set()
        steps = {link.id: link for op in operations for link in op.chain or []}
        for agent in agents.values():
            origin_link = steps.get(agent.origin_link_id)
            if origin_link and origin_link.paw in hosts:
                hosts[agent.paw]['origin_agent'] = origin_link.paw
                edges.append(dict(
                    source=origin_link.paw, target=agent.paw,
                    type='lateral_movement',
                    technique=f'{origin_link.ability.technique_id} {origin_link.ability.technique_name}',
                ))
                agents_with_origin.add(agent.paw)

        # Second: agents without origin_link_id connect directly to C2
        # Only agents with an explicit origin_link_id (lateral movement) get
        # agent-to-agent edges (handled above). All others beacon to C2 directly.
        seen_paws = set()
        edge_pairs = set()
        for item in replay_sequence:
            paw = item['paw']
            if paw in hosts and paw not in seen_paws:
                if paw not in agents_with_origin:
                    edge_pair = ('c2', paw)
                    if edge_pair not in edge_pairs:
                        edges.append(dict(source='c2', target=paw,
                                          type='initial_access', technique='Initial Access'))
                        edge_pairs.add(edge_pair)
                seen_paws.add(paw)

        # An operation whose agents ran no step gets no edge and no step: a movement
        # and a step outcome are only drawn from a link that actually ran (above). Such
        # agents still appear as hosts, but the map invents neither a connection between
        # them nor a successful step that never happened.

        # --- Discovered hosts (from operation facts + knowledge svc) ---
        discovered_ips = set()
        knowledge_svc = self.services.get('knowledge_svc')
        for op in operations:
            all_facts = list(await op.all_facts())
            # Also query knowledge_svc for facts in the operation's source that the operation may use
            source = getattr(op, 'source', None)
            source_id = str(getattr(source, 'id', '')) if source else ''
            if knowledge_svc and source_id:
                try:
                    kb_facts = await knowledge_svc.get_facts(
                        criteria=dict(source=source_id, trait='remote.host.ip')
                    )
                    for kf in (kb_facts or []):
                        if self._may_use(op, kf):
                            all_facts.append(kf)
                    kb_fqdn = await knowledge_svc.get_facts(
                        criteria=dict(source=source_id, trait='remote.host.fqdn')
                    )
                    for kf in (kb_fqdn or []):
                        if self._may_use(op, kf):
                            all_facts.append(kf)
                except Exception:
                    pass
            for fact in all_facts:
                trait = getattr(fact, 'trait', '') or ''
                value = str(getattr(fact, 'value', '') or '')
                if not value:
                    continue

                # remote.host.ip or remote.host.fqdn → discovered host
                if trait == 'remote.host.ip' and value not in all_ips and value not in discovered_ips:
                    discovered_ips.add(value)
                    host_id = f'discovered-{value}'
                    hosts[host_id] = dict(
                        id=host_id,
                        hostname=value,
                        ips=[value],
                        platform='unknown',
                        compromised=False,
                        agent_paw=None,
                        privilege='',
                        username='',
                        step_count=0,
                        origin_agent=None,
                        discovered_by=list(getattr(fact, 'collected_by', []) or []),
                        intel=[],
                    )
                    all_ips[value] = host_id

                # Collect intel for discovered hosts
                if trait.startswith('remote.host.') and value in all_ips:
                    hid = all_ips[value]
                    if hid.startswith('discovered-') and 'intel' in hosts.get(hid, {}):
                        hosts[hid]['intel'].append(dict(trait=trait, value=value))

        # --- Build subnets from IPs ---
        # Each host goes in ONE subnet only (its primary/first non-docker IP).
        # Docker bridge IPs (172.17-31.x.x) are deprioritized.
        subnet_map = {}  # cidr -> set of host_ids
        assigned_hosts = set()

        for host_id, host in hosts.items():
            if host_id == 'c2':
                continue
            ips = host.get('ips') or []
            # Pick best IP: prefer non-172.1x (non-Docker bridge) IPs
            primary_ip = None
            for ip in ips:
                subnet = self._ip_to_subnet(ip)
                if subnet and not ip.startswith('172.'):
                    primary_ip = ip
                    break
            if not primary_ip:
                for ip in ips:
                    subnet = self._ip_to_subnet(ip)
                    if subnet:
                        primary_ip = ip
                        break
            if primary_ip:
                subnet_cidr = self._ip_to_subnet(primary_ip)
                subnet_map.setdefault(subnet_cidr, set()).add(host_id)
                assigned_hosts.add(host_id)
                # Store primary IP on host for display
                host['primary_ip'] = primary_ip

        # Hosts with no valid IP go to "Unknown" subnet
        ungrouped = [hid for hid in hosts if hid != 'c2' and hid not in assigned_hosts]
        if ungrouped:
            subnet_map['Unknown'] = set(ungrouped)

        # Also include empty subnets from agent secondary IPs (networks the agent can see)
        for host_id, host in hosts.items():
            if host_id == 'c2':
                continue
            for ip in (host.get('ips') or []):
                subnet_cidr = self._ip_to_subnet(ip)
                if subnet_cidr and subnet_cidr not in subnet_map:
                    subnet_map[subnet_cidr] = set()  # empty subnet — visible but no hosts

        # Order subnets by chain appearance (first agent in each subnet determines position)
        subnet_order = []
        seen_subnets = set()
        # First pass: order by replay_sequence (chain order)
        for item in replay_sequence:
            paw = item['paw']
            host = hosts.get(paw)
            if host and host.get('primary_ip'):
                cidr = self._ip_to_subnet(host['primary_ip'])
                if cidr and cidr not in seen_subnets:
                    subnet_order.append(cidr)
                    seen_subnets.add(cidr)
        # Add any remaining subnets (empty ones, etc.) alphabetically
        for cidr in sorted(subnet_map.keys()):
            if cidr not in seen_subnets:
                subnet_order.append(cidr)
                seen_subnets.add(cidr)

        subnets = [
            dict(cidr=cidr, label=cidr, hosts=sorted(subnet_map.get(cidr, set())))
            for cidr in subnet_order
        ]

        # --- Compute path_to_c2 for each host (for beacon animation) ---
        # Build parent map from edges: target → source
        parent_map = {}
        for e in edges:
            if e['target'] != 'c2':
                parent_map[e['target']] = e['source']

        path_to_c2 = {}
        for host_id in hosts:
            if host_id == 'c2':
                continue
            path = [host_id]
            current = host_id
            visited = set()
            while current in parent_map and current not in visited:
                visited.add(current)
                current = parent_map[current]
                path.append(current)
            path_to_c2[host_id] = path  # e.g. ['db01', 'dc01', 'proxy01', 'web01', 'c2']

        return dict(
            subnets=subnets,
            hosts=hosts,
            edges=edges,
            steps_by_host=steps_by_host,
            replay_sequence=replay_sequence,
            path_to_c2=path_to_c2,
        )

    @staticmethod
    def _ip_to_subnet(ip_str):
        """Convert an IP string to a /24 subnet string."""
        try:
            parts = ip_str.strip().split('.')
            if len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                return f'{parts[0]}.{parts[1]}.{parts[2]}.0/24'
        except (ValueError, AttributeError):
            pass
        return None
