from datetime import datetime, timezone
from reportlab.platypus import Paragraph, Spacer
from reportlab.platypus.flowables import KeepTogetherSplitAtTop

from plugins.debrief.app.utility.base_report_section import BaseReportSection


class DebriefReportSection(BaseReportSection):
    """First section of every report: title, time of the report, and what the document is about."""

    def __init__(self):
        super().__init__()
        self.id = 'main-summary'
        self.display_name = 'Main Summary'
        self.section_title = 'OPERATIONS DEBRIEF'
        self.description = 'This document covers the overall campaign analytics made up of the selected set of ' \
                           'operations. The below sections contain general metadata about the selected operations ' \
                           'as well as graphical views of the operations, the techniques and tactics used, and the ' \
                           'facts discovered by the operations. The following sections include a more in depth ' \
                           'review of each specific operation ran.'

    async def generate_section_elements(self, styles, **kwargs):
        """Build the start of the report. Changes the style Heading1 of the given styles for its title.

        :param styles: style sheet of the report, by name of the style
        :param kwargs: what the report gives to every section; not used here
        :return: list with one group of flowables
        """
        title = styles['Heading1']
        title.fontName = 'Helvetica-Bold'
        title.textColor = 'maroon'
        title.fontSize = 24
        timestamp = "<i>Generated on %s</i>" % datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

        flowables = [
            Paragraph(self.section_title, title),
            Spacer(1, 6),
            Paragraph(timestamp, styles['Normal']),
            Spacer(1, 12),
            Paragraph(self.description, styles['Normal']),
        ]

        return [KeepTogetherSplitAtTop(flowables)]
