from plugins.debrief.app.utility.base_report_section import BaseReportSection, PORTRAIT_CONTENT_WIDTH


class DebriefReportSection(BaseReportSection):
    """Section of the report with the graph of the tactics in the order in which the operations used them."""

    def __init__(self):
        super().__init__()
        self.id = 'tactic-graph'
        self.display_name = 'Tactic Graph'
        self.section_title = 'TACTIC GRAPH'
        self.description = 'This graph displays the order of tactics executed by the operation. A tactic explains ' \
                           'the general purpose or the "why" of a step.'

    async def generate_section_elements(self, styles, **kwargs):
        """Build the section with the graph of the tactics.

        :param styles: style sheet of the report, by name of the style
        :param kwargs: what the report gives to every section; graph_files has the path of each SVG file by name, here tactic is used
        :return: list of flowables, empty if the report has no such graph
        """
        flowable_list = []
        path = kwargs.get('graph_files', {}).get('tactic')
        if path:
            # Keep the title, description, and graph grouped together to avoid page break in the middle.
            flowable_list.append(self.generate_grouped_graph_section_flowables(styles, path, PORTRAIT_CONTENT_WIDTH))

        return flowable_list
