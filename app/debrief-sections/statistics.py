from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from plugins.debrief.app.utility.base_report_section import BaseReportSection
from plugins.debrief.app.utility.operation_agents import agents_of
from plugins.debrief.app.objects.c_story import Story


class DebriefReportSection(BaseReportSection):
    """Section of the report with numbers over all operations, and a table with the state, planner, objective and end of each one."""

    def __init__(self):
        super().__init__()
        self.id = 'statistics'
        self.display_name = 'Statistics'
        self.section_title = 'STATISTICS'
        self.description = 'An operation\'s planner makes up the decision making process. It contains logic for how ' \
                           'a running operation should make decisions about which abilities to use and in what order.' \
                           ' An objective is a collection of fact targets, called goals, which can be tied to ' \
                           'adversaries. During the course of an operation, every time the planner is evaluated, the ' \
                           'current objective status is evaluated in light of the current knowledge of the ' \
                           'operation, with the operation completing should all goals be met.'

    async def generate_section_elements(self, styles, **kwargs):
        """Build the summary over all operations and the table with one row for each.

        :param styles: style sheet of the report, by name of the style
        :param kwargs: what the report gives to every section; operations is used here
        :return: list of flowables, empty without operations in kwargs
        """
        flowable_list = []
        if 'operations' not in kwargs:
            return flowable_list

        operations = kwargs.get('operations', [])
        flowable_list.append(self.generate_section_title_and_description(styles))

        # --- Campaign Summary ---
        flowable_list.append(self._build_campaign_summary(operations, styles))
        flowable_list.append(Spacer(1, 10))

        # --- Per-Operation Table ---
        data = [['Name', 'State', 'Planner', 'Objective', 'Time']]
        for o in operations:
            finish = o.finish if o.finish else 'Not finished'
            planner, objective = (held.name if held else '' for held in (o.planner, o.objective))
            data.append([o.name, o.state, planner, objective, finish])
        flowable_list.append(self.generate_table(data, [2.6*inch, .8*inch, 1.0*inch, 1.2*inch, 1.4*inch]))

        return flowable_list

    def _build_campaign_summary(self, operations, styles):
        """Build a key-value summary table with aggregate campaign metrics."""
        all_links = []
        tactics = set()
        techniques = set()

        for op in operations:
            for link in (getattr(op, 'chain', []) or []):
                if getattr(link, 'cleanup', 0):
                    continue
                all_links.append(link)
                ability = getattr(link, 'ability', None)
                if ability:
                    tactic = getattr(ability, 'tactic', None)
                    tid = getattr(ability, 'technique_id', None)
                    if tactic:
                        tactics.add(tactic)
                    if tid:
                        techniques.add(tid)

        # Status counts
        status_counts = {}
        for link in all_links:
            status = getattr(link, 'status', None)
            name = self.status_name(status)
            status_counts[name] = status_counts.get(name, 0) + 1

        status_str = ', '.join(f'{v} {k}' for k, v in sorted(status_counts.items(), key=lambda x: -x[1]))

        # Build key-value pairs
        rows = [
            ['Metric', 'Value'],
            ['Operations', str(len(operations))],
            ['Total Steps', str(len(all_links))],
            ['Steps by Status', status_str or 'N/A'],
            ['Unique Agents', str(len(agents_of(operations)))],
            ['Unique Tactics', str(len(tactics))],
            ['Unique Techniques', str(len(techniques))],
        ]

        rows[1:] = [[Story.get_table_object(val) for val in row] for row in rows[1:]]
        tbl = Table(rows, colWidths=[1.5 * inch, 5.5 * inch], repeatRows=1)
        tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.maroon),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('FONTNAME', (0, 1), (0, -1), 'Helvetica-Bold'),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 3),
            ('RIGHTPADDING', (0, 0), (-1, -1), 3),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.white),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.black),
        ]))
        for i in range(1, len(rows)):
            bg = colors.lightgrey if i % 2 == 0 else colors.whitesmoke
            tbl.setStyle(TableStyle([('BACKGROUND', (0, i), (-1, i), bg)]))
        return tbl
