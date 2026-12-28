from plugins.debrief.app.utility.base_report_section import BaseReportSection, PORTRAIT_CONTENT_WIDTH


class DebriefReportSection(BaseReportSection):
    """Section of the report with the graph of the attack path: which host led to which, and how the agent was started there."""

    def __init__(self):
        super().__init__()
        self.id = 'attackpath-graph'
        self.display_name = 'Attack Path Graph'
        self.section_title = 'ATTACK PATH GRAPH'
        self.description = 'This graph displays the attack path of hosts compromised by Caldera. Source and target ' \
                           'hosts are connected by the method of execution used to start the agent on the target host.'

    async def generate_section_elements(self, styles, **kwargs):
        """Build the section with the graph of the attack path.

        :param styles: style sheet of the report, by name of the style
        :param kwargs: what the report gives to every section; graph_files has the path of each SVG file by name, here attackpath is used
        :return: list of flowables, empty if the report has no such graph
        """
        flowable_list = []
        path = kwargs.get('graph_files', {}).get('attackpath')
        if path:
            # Keep the title, description, and graph grouped together to avoid page break in the middle.
            flowable_list.append(self.generate_grouped_graph_section_flowables(styles, path, PORTRAIT_CONTENT_WIDTH))

        return flowable_list
