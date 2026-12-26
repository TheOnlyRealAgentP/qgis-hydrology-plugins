"""Work in the background, with progress and Cancel, so the map stays usable."""
import traceback

from qgis.core import Qgis, QgsApplication, QgsMessageLog, QgsProcessingAlgRunnerTask, QgsProcessingContext, QgsProcessingException, QgsProcessingFeedback, QgsProject, QgsTask
from qgis.PyQt.QtCore import QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .net import Stopped, Trouble

_running = set()                                       # QGIS doesn't keep Python tasks alive itself


class Job(QgsTask):
    said = pyqtSignal(str)

    def __init__(self, title, work, done):
        super().__init__(title, QgsTask.Flag.CanCancel | QgsTask.Flag.Silent); self.work, self.done, self.result, self.error, self.stopped = work, done, None, '', False
        _running.add(self)

    def say(self, text): self.said.emit(text)
    def part(self, low, high): return lambda f: self.setProgress(100 * (low + (high - low) * min(max(f, 0), 1)))

    def run(self):
        try:
            self.result = self.work(self); return True
        except Stopped:
            self.stopped = True
        except (Trouble, ValueError, QgsProcessingException, MemoryError) as e:
            self.error = str(e) or 'This device does not have enough free memory for that. Close other apps or use a smaller area.'
        except Exception as e:                         # never a Python error window: say it, and keep the details for a bug report
            QgsMessageLog.logMessage(traceback.format_exc(), 'Hydrology', Qgis.MessageLevel.Critical)
            self.error = f'That did not work: {e or type(e).__name__}. The details are in the log messages, under Hydrology.'
        return False

    def finished(self, ok):
        _running.discard(self)
        if self.done:
            self.done(self)


class _Notes(QgsProcessingFeedback):
    """Keeps what a Processing tool says, so a panel can show it."""

    def __init__(self):
        super().__init__(False); self.told, self.bad = [], []

    def pushInfo(self, text): self.told.append(text)
    def reportError(self, text, fatal=False): self.bad.append(text)


class _Tool:
    """A Processing tool in the clothes of a Job."""

    def __init__(self, key, values, bar, done):
        self.done, self.result, self.error, self.stopped, self.notes = done, None, '', False, _Notes(); prj = QgsProject.instance()
        self.context = QgsProcessingContext(); self.context.setProject(prj); self.context.setTransformContext(prj.transformContext()); self.context.setFeedback(self.notes)
        self.alg = QgsApplication.processingRegistry().algorithmById(key).create(); ok, why = self.alg.checkParameterValues(values, self.context)
        if not ok:
            raise Trouble(why)
        self.task = QgsProcessingAlgRunnerTask(self.alg, values, self.context, self.notes, QgsTask.Flag.CanCancel | QgsTask.Flag.Silent)
        self.task.executed.connect(self.finished); self.notes.progressChanged.connect(lambda p: bar.setValue(round(p * 10))); _running.add(self)

    def cancel(self): self.stopped = True; self.notes.cancel()

    def finished(self, ok, result):
        _running.discard(self)
        if ok and not self.stopped:
            self.result = dict(result, told=self.notes.told)
        elif not self.stopped:
            self.error = (self.notes.bad or ['That did not work.'])[0]
        if self.done:
            self.done(self)


class JobBar(QWidget):
    """Shown only while something runs."""
    busy = pyqtSignal(bool)

    def __init__(self):
        super().__init__(); self.job = None
        box = QVBoxLayout(self); box.setContentsMargins(0, 0, 0, 0); row = QHBoxLayout(); self.text = QLabel(); self.text.setWordWrap(True)
        self.bar = QProgressBar(); self.bar.setRange(0, 1000); stop = QPushButton('Cancel'); stop.setMinimumHeight(36); stop.clicked.connect(self.stop)
        row.addWidget(self.bar, 1); row.addWidget(stop); box.addWidget(self.text); box.addLayout(row); self.hide()

    def start(self, title, work, done):
        """done gets the finished job. Only one job runs at a time."""
        if self.job:
            return False

        def finish(job):
            self.job = None; self.hide(); self.busy.emit(False); done(job)
        self.job = Job(title, work, finish); self.job.said.connect(self.text.setText); self.job.progressChanged.connect(lambda p: self.bar.setValue(round(p * 10)))
        self.text.setText(title); self.bar.setValue(0); self.show(); self.busy.emit(True)
        QgsApplication.taskManager().addTask(self.job); return True

    def tool(self, title, key, values, done):
        """Run a Processing tool. done gets an object with result, error and stopped, as for start()."""
        if self.job:
            return False

        def finish(job):
            self.job = None; self.hide(); self.busy.emit(False); done(job)
        self.job = _Tool(key, values, self.bar, finish)
        self.text.setText(title); self.bar.setValue(0); self.show(); self.busy.emit(True)
        QgsApplication.taskManager().addTask(self.job.task); return True

    def stop(self):
        if self.job:
            self.text.setText('Stopping…'); self.job.cancel()

    def showEvent(self, e):
        super().showEvent(e); QTimer.singleShot(50, self._see)

    def _see(self):
        """On a small screen the bar and its Cancel button would be below the edge of the panel."""
        area = self.parentWidget()
        while area and not isinstance(area, QScrollArea):
            area = area.parentWidget()
        if area and self.isVisible():
            area.ensureWidgetVisible(self)

    def drop(self):
        """The panel is going away: stop the work and forget the answer."""
        if self.job:
            self.job.done = None; self.job.cancel(); self.job = None
