import json
import logging

from html import escape
from reportlab.lib.units import inch
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.platypus.flowables import KeepTogetherSplitAtTop

from plugins.debrief.app.utility.base_report_section import BaseReportSection

OUTPUT_CHAR_LIMIT = 500
TRUNCATED_MSG = '... <font color="maroon"><i>(output truncated)</i></font>'
UNREADABLE_MSG = '<font color="maroon"><i>(the stored output cannot be read)</i></font>'
_OUTPUT_STYLE = ParagraphStyle(name='StepOutput', fontSize=8, wordWrap='CJK')


class DebriefReportSection(BaseReportSection):
    """Section of the report with the output of each step, one table for each operation. An operation without output is left out."""

    def __init__(self):
        """Set the name, title and description of the section, and its log. The title has a place for the name of the operation."""
        super().__init__()
        self.id = 'step-output'
        self.display_name = 'Step Output'
        self.section_title = 'STEP OUTPUT FOR OPERATION <font name=Courier-Bold size=17>%s</font>'
        self.description = 'The table below shows the command output (stdout) for each step in the operation. ' \
                           'Only steps that produced output are included. Output is truncated at %d characters.' \
                           % OUTPUT_CHAR_LIMIT
        self.log = logging.getLogger('DebriefStepOutput')

    async def generate_section_elements(self, styles, **kwargs):
        """Build a title and a table of outputs for each operation that has any.

        :param styles: style sheet of the report, by name of the style
        :param kwargs: what the report gives to every section; operations and file_svc, which reads the result files, are used here
        :return: list of flowables, empty if there is no output
        """
        flowable_list = []
        if 'operations' not in kwargs:
            return flowable_list

        for op in kwargs.get('operations', []):
            table = self._generate_output_table(op, kwargs['file_svc'])
            if table is None:
                continue  # skip section entirely when no output captured
            flowable_list.append(
                KeepTogetherSplitAtTop([
                    Paragraph(self.section_title % escape(op.name.upper()), styles['Heading2']),
                    Paragraph(self.description, styles['Normal'])
                ])
            )
            flowable_list.append(table)

        return flowable_list

    def _generate_output_table(self, operation, file_svc):
        """Build the table with one row for each step that has output: step, status, agent and output.

        :param operation: the operation
        :param file_svc: service that reads the result files
        :return: the table, or None if no step has output
        """
        data = [['Step', 'Status', 'Agent', 'Output']]
        for link in operation.chain:
            output_html = self._get_output(link, file_svc)
            if not output_html:
                continue
            # Wrap output as a pre-built Paragraph so its markup (line breaks, TRUNCATED_MSG) is preserved
            # while other cells use default escaping via escape_html=True
            output_para = Paragraph(output_html, _OUTPUT_STYLE)
            data.append([
                getattr(link.ability, 'name', '') or '',
                self.status_name(link.status),
                link.paw,
                output_para,
            ])

        if len(data) == 1:
            return None  # no output to show

        return self.generate_table(data, [1.2*inch, .6*inch, .6*inch, 4.6*inch])

    def _get_output(self, link, file_svc):
        """Return the stored output of a link as markup, cut at OUTPUT_CHAR_LIMIT, or an empty string if it has none."""
        # link.output only says whether there is any output. The text is in the result file.
        if not getattr(link, 'output', None):
            return ''
        try:
            output = self._read_stdout(link, file_svc)
        except Exception as e:
            self.log.warning('Could not read the stored output of link %s: %r', link.id, e)
            return UNREADABLE_MSG
        output_html = '<br/>'.join(escape(output[:OUTPUT_CHAR_LIMIT]).splitlines())
        return output_html + TRUNCATED_MSG if len(output) > OUTPUT_CHAR_LIMIT else output_html

    @staticmethod
    def _read_stdout(link, file_svc):
        """Return the text that a step printed, without white space at its ends.

        :param link: the step
        :param file_svc: service that reads the result file
        :return: the stdout in the file, or the whole content if the file has only the bare output
        :raises FileNotFoundError: if the step has no result file
        """
        raw = file_svc.read_result_file(link.unique)
        result = json.loads(link.decode_bytes(raw))
        if isinstance(result, dict) and isinstance(result.get('stdout'), str):
            return result['stdout'].strip()
        # Older versions stored the bare output. Here that was JSON by itself, for example a number
        return link.decode_bytes(raw, strip_newlines=False).strip()
