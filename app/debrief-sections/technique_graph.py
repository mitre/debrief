from plugins.debrief.app.utility.base_report_section import BaseReportSection, PORTRAIT_CONTENT_WIDTH


class DebriefReportSection(BaseReportSection):
    """Section of the report with the graph of the techniques in the order in which the operations used them."""

    def __init__(self):
        super().__init__()
        self.id = 'technique-graph'
        self.display_name = 'Technique Graph'
        self.section_title = 'TECHNIQUE GRAPH'
        self.description = 'This graph displays the order of techniques executed by the operation. A technique ' \
                           'explains the technical method or the "how" of a step.'

    async def generate_section_elements(self, styles, **kwargs):
        """Build the section with the graph of the techniques.

        :param styles: style sheet of the report, by name of the style
        :param kwargs: what the report gives to every section; graph_files has the path of each SVG file by name, here technique is used
        :return: list of flowables, empty if the report has no such graph
        """
        flowable_list = []
        path = kwargs.get('graph_files', {}).get('technique')
        if path:
            # Keep the title, description, and graph grouped together to avoid page break in the middle.
            flowable_list.append(self.generate_grouped_graph_section_flowables(styles, path, PORTRAIT_CONTENT_WIDTH))

        return flowable_list
