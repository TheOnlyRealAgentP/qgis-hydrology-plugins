"""The way a stranger gets the plugins: the one-paste installer in an empty profile, then an update. tests/install.sh starts it."""
import os
import sys


def run(iface, processing, root, out, say, grab):
    from pyplugin_installer.installer_data import plugins
    import pyplugin_installer
    from qgis.PyQt.QtWidgets import QApplication
    sys.path.remove(str(root)); at = os.environ['HYDRO_LIST']                          # only what was installed may be found
    if os.environ.get('HYDRO_PART') == 'web':                                          # the very line of the README, in the real console
        from console import console
        line = next(l for l in (root / 'README.md').read_text().splitlines() if l.startswith('r = QgsBlocking')); console.show_console(); QApplication.processEvents(); console._console.console.shell.runCommand(line); again = lambda: console._console.console.shell.runCommand(line)      # noqa: E731
    else: text = (root / 'install.py').read_text(); again = lambda: exec(text, {'HYDRO_LIST': at}); again()      # noqa: E731
    QApplication.processEvents(); grab('installed')
    from qgis.utils import active_plugins, plugins as running
    keys = ('hand_modeler', 'bathymetry', 'map_sheet'); say({k: (plugins.all()[k]['version_installed'], plugins.all()[k]['status']) for k in keys}); assert all(k in active_plugins and k in running for k in keys), active_plugins
    import hand_modeler; from hand_modeler.hydro import core; say('from', os.path.dirname(hand_modeler.__file__)); assert str(root) not in hand_modeler.__file__; assert core.LIB, 'no engine'; say('engine', core.LIB._name)
    menu = [a.text() for a in iface.pluginMenu().actions()]; say('menu', menu); assert any('ydrology' in m for m in menu)
    again(); say('a second time does no harm')
    if os.environ.get('HYDRO_PART') == 'web': return
    (out / 'www/plugins.xml').write_text((out / 'www/plugins.xml').read_text().replace('0.3.0', '0.3.1')); it = pyplugin_installer.instance(); it.fetchAvailablePlugins(True); say({k: plugins.all()[k]['status'] for k in keys}); assert all(plugins.all()[k]['status'] == 'upgradeable' for k in keys)
    it.upgradeAllUpgradeable(); QApplication.processEvents(); assert all(k in running for k in keys); say('updated')
