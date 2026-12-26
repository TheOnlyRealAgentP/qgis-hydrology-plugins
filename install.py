"""Installs the three plugins from inside QGIS and turns on their updates. Runs in QGIS's Python console: the line to paste is in the README.

It does what Plugins > Manage and Install Plugins > Settings > Add does, then installs. Nothing outside your QGIS profile is touched.
"""
import pyplugin_installer
from pyplugin_installer.installer_data import plugins, repositories, reposGroup
from qgis.core import Qgis, QgsSettings
from qgis.utils import iface

NAME, KEYS = 'Hydrology plugins', ('hand_modeler', 'bathymetry', 'map_sheet')
try:
    HYDRO_LIST
except NameError:
    HYDRO_LIST = 'https://raw.githubusercontent.com/TheOnlyRealAgentP/qgis-hydrology-plugins/main/plugins.xml'


def install():
    s = QgsSettings(); s.beginGroup(reposGroup); known = [g for g in s.childGroups() if s.value(f'{g}/url', '') == HYDRO_LIST]; s.endGroup()
    if not known:
        for k, v in (('url', HYDRO_LIST), ('enabled', True), ('valid', True), ('authcfg', '')): s.setValue(f'{reposGroup}/{NAME}/{k}', v)
    it = pyplugin_installer.instance(); it.fetchAvailablePlugins(True); there = plugins.all(); missing = [k for k in KEYS if k not in there or there[k].get('status') == 'orphan']
    if missing: return iface.messageBar().pushMessage(NAME, 'The plugin list could not be read. Check the internet connection and try again.', Qgis.MessageLevel.Critical, 0)
    for k in KEYS:
        if there[k]['status'] in ('not installed', 'new', 'upgradeable') or there[k]['error']: it.installPlugin(k, quiet=True)
    bad = [k for k in KEYS if not plugins.all()[k]['installed'] or plugins.all()[k]['error']]
    iface.messageBar().pushMessage(NAME, ('Not installed: ' + ', '.join(bad)) if bad else 'Ready. The panels are under Plugins > Hydrology.', Qgis.MessageLevel.Critical if bad else Qgis.MessageLevel.Success, 0)


install()
