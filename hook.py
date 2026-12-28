import logging
import os

from app.utility.base_world import BaseWorld
from plugins.debrief.app.debrief_gui import DebriefGui
from plugins.debrief.attack_mapper import CACHE_PATH

name = 'Debrief'
description = 'Operation debrief functionality'
address = None
access = BaseWorld.Access.RED
# What Caldera can do with this plugin while the server runs
live = ('on', 'off', 'reload')
log = logging.getLogger('debrief_hook')


async def enable(services):
    """Read the settings of the plugin, add its routes and folders to the server, and warn if the file with the ATT&CK data is missing.

    :param services: services of Caldera by name
    """
    BaseWorld.apply_config('debrief', BaseWorld.strip_yml('plugins/debrief/conf/default.yml')[0])
    app = services.get('app_svc').application
    debrief_gui = DebriefGui(services)

    # Static routes
    app.router.add_static('/debrief', 'plugins/debrief/static/', append_version=True)
    app.router.add_static('/logodebrief', 'plugins/debrief/uploads/header-logos/', append_version=True)
    app.router.add_route('POST', '/api/v2/plugins/debrief/report', debrief_gui.report)
    app.router.add_route('*', '/api/v2/plugins/debrief/graph', debrief_gui.graph)
    app.router.add_route('POST', '/api/v2/plugins/debrief/pdf', debrief_gui.download_pdf)
    app.router.add_route('POST', '/api/v2/plugins/debrief/json', debrief_gui.download_json)
    app.router.add_route('GET', '/api/v2/plugins/debrief/logos', debrief_gui.all_logos)
    app.router.add_route('GET', '/api/v2/plugins/debrief/sections', debrief_gui.report_sections)
    app.router.add_route('POST', '/api/v2/plugins/debrief/logo', debrief_gui.upload_logo)
    app.router.add_route('GET', '/api/v2/plugins/debrief/topology', debrief_gui.topology)

    # The file comes with the plugin. A start downloads nothing, because it can also be asked for on a web page
    if not os.path.exists(CACHE_PATH):
        log.warning(f'The ATT&CK file {CACHE_PATH} is missing, so reports have no detections. Restore it from the plugin.')
