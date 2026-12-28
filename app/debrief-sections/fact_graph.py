from plugins.debrief.app.utility.base_report_section import BaseReportSection, PORTRAIT_CONTENT_WIDTH


class DebriefReportSection(BaseReportSection):
    """Section of the report with the graph of the facts that the operations found."""

    def __init__(self):
        """Set the name, title and description of the section."""
        super().__init__()
        self.id = 'fact-graph'
        self.display_name = 'Fact Graph'
        self.section_title = 'FACT GRAPH'
        self.description = 'This graph displays the facts discovered by the operations run. Facts are attached to ' \
                           'the operation where they were discovered. Facts are also attached to the facts that led ' \
                           'to their discovery. For readability, only the first 15 facts discovered in an operation ' \
                           'are included in the graph. Larger operations may have their fact count limited for readability.'

    async def generate_section_elements(self, styles, **kwargs):
        """Build the section with the graph of the facts.

        :param styles: style sheet of the report, by name of the style
        :param kwargs: what the report gives to every section; graph_files has the path of each SVG file by name, here fact is used
        :return: list of flowables, empty if the report has no such graph
        """
        flowable_list = []
        path = kwargs.get('graph_files', {}).get('fact')
        if path:
            # Keep the title, description, and graph grouped together to avoid page break in the middle.
            flowable_list.append(self.generate_grouped_graph_section_flowables(styles, path, PORTRAIT_CONTENT_WIDTH))

        return flowable_list
