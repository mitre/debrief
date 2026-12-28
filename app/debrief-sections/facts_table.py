import logging

from reportlab.lib.units import inch
from reportlab.platypus import Paragraph
from reportlab.platypus.flowables import KeepTogetherSplitAtTop

from html import escape

from plugins.debrief.app.utility.base_report_section import BaseReportSection

TABLE_CHAR_LIMIT = 1050
EXCEEDS_MSG = '... <font color="maroon"><i>(Value exceeds table cell character limit)</i></font>'


class DebriefReportSection(BaseReportSection):
    """Section of the report with a table of facts for each operation: value, score, source, and the commands that found them."""

    def __init__(self):
        """Set the name, title and description of the section, and its log. The title has a place for the name of the operation."""
        super().__init__()
        self.id = 'facts-table'
        self.display_name = 'Operation Facts Table'
        self.section_title = 'FACTS FOUND IN OPERATION <font name=Courier-Bold size=17>%s</font>'
        self.description = 'The table below displays the facts found in the operation, the command run and the agent ' \
                           'that found the fact. Every fact, by default, gets a score of 1. If a host.user.password ' \
                           'fact is important or has a high chance of success if used, you may assign it a score of ' \
                           '5. When an ability uses a fact to fill in a variable, it will use those with the highest ' \
                           'scores first. A fact with a score of 0, is blacklisted - meaning it cannot be used in ' \
                           'an operation.'
        self.log = logging.getLogger('DebriefFactsTable')

    async def generate_section_elements(self, styles, **kwargs):
        """Build a title and a table of facts for each operation.

        :param styles: style sheet of the report, by name of the style
        :param kwargs: what the report gives to every section; operations, agents and selected_sections are used here
        :return: list of flowables, empty without operations in kwargs
        """
        flowable_list = []
        if 'operations' in kwargs:
            operations = kwargs.get('operations', [])
            for o in operations:
                flowable_list.append(
                    KeepTogetherSplitAtTop([
                        Paragraph(self.section_title % escape(o.name.upper()), styles['Heading2']),
                        Paragraph(self.description, styles['Normal'])
                    ])
                )
                selected_sections = kwargs.get('selected_sections', [])
                flowable_list.append(await self._generate_facts_table(o, selected_sections, kwargs.get('agents')))
        return flowable_list

    def _origin_name(self, f):
        """Return the name of the origin of the fact f, such as IMPORTED, or None if it has none. An origin without a name is read from its text."""
        ot = getattr(f, 'origin_type', None)
        return getattr(ot, 'name', None) or (str(ot).split('.')[-1].split(':')[0].strip('>') if ot else None)

    def _generate_fact_table_cmd(self, curr_fact, link_by_id):
        """Return the commands of the steps that found a fact, as markup with one command per line.

        :param curr_fact: the fact
        :param link_by_id: steps of the operation by ID
        :return: the commands, or "No Command" with the origin of the fact
        """
        origin = (self._origin_name(curr_fact) or '').upper()
        commands = set()
        for lid in (getattr(curr_fact, 'links', []) or []):
            lnk = link_by_id.get(lid)
            if lnk and getattr(lnk, 'command', None):
                try:
                    commands.add(lnk.decode_bytes(lnk.command))
                except Exception:
                    commands.add(str(lnk.command))
        return '<br />'.join(sorted(escape(c) for c in commands if c)) if commands else f'No Command ({origin or "UNKNOWN"})'

    def _generate_fact_source_cell(self, curr_fact, linked_paws, link_by_id, op_source_id, trait, white_traits):
        """Return the text for the source of a fact: White Card, Imported, or the agents that found it. If none of these is known: its source ID, shortened.

        :param curr_fact: the fact
        :param linked_paws: paws that stand in the table of agents, so they become links
        :param link_by_id: steps of the operation by ID
        :param op_source_id: ID of the fact source of the operation
        :param trait: trait of the fact, as the table shows it
        :param white_traits: traits that count as White Card if they come from that fact source
        :return: markup for the cell
        """
        source_cell = None
        fact_source_id = str(getattr(curr_fact, 'source', '') or '')
        origin = (self._origin_name(curr_fact) or '').upper()

        # --- provenance: White Card vs Imported vs runtime PAWs ---
        is_whitecard = (
            white_traits and origin == 'IMPORTED' and
            fact_source_id == op_source_id and
            trait in white_traits
        )

        if is_whitecard:
            source_cell = 'White Card'
        elif origin == 'IMPORTED':
            source_cell = 'Imported'
        else:
            # Runtime -> show PAWs that collected the fact
            paws = set(getattr(curr_fact, 'collected_by', []) or [])
            if not paws:
                for lid in (getattr(curr_fact, 'links', []) or []):
                    lnk = link_by_id.get(lid)
                    if lnk:
                        lnk_paw = getattr(lnk, 'paw', None)
                        if lnk_paw:
                            paws.add(lnk_paw)
            if paws:
                paws = sorted(paws)
                source_cell = ', '.join(
                    f'<link href="#agent-{escape(p)}" color="blue">{escape(p)}</link>' if p in linked_paws else escape(p)
                    for p in paws
                )
        if not source_cell:
            self.log.debug(f'[FACTS] no paws/whitecard/imported match; fallback to source id {fact_source_id}')
            src = escape(fact_source_id)
            source_cell = (f'{src[:3]}..{src[-3:]}' if len(src) >= 6 else (src or '—'))

        return source_cell

    def _generate_fact_table_row(self, curr_fact, linked_paws, link_by_id, op_source_id, white_traits):
        """Return the cells of one fact: trait, value, score, source and commands, as markup. A long value is cut at TABLE_CHAR_LIMIT.

        :param curr_fact: the fact
        :param linked_paws: paws that stand in the table of agents
        :param link_by_id: steps of the operation by ID
        :param op_source_id: ID of the fact source of the operation
        :param white_traits: traits that count as White Card
        """
        # --- fields ---
        trait = escape((getattr(curr_fact, 'trait', '') or '').replace('\n', '').replace('\r', ''))
        raw_value = getattr(curr_fact, 'value', '')
        score = getattr(curr_fact, 'score', 0)

        source_cell = self._generate_fact_source_cell(curr_fact, linked_paws, link_by_id, op_source_id, trait, white_traits)
        command_value = self._generate_fact_table_cmd(curr_fact, link_by_id)

        # --- value truncation for layout ---
        # Truncate raw text first, then escape to avoid splitting HTML entities
        if isinstance(raw_value, str):
            truncated = raw_value if len(raw_value) < TABLE_CHAR_LIMIT else (raw_value[:TABLE_CHAR_LIMIT])
            val_cell = escape(truncated) + (EXCEEDS_MSG if len(raw_value) >= TABLE_CHAR_LIMIT else '')
        else:
            sval = str(raw_value) if raw_value is not None else ''
            truncated = sval if len(sval) < TABLE_CHAR_LIMIT else (sval[:TABLE_CHAR_LIMIT])
            val_cell = escape(truncated) + (EXCEEDS_MSG if len(sval) >= TABLE_CHAR_LIMIT else '')

        return [trait, val_cell, escape(str(score)), source_cell, command_value]

    async def _generate_facts_table(self, operation, selected_sections, agents=None, whitecard_metrics=None):
        """Build the table with all facts of an operation.

        :param operation: the operation
        :param selected_sections: names of the sections in the report; the paws become links only if agents is one of them
        :param agents: agents in the table of agents
        :param whitecard_metrics: dictionaries with the trait of each fact that counts as White Card, or None
        :return: the table
        """
        # Only an agent that stands in the agents table can be linked to: a link without a target stops the report
        linked_paws = {a.paw for a in agents or []} if 'agents' in (selected_sections or []) else set()
        self.log.debug(f'[FACTS] linked_paws={linked_paws} selected_sections={list(selected_sections or [])}')

        # Header
        fact_data = [['Trait', 'Value', 'Score', 'Source', 'Command Run']]
        link_by_id = {getattr(lnk, 'id', None): lnk for lnk in (getattr(operation, 'chain', []) or [])}

        # Normalize op source id once
        op_source_id = str(getattr(getattr(operation, 'source', None), 'id', '') or '')

        # Build a whitelist of traits that truly came from the op's white-card source (if provided)
        white_traits = {str(m.get('trait')).strip()
                        for m in (whitecard_metrics or [])
                        if m.get('trait')}

        facts = await operation.all_facts()

        for f in facts:
            fact_table_row = self._generate_fact_table_row(f, linked_paws, link_by_id, op_source_id, white_traits)
            fact_data.append(fact_table_row)

        # Score/Source at minimum width; Trait/Value/Command expand to fill
        return self.generate_table(fact_data, [1.1*inch, 2.1*inch, .4*inch, .55*inch, 2.85*inch], escape_html=False)
