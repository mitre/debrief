import logging

from html import escape
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, Spacer, Table, TableStyle
from reportlab.platypus.flowables import KeepTogetherSplitAtTop

from plugins.debrief.app.objects.c_story import Story
from plugins.debrief.attack_mapper import get_attack18

# Available content width for portrait pages (letter 8.5" - 2×0.75" margins)
PORTRAIT_CONTENT_WIDTH = 7.0 * inch
# Available content height for portrait pages (letter 11" - 2×1.0" margins, less the frame's padding)
PORTRAIT_CONTENT_HEIGHT = 8.8 * inch
# Tallest graph that still fits on a portrait page below its title and description
MAX_GRAPH_HEIGHT = 7.0 * inch
# Longest text of one table cell; the time to lay a cell out grows with the square of its length
MAX_CELL_TEXT = 5000
CELL_TEXT_CUT = '... <font color="maroon"><i>(Text exceeds table cell character limit)</i></font>'

SVGLIB_MISSING = ('Graph not included: the "svglib" package is not installed. '
                  'Install it with: pip install -r plugins/debrief/requirements.txt')


class ReportTable(Table):
    """A table that breaks between its rows, and inside a row only when that row does not fit on a page of its own."""

    def split(self, availWidth, availHeight):
        """Break the table for the space that is left. A row is broken inside only if it is too high for a page together with the heading rows above it.

        :param availWidth: width that is left, in points
        :param availHeight: height that is left, in points
        :return: list of the parts, as ReportLab expects it
        """
        self._calc(availWidth, availHeight)
        self.splitInRow = int(sum(self._rowHeights[:self.repeatRows + 1]) > PORTRAIT_CONTENT_HEIGHT)
        return super().split(availWidth, availHeight)


class BaseReportSection:
    """Base of all sections of the report: title, description, and helpers for graphs and tables. A section sets its texts and has generate_section_elements()."""

    _status_names = {
        0: 'success',
        -2: 'discarded',
        1: 'failure',
        124: 'timeout',
        -3: 'collected',
        -4: 'untrusted',
        -5: 'visibility',
    }

    def __init__(self):
        """Set texts that every section replaces with its own, and get the ATT&CK data for the detections."""
        self.id = 'base-section-template'
        self.display_name = 'Base Section Template'
        self.description = 'Base class for debrief report section'
        self.section_title = 'BASE SECTION HEADER'
        self._a18 = get_attack18()  # lazy-loaded ATT&CK v18 index

    def generate_section_title_and_description(self, styles):
        """Return grouped flowable containing section title and description."""

        flowable_list = [
            Paragraph(self.section_title, styles['Heading2']),
            Paragraph(self.description, styles['Normal']),
        ]
        return self.group_elements(flowable_list)

    def generate_grouped_graph_section_flowables(self, styles, graph_path, graph_width):
        """Return grouped flowable containing section title, description, and specified graph."""

        graph = self.generate_graph(graph_path, graph_width)
        if graph is None:
            graph = Paragraph(SVGLIB_MISSING, styles['Normal'])

        return self.group_elements([
            Paragraph(self.section_title, styles['Heading2']),
            Paragraph(self.description, styles['Normal']),
            Spacer(1, 10),
            graph
        ])

    @staticmethod
    def group_elements(flowable_list):
        """Group flowables together to avoid page breaks in the middle."""

        return KeepTogetherSplitAtTop(flowable_list)

    @staticmethod
    def generate_graph(svg_path, width):
        """Return the graph as an image, or None when svglib is not installed."""

        # svglib is LGPL, so some Caldera builds leave it out. Importing it here
        # keeps the sections that draw no graph working without it.
        try:
            from svglib.svglib import svg2rlg
        except ImportError:
            logging.getLogger('debrief_report_section').warning(SVGLIB_MISSING)
            return None

        Story.adjust_icon_svgs(svg_path)
        graph = svg2rlg(svg_path)
        return Image(graph, width=width, height=MAX_GRAPH_HEIGHT, kind='proportional')

    @staticmethod
    def generate_table(data, col_widths, escape_html=True):
        """Build a table in the look of the report, with its heading repeated on every page. A cell text over MAX_CELL_TEXT is cut.

        :param data: rows, the first one is the heading; the other rows are changed to paragraphs in place
        :param col_widths: width of each column, in points
        :param escape_html: False if the texts are markup already
        :return: the table
        """
        # Preserve pre-built Paragraph objects (e.g. cells with intentional markup)
        processed_rows = []
        for row in data[1:]:
            processed_row = []
            for val in row:
                cell = val if isinstance(val, Paragraph) else Story.get_table_object(val, escape_html=escape_html)
                if isinstance(cell, Paragraph) and len(cell.getPlainText()) > MAX_CELL_TEXT:
                    text = ''.join('\n' if getattr(f, 'lineBreak', False) else getattr(f, 'text', '') for f in cell.frags)
                    cell = Paragraph(escape(text[:MAX_CELL_TEXT]).replace('\n', '<br/>') + CELL_TEXT_CUT, cell.style)
                processed_row.append(cell)
            processed_rows.append(processed_row)
        data[1:] = processed_rows
        tbl = ReportTable(data, colWidths=col_widths, repeatRows=1)
        style_cmds = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.maroon),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 4),
            ('LEFTPADDING', (0, 0), (-1, -1), 3),
            ('RIGHTPADDING', (0, 0), (-1, -1), 3),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('TOPPADDING', (0, 1), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 2),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.white),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.black),
            ('LINEAFTER', (0, 0), (0, -1), 2, colors.maroon),
        ]
        for each in range(1, len(data)):
            bg_color = colors.lightgrey if each % 2 == 0 else colors.whitesmoke
            style_cmds.append(('BACKGROUND', (0, each), (-1, each), bg_color))
        tbl.setStyle(TableStyle(style_cmds))
        return tbl

    @staticmethod
    def status_name(status):
        return BaseReportSection._status_names.get(status, 'queued')
