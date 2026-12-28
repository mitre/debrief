import base64
import glob
import json
import logging
import os
import re

from aiohttp import web
from datetime import datetime
from importlib import import_module
from io import BytesIO
from reportlab import rl_settings
from reportlab.lib.pagesizes import letter, landscape as to_landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Spacer, PageTemplate, Frame, PageBreak, Flowable

from app.service.auth_svc import for_all_public_methods, check_authorization
from app.utility.base_world import BaseWorld
from plugins.debrief.app.debrief_svc import DebriefService
from plugins.debrief.app.objects.c_story import Story
from plugins.debrief.app.utility.operation_agents import agents_of
from plugins.debrief.attack_mapper import get_attack18


LEFT_MARGIN = RIGHT_MARGIN = 54   # 0.75 inch
TOP_MARGIN = BOTTOM_MARGIN = 72   # 1.0 inch


@for_all_public_methods(check_authorization)
class DebriefGui(BaseWorld):
    """The web requests of the Debrief page: data for its report and graphs, the PDF and JSON files, and the logos. The enable() of the plugin ties them to their addresses."""

    def __init__(self, services):
        """Prepares the page, makes reportlab, PIL and svglib log less, and sets the hosts that reportlab may load from (reportlab_trusted_hosts).

        :param services: services of the server by name; uses auth_svc, data_svc, file_svc and knowledge_svc
        """
        self.services = services
        self.debrief_svc = DebriefService(services)
        self.auth_svc = services.get('auth_svc')
        self.data_svc = services.get('data_svc')
        self.file_svc = services.get('file_svc')
        self.knowledge_svc = services.get('knowledge_svc')
        self.log = logging.getLogger('debrief_gui')
        self.uploads_dir = os.path.relpath(os.path.join('plugins', 'debrief', 'uploads'))
        self._suppress_logs('reportlab')
        self._suppress_logs('PIL')
        self._suppress_logs('svglib')
        self.report_section_modules = dict()
        self.report_section_names = list()
        self._a18 = None

        rl_settings.trustedHosts = BaseWorld.get_config(prop='reportlab_trusted_hosts', name='debrief') or None

    async def _get_access(self, request):
        return dict(access=tuple(await self.auth_svc.get_permissions(request)))

    async def _requested_operation_ids(self, request):
        """Operation ids from the 'operations' query parameter, limited to operations the caller's access matches."""
        requested = [o for o in request.rel_url.query.get('operations', '').split(',') if o]
        allowed = {str(o.id) for o in await self.data_svc.locate('operations', match=await self._get_access(request))}
        return [o for o in requested if o in allowed]

    @staticmethod
    def _holds_texts(value, kind):
        """True if value is None, or is of kind (list or dict) and holds only texts; of a dict the values count."""
        return value is None or isinstance(value, kind) and all(isinstance(text, str) for text in (value.values() if kind is dict else value))

    async def _read(self, request, **fields):
        """The JSON of a request that has to hold these fields, each a list or an object (dict) of texts. Null stands for an empty one.
        Raises 400 with the names of those that are missing or something else."""
        data = await request.json()
        wrong = [f'{name} ({"list" if kind is list else "object"} of texts)' for name, kind in fields.items()
                 if not isinstance(data, dict) or name not in data or not self._holds_texts(data[name], kind)]
        if wrong:
            text = json.dumps({'error': f'Missing or of another kind: {", ".join(wrong)}'})
            raise web.HTTPBadRequest(text=text, content_type='application/json')
        return {**data, **{name: data[name] or kind() for name, kind in fields.items()}}

    async def report_sections(self, request):
        """Answer request with the sections that a report can have, as key and name, sorted by name. They are looked up anew in all enabled plugins."""
        try:
            plugins = await self.data_svc.locate('plugins', match=dict(enabled=True))
            self._load_report_sections(plugins)
            self.log.debug('Debrief report sections loaded successfully: %s', self.report_section_names)
        except Exception as e:
            self.log.exception(e, stack_info=True)
        report_sections = self.report_section_names
        return web.json_response(dict(report_sections=report_sections))

    async def report(self, request):
        """Answer with the data of the page: the chosen operations, their agents, and their techniques and steps by tactic.

        :param request: JSON body with `operations`, a list of ids; ids the sender has no access to are left out
        :return: JSON with operations, agents and ttps
        :raises HTTPBadRequest: `operations` is missing or no list of texts
        """
        data = await self._read(request, operations=list)
        operations = [o for o in await self.data_svc.locate('operations', match=await self._get_access(request))
                      if str(o.id) in data['operations']]
        op_displays = [o.display for o in operations]
        ttps = DebriefService.generate_ttps(operations)
        agents = [agent.display for agent in agents_of(operations).values()]
        return web.json_response(dict(operations=op_displays, agents=agents, ttps=ttps))

    async def topology(self, request):
        """Answer with the network map of the operations that request names in its query (`operations`, ids with commas between them), or with status 500 if it cannot be built."""
        try:
            op_ids = await self._requested_operation_ids(request)
            topo = await self.debrief_svc.build_topology(op_ids)
            return web.json_response(topo)
        except Exception as e:
            self.log.error(repr(e), exc_info=True)
            return web.json_response({'error': 'Error building topology'}, status=500)

    async def graph(self, request):
        """Answer with the data for one graph of the page.

        :param request: its query has `type` (steps, attackpath, fact, tactic or technique) and `operations`, ids with commas between them
        :return: JSON of the graph; status 400 for an unknown type, 500 if it cannot be built
        """
        graphs = {
            'steps': self.debrief_svc.build_steps_d3,
            'attackpath': self.debrief_svc.build_attackpath_d3,
            'fact': self.debrief_svc.build_fact_d3,
            'tactic': self.debrief_svc.build_tactic_d3,
            'technique': self.debrief_svc.build_technique_d3
        }
        try:
            graph_type = request.rel_url.query.get('type')
            if graph_type not in graphs:
                return web.json_response({'error': f'unknown graph type: {graph_type}'}, status=400)

            op_ids = await self._requested_operation_ids(request)
            graph = await graphs[graph_type](op_ids)
            return web.json_response(graph)
        except Exception as e:
            self.log.exception('graph() failed: %r', e)
            return web.json_response({'error': 'internal error'}, status=500)

    async def download_pdf(self, request):
        """Build the report of the chosen operations as a PDF file. The pictures it uses are kept as files only meanwhile.

        :param request: JSON body with `operations` (ids), `graphs` (name to SVG in base64), `report-sections` (keys) and, if wanted, `header-logo` (file name)
        :return: JSON with filename and pdf_bytes, the file as text; status 400 without operations or for an unknown logo, 500 if the report cannot be built
        :raises HTTPBadRequest: one of the first three is missing or of another kind
        """
        data = await self._read(request, **{'operations': list, 'graphs': dict, 'report-sections': list})
        svg_data = data['graphs']
        header_logo_filename = data.get('header-logo')
        if header_logo_filename and header_logo_filename not in self._logos():
            return web.json_response({'error': 'header-logo is not the name of an uploaded logo'}, status=400)
        try:
            self._save_svgs(svg_data)
            if data['operations']:
                header_logo_path = None
                if header_logo_filename:
                    header_logo_path = os.path.relpath(os.path.join(self.uploads_dir, 'header-logos', header_logo_filename))
                access = await self._get_access(request)
                operations = [o for o in await self.data_svc.locate('operations', match=access)
                              if str(o.id) in data['operations']]
                op_name = operations[0].name if operations else 'Operation'
                safe_op_name = re.sub(r'[^A-Za-z0-9_-]+', '-', op_name)
                date_part = datetime.now().strftime('%Y_%m_%d')
                filename = f'{safe_op_name}_Debrief_{date_part}.pdf'
                runtime_agents = self._get_runtime_agents(operations)
                self._load_report_sections(await self.data_svc.locate('plugins', match=dict(enabled=True)))
                pdf_bytes = await self._build_pdf(operations, runtime_agents, filename, data['report-sections'], header_logo_path)
                self.log.info('Generated PDF')
                return web.json_response(dict(filename=filename, pdf_bytes=pdf_bytes))
            return web.json_response({'error': 'No operations selected'}, status=400)
        except Exception as e:
            self.log.exception('download_pdf() failed: %r', e)
            return web.json_response({'error': 'Error generating PDF report'}, status=500)
        finally:
            self._clean_downloads()

    async def download_json(self, request):
        """Answer with the full reports of the chosen operations, with the output of their commands.

        :param request: JSON body with `operations`, a list of ids; ids the sender has no access to are left out
        :return: JSON with filename and json_bytes, the list of reports; only a text if no id was sent
        :raises HTTPBadRequest: `operations` is missing or no list of texts
        """
        data = await self._read(request, operations=list)
        if data['operations']:
            operations = [await o.report(file_svc=self.file_svc, data_svc=self.data_svc, output=True) for o in
                          await self.data_svc.locate('operations', match=await self._get_access(request))
                          if str(o.id) in data['operations']]
            filename = 'debrief_' + datetime.today().strftime('%Y-%m-%d_%H-%M-%S')
            return web.json_response(dict(filename=filename, json_bytes=operations))
        return web.json_response('No operations selected')

    def _logos(self):
        """List the names of the uploaded logo files. Names with a dot in front are left out."""
        uploaded_logos_dir = os.path.relpath(os.path.join(self.uploads_dir, 'header-logos'))
        return [filename for filename in os.listdir(uploaded_logos_dir) if os.path.isfile(
            os.path.relpath(os.path.join(uploaded_logos_dir, filename))
        ) and not filename.startswith('.')]

    async def all_logos(self, request):
        """Answer request with `logos`, the names of the uploaded logos that a report can have in its header."""
        return web.json_response(dict(logos=self._logos()))

    _MAX_LOGO_SIZE = 5 * 1024 * 1024  # 5 MB
    _ALLOWED_LOGO_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp'}

    async def upload_logo(self, request):
        """Store a picture for the header of reports. One with the same name is replaced.

        :param request: form with the file in `header-logo`; its size and file extension are checked
        :return: JSON with the filename under which it is stored; status 400 for a file that is not accepted, 500 if it cannot be saved
        """
        data = await request.post()
        logo_file_info = data.get('header-logo')
        if not isinstance(logo_file_info, web.FileField):
            return web.json_response({'error': 'No header logo file provided'}, status=400)
        content = logo_file_info.file.read()
        if len(content) > self._MAX_LOGO_SIZE:
            return web.json_response({'error': 'File too large (max 5 MB)'}, status=400)
        sanitized_filename = self._sanitize_filename(logo_file_info.filename)
        if not sanitized_filename:
            return web.json_response({'error': 'Invalid filename'}, status=400)
        _, ext = os.path.splitext(sanitized_filename)
        if ext.lower() not in self._ALLOWED_LOGO_EXTENSIONS:
            return web.json_response({'error': f'File type not allowed: {ext}'}, status=400)
        try:
            self._save_uploaded_image(sanitized_filename, content)
        except Exception:
            return web.json_response({'error': 'Error saving file'}, status=500)
        return web.json_response({'filename': sanitized_filename})

    def _save_uploaded_image(self, filename, content):
        """Write a logo into the upload folder, over one of the same name.

        :param filename: name of the file, without a folder
        :param content: the file as bytes
        :raises ValueError: the name leads to another folder
        """
        upload_dir = os.path.realpath(os.path.join(self.uploads_dir, 'header-logos'))
        filepath = os.path.realpath(os.path.join(upload_dir, filename))
        if not filepath.startswith(upload_dir):
            raise ValueError('Invalid file path')
        with open(filepath, 'wb') as f:
            f.write(content)

    # D3 force-directed graph sections removed from PDF — their layouts are
    # non-deterministic and unreadable in print. The equivalent table sections
    # (steps-table, tactic-technique-table) convey the same data.
    _HIDDEN_SECTIONS = {'steps-graph', 'tactic-graph', 'technique-graph', 'fact-graph'}

    def _load_report_sections(self, plugins):
        """Look for the sections of these plugins anew, because a plugin can be turned on, turned off or reloaded at any time."""
        modules, names = dict(), list()
        for plugin in plugins:
            if plugin.name:
                report_sections_dir = os.path.relpath(
                    os.path.join('plugins', plugin.name, 'app', 'debrief-sections'))
                if os.path.isdir(report_sections_dir):
                    for filepath in glob.iglob(f'{report_sections_dir}/*.py'):
                        module_name = filepath.replace('/', '.').replace('\\', '.').replace('.py', '')
                        try:
                            module = import_module(module_name)
                            module_obj = module.DebriefReportSection()
                            safe_id = re.sub('[^A-Za-z0-9-_:.]', '', re.sub(r'\s+', '-', module_obj.id))
                            modules[safe_id] = module_obj
                            if safe_id not in self._HIDDEN_SECTIONS:
                                names.append({'key': safe_id, 'name': module_obj.display_name})
                        except Exception as e:
                            self.log.error('Skipping debrief section %s due to error: %r', module_name, e)
        names.sort(key=lambda s: s['name'].lower())
        self.report_section_modules, self.report_section_names = modules, names
        self.log.debug('Finished loading debrief report sections.')

    def _get_runtime_agents(self, operations):
        """The agents that got a step, also those that are in the list of no operation any more."""
        operations = operations or []
        executed_paws = {link.paw for op in operations for link in op.chain or []}
        return [agent for paw, agent in agents_of(operations).items() if paw in executed_paws]

    def _pretty_name(self, trait: str) -> str:
        """Make a title from the name of a fact: the trait 'server.malicious.url' becomes 'Server Malicious Url'."""
        # fallback pretty name when no explicit name is present
        # examples: 'server.malicious.url' -> 'Server Malicious Url'
        return ' '.join(p.capitalize() for p in str(trait).replace('_', '.').split('.') if p)

    async def _build_pdf(self, operations, agents, filename, sections, header_logo_path):
        """Put the report together: cover, statistics, the other sections in the order given, and the detections last, on landscape pages.

        :param operations: operations in the report
        :param agents: agents that got a step in them
        :param filename: title of the document
        :param sections: keys of the sections wanted; hidden and unknown ones are left out
        :param header_logo_path: path of the logo for the header, None for none
        :return: the PDF file as text
        :raises Exception: any error of a section or of reportlab, after it was logged
        """
        if not self._a18:
            self._a18 = get_attack18()  # lazy load Attack18Map

        _landscape_locked = False
        pdf_buffer = BytesIO()
        doc = TemplateSwitchDoc(
            pdf_buffer,
            pagesize=letter,
            rightMargin=RIGHT_MARGIN,
            leftMargin=LEFT_MARGIN,
            topMargin=TOP_MARGIN,
            bottomMargin=BOTTOM_MARGIN,
            title=filename
        )

        story_obj = Story()
        story_obj.set_header_logo_path(header_logo_path)
        story_obj.append(Spacer(1, 36))
        styles = getSampleStyleSheet()

        # Filter out hidden sections server-side (defence in depth)
        sections = [s for s in (sections or []) if s not in self._HIDDEN_SECTIONS]
        detections_only = (len(sections) == 1 and sections[0] == 'ttps-detections')

        # # Always render Detections last if present (unless it's the only section)
        if 'ttps-detections' in sections and not detections_only:
            sections = [s for s in sections if s != 'ttps-detections'] + ['ttps-detections']

        # Frames
        portrait_frame = Frame(
            doc.leftMargin, doc.bottomMargin,
            doc.width, doc.height,
            id='portrait-frame'
        )
        lm = bm = rm = tm = 18
        lw, lh = to_landscape(letter)
        landscape_frame = Frame(
            lm, bm,
            lw - (lm + rm),
            lh - (tm + bm),
            id='landscape-frame'
        )

        # PageTemplates
        portrait_first_tpl = PageTemplate(id='PortraitFirst', frames=[portrait_frame], pagesize=letter,
                                          onPage=story_obj.header_footer_first)
        portrait_tpl = PageTemplate(id='Portrait', frames=[portrait_frame], pagesize=letter,
                                    onPage=story_obj.header_footer_rest)
        landscape_first_tpl = PageTemplate(id='LandscapeFirst', frames=[landscape_frame], pagesize=to_landscape(letter),
                                           onPage=story_obj.header_footer_first)
        landscape_tpl = PageTemplate(id='Landscape', frames=[landscape_frame], pagesize=to_landscape(letter),
                                     onPage=story_obj.header_footer_rest)

        if detections_only:
            # Make LandscapeFirst the default starting template
            doc.addPageTemplates([
                landscape_first_tpl,  # first page: landscape + first-page header/footer
                landscape_tpl,        # subsequent pages in landscape
                portrait_tpl,
                portrait_first_tpl,
            ])
            story_obj.append(LockTemplateMarker('Landscape'), spacing=0)
        else:
            # Default is portrait; we'll switch to landscape only for the detections block
            doc.addPageTemplates([
                portrait_first_tpl,
                portrait_tpl,
                landscape_tpl,
                landscape_first_tpl,
            ])

        # Collect SVG graphs if any
        graph_files = {}
        if any(('-graph' in v) for v in sections):
            for file in glob.glob('./plugins/debrief/downloads/*.svg'):
                graph_files[os.path.basename(file).split('.')[0]] = file

        try:
            # ---- COVER: ----
            cover_module = self.report_section_modules.get('main-summary')
            if cover_module:
                self.log.debug('Generating main summary cover flowables')
                cover_flowables = await cover_module.generate_section_elements(
                    styles,
                    operations=operations,
                    agents=agents,
                    graph_files=graph_files,
                    selected_sections=sections
                )
                if cover_flowables:
                    for f in cover_flowables:
                        story_obj.append(f)

            # ---- STATISTICS: render right after cover ----
            stats_module = self.report_section_modules.get('statistics')
            if stats_module and 'statistics' in sections:
                self.log.debug('Generating statistics section (after cover)')
                stats_flowables = await stats_module.generate_section_elements(
                    styles, operations=operations, agents=agents,
                    graph_files=graph_files, selected_sections=sections
                )
                for f in stats_flowables:
                    story_obj.append(f)

            # ---- SECTIONS: append each section's flowables ----
            for section in sections:
                if section in ('main-summary', 'statistics'):
                    continue

                section_module = self.report_section_modules.get(section)
                if not section_module:
                    self.log.warning(f'Requested debrief section module {section} not found.')
                    continue

                self.log.debug(f'Generating flowables for section: {section}')
                flowables = await section_module.generate_section_elements(
                    styles,
                    operations=operations,
                    agents=agents,
                    graph_files=graph_files,
                    selected_sections=sections,
                    file_svc=self.file_svc
                )
                if section == 'ttps-detections' and not _landscape_locked and not detections_only:
                    story_obj.append(UseTemplateMarker('LandscapeFirst'), spacing=0)
                    story_obj.append(PageBreak(), spacing=0)

                    # lock landscape for the remainder of the doc
                    story_obj.append(LockTemplateMarker('Landscape'), spacing=0)
                    _landscape_locked = True

                for f in flowables:
                    story_obj.append(f)

            # Build PDF
            doc.build(story_obj.story_arr, onLaterPages=story_obj.header_footer_rest)
            pdf_value = pdf_buffer.getvalue()
            return pdf_value.decode('utf-8', errors='ignore')
        except Exception as e:
            self.log.exception(e)
            raise e
        finally:
            pdf_buffer.close()

    @staticmethod
    def _sanitize_filename(filename):
        """Make the name of an uploaded file safe: no folder, only letters, digits, '-', '_' and '.', and no dot in front. filename can become ''."""
        _, split_name = os.path.split(filename)
        cleaned = re.sub(r'(?u)[^-\w._]', '', split_name).strip().lstrip('.')  # a name with a dot in front is not in the list of logos
        return re.sub(r'\s+', '_', cleaned)

    @staticmethod
    def _save_svgs(svgs):
        """Write the graphs from the page as files into the downloads folder of the plugin, where _build_pdf() finds them.

        :param svgs: name of the graph to its SVG in base64; of a name only letters, digits, '-' and '_' are kept, and one without any is skipped
        """
        save_location = os.path.realpath('./plugins/debrief/downloads/')
        for filename, svg_bytes in svgs.items():
            safe_name = re.sub(r'[^A-Za-z0-9_-]', '', filename)
            if not safe_name:
                continue
            full_path = os.path.realpath(os.path.join(save_location, safe_name + '.svg'))
            if not full_path.startswith(save_location):
                continue  # path traversal attempt
            with open(full_path, 'wb') as fh:
                fh.write(base64.b64decode(svg_bytes))

    @staticmethod
    def _clean_downloads():
        imgs = []
        imgs.extend(glob.glob('./plugins/debrief/downloads/*.png'))
        imgs.extend(glob.glob('./plugins/debrief/downloads/*.svg'))
        for f in imgs:
            os.remove(f)

    @staticmethod
    def _suppress_logs(library):
        lib = logging.getLogger(library)
        lib.setLevel(logging.INFO)


# --- Template switch primitives that work on all ReportLab versions ---
class UseTemplateMarker(Flowable):
    '''A zero-size flowable that signals a page-template switch.'''

    def __init__(self, name: str):
        """Goes into the story in front of a page break. name is the id of the page template for the next page."""
        super().__init__()
        self.name = name

    def wrap(self, *args, **kwargs):
        """Tells reportlab that the marker takes no room: width and height are 0, whatever space args and kwargs offer."""
        return (0, 0)

    def draw(self):
        """Draws nothing. TemplateSwitchDoc.afterFlowable() does the work of the marker."""
        pass


class LockTemplateMarker(Flowable):
    '''Locks the page template for all subsequent pages.'''

    def __init__(self, name: str):
        """Goes into the story where the lock starts. name is the id of the page template for all pages after it."""
        super().__init__()
        self.name = name

    def wrap(self, *args, **kwargs):
        """Tells reportlab that the marker takes no room: width and height are 0, whatever space args and kwargs offer."""
        return (0, 0)

    def draw(self):
        """Draws nothing. TemplateSwitchDoc.afterFlowable() does the work of the marker."""
        pass


class TemplateSwitchDoc(SimpleDocTemplate):
    '''SimpleDocTemplate that reacts to UseTemplateMarker/LockTemplateMarker.'''

    def afterFlowable(self, flowable):
        """Called by reportlab after each flowable. A marker chooses the template of the next page, or of all that follow. Errors only go to the log."""
        try:
            if isinstance(flowable, UseTemplateMarker):
                # Force the very next page
                self.handle_nextPageTemplate(flowable.name)

            if isinstance(flowable, LockTemplateMarker):
                # Persistently force all subsequent pages
                self._locked_template = flowable.name
                self.handle_nextPageTemplate(self._locked_template)

            if isinstance(flowable, PageBreak) and getattr(self, '_locked_template', None):
                self.handle_nextPageTemplate(self._locked_template)

            # If locked, keep reasserting the template after each flowable
            if getattr(self, '_locked_template', None):
                self.handle_nextPageTemplate(self._locked_template)
        except Exception as e:
            logging.error('Error while processing flowable in TemplateSwitchDoc.afterFlowable: %r', e)
