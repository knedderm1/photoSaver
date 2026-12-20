import sys
import threading
import traceback

from PyQt6 import QtCore, QtWidgets

from process_icloud import process_icloud
from process_folder import process_folder


# print errors instead of letting Qt kill the app silently
def _excepthook(exc_type, exc, tb):
    traceback.print_exception(exc_type, exc, tb)

sys.excepthook = _excepthook


class ICloudWorker(QtCore.QThread):
    progress = QtCore.pyqtSignal(int, int)   # done, total
    need_code = QtCore.pyqtSignal()
    succeeded = QtCore.pyqtSignal(list)
    failed = QtCore.pyqtSignal(str)

    def __init__(self, apple_id, password, date_val):
        super().__init__()
        self.apple_id = apple_id
        self.password = password
        self.date_val = date_val
        self._code = None
        self._code_event = threading.Event()

    def set_code(self, code):
        self._code = code
        self._code_event.set()

    def _ask_code(self):
        self._code_event.clear()
        self.need_code.emit()      # main thread shows the popup
        self._code_event.wait()    # block until set_code() is called
        return self._code

    def run(self):
        try:
            result = process_icloud(
                self.apple_id,
                self.password,
                self.date_val,
                self._ask_code,
                lambda done, total: self.progress.emit(done, total),
            )
            self.succeeded.emit(result)
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(str(e) or type(e).__name__)


class FolderWorker(QtCore.QThread):
    progress = QtCore.pyqtSignal(int, int)   # done, total
    succeeded = QtCore.pyqtSignal(object)    # output folder path
    failed = QtCore.pyqtSignal(str)

    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def run(self):
        try:
            result = process_folder(
                self.folder,
                lambda done, total: self.progress.emit(done, total),
            )
            self.succeeded.emit(result)
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(str(e) or type(e).__name__)


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(473, 411)
        self.setWindowTitle("MainWindow")
        self.matched_photos = []
        self.worker = None
        self.folder_worker = None

        self.centralwidget = QtWidgets.QWidget(self)
        self.setCentralWidget(self.centralwidget)

        self.verticalLayoutWidget = QtWidgets.QWidget(self.centralwidget)
        self.verticalLayoutWidget.setGeometry(QtCore.QRect(10, 10, 421, 361))
        self.main = QtWidgets.QVBoxLayout(self.verticalLayoutWidget)
        self.main.setContentsMargins(10, 10, 10, 10)

        self.Intro = QtWidgets.QLabel("Photo Sorter and Download")
        self.main.addWidget(self.Intro)

        self.SecondaryExplanation = QtWidgets.QLabel(
            "Enter Icloud Information and Time Frame or Select an Existing Folder"
        )
        self.main.addWidget(self.SecondaryExplanation)

        self.folderOrCloud = QtWidgets.QRadioButton("ICloud")
        self.main.addWidget(self.folderOrCloud)

        self.radioButton = QtWidgets.QRadioButton("Folder Upload")
        self.main.addWidget(self.radioButton)

        # ---- stackedWidget (iCloud form) ----
        self.stackedWidget = QtWidgets.QStackedWidget()
        self.stackedWidget.setCurrentIndex(0)

        self.page = QtWidgets.QWidget()
        self.gridLayoutWidget = QtWidgets.QWidget(self.page)
        self.gridLayoutWidget.setGeometry(QtCore.QRect(40, 60, 160, 88))
        self.gridLayout = QtWidgets.QGridLayout(self.gridLayoutWidget)
        self.gridLayout.setContentsMargins(0, 0, 0, 0)

        self.lineEdit = QtWidgets.QLineEdit()
        self.lineEdit.setPlaceholderText("Icloud ID")
        self.gridLayout.addWidget(self.lineEdit, 0, 0)

        self.lineEdit_2 = QtWidgets.QLineEdit()
        self.lineEdit_2.setPlaceholderText("Password")
        self.lineEdit_2.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self.gridLayout.addWidget(self.lineEdit_2, 1, 0)

        self.dateEdit = QtWidgets.QDateEdit()
        self.dateEdit.setDate(QtCore.QDate.currentDate().addDays(-30))
        self.gridLayout.addWidget(self.dateEdit, 2, 0)

        self.pushButton = QtWidgets.QPushButton("Submit")
        self.pushButton.clicked.connect(self.submit_icloud)
        self.gridLayout.addWidget(self.pushButton, 3, 0)
        self.stackedWidget.addWidget(self.page)

        self.page_2 = QtWidgets.QWidget()
        self.label = QtWidgets.QLabel("Test", self.page_2)
        self.label.setGeometry(QtCore.QRect(150, 90, 35, 10))
        self.stackedWidget.addWidget(self.page_2)

        self.main.addWidget(self.stackedWidget)

        # ---- stackedWidget_2 (folder upload) ----
        self.stackedWidget_2 = QtWidgets.QStackedWidget()

        self.page_3 = QtWidgets.QWidget()
        folder_layout = QtWidgets.QHBoxLayout(self.page_3)

        self.folderPath = QtWidgets.QLineEdit()
        self.folderPath.setPlaceholderText("No folder selected")
        self.folderPath.setReadOnly(True)
        folder_layout.addWidget(self.folderPath)

        self.browseButton = QtWidgets.QPushButton("Browse...")
        self.browseButton.clicked.connect(self.choose_folder)
        folder_layout.addWidget(self.browseButton)

        self.folderSubmitButton = QtWidgets.QPushButton("Submit")
        self.folderSubmitButton.clicked.connect(self.submit_folder)
        folder_layout.addWidget(self.folderSubmitButton)
        self.stackedWidget_2.addWidget(self.page_3)

        self.page_4 = QtWidgets.QWidget()
        self.stackedWidget_2.addWidget(self.page_4)

        self.main.addWidget(self.stackedWidget_2)

        # ---- menu bar / status bar ----
        self.menubar = QtWidgets.QMenuBar(self)
        self.menubar.setGeometry(QtCore.QRect(0, 0, 473, 18))
        self.menuPhoto_Sorter_and_Download = QtWidgets.QMenu(
            "Photo Sorter and Download", self.menubar
        )
        self.menubar.addAction(self.menuPhoto_Sorter_and_Download.menuAction())
        self.setMenuBar(self.menubar)

        self.statusbar = QtWidgets.QStatusBar(self)
        self.setStatusBar(self.statusbar)

        # ---- progress bar (in the status bar, hidden until needed) ----
        self.progressBar = QtWidgets.QProgressBar()
        self.progressBar.setRange(0, 100)
        self.progressBar.setFixedWidth(200)
        self.progressBar.hide()
        self.statusbar.addPermanentWidget(self.progressBar)

        # ---- show/hide logic ----
        self.folderOrCloud.toggled.connect(self.stackedWidget.setVisible)
        self.folderOrCloud.toggled.connect(
            lambda checked: self.stackedWidget_2.setVisible(not checked)
        )
        self.folderOrCloud.setChecked(True)  # default to iCloud

    # ---------- folder ----------
    def choose_folder(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Photo Folder")
        if folder:
            self.folderPath.setText(folder)

    def submit_folder(self):
        folder = self.folderPath.text()
        if not folder:
            self.statusbar.showMessage("Please select a folder first", 3000)
            return

        self.set_busy_folder(True)
        self.statusbar.showMessage("Scanning folder...")

        self.folder_worker = FolderWorker(folder)
        self.folder_worker.progress.connect(self.update_progress)
        self.folder_worker.succeeded.connect(self.folder_done)
        self.folder_worker.failed.connect(self.folder_failed)
        self.folder_worker.start()

    def folder_done(self, output_root):
        self.set_busy_folder(False)
        self.statusbar.showMessage(f"Done: saved to {output_root}")

    def folder_failed(self, message):
        self.set_busy_folder(False)
        self.statusbar.clearMessage()
        QtWidgets.QMessageBox.warning(self, "Folder error", message)

    def set_busy_folder(self, busy):
        self.folderSubmitButton.setEnabled(not busy)
        self.browseButton.setEnabled(not busy)
        self.progressBar.setValue(0)
        self.progressBar.setVisible(busy)

    # ---------- iCloud ----------
    def submit_icloud(self):
        apple_id = self.lineEdit.text().strip()
        password = self.lineEdit_2.text()
        start_date = self.dateEdit.date().toPyDate()

        if not apple_id or not password:
            self.statusbar.showMessage("Enter your iCloud ID and password", 3000)
            return

        self.set_busy(True)
        self.statusbar.showMessage("Logging in...")

        self.worker = ICloudWorker(apple_id, password, start_date)
        self.worker.need_code.connect(self.ask_2fa)
        self.worker.progress.connect(self.update_progress)
        self.worker.succeeded.connect(self.icloud_done)
        self.worker.failed.connect(self.icloud_failed)
        self.worker.start()

    def ask_2fa(self):
        code, ok = QtWidgets.QInputDialog.getText(
            self,
            "Two-Factor Authentication",
            "Enter the 6-digit code sent to your Apple device:",
        )
        self.worker.set_code(code.strip() if ok else None)

    def update_progress(self, done, total):
        percent = int(done * 100 / total) if total else 100
        self.progressBar.setValue(percent)
        self.statusbar.showMessage(f"Processed {done} of {total} photos")

    def icloud_done(self, saved):
        self.matched_photos = saved
        self.set_busy(False)
        self.statusbar.showMessage(f"Done: saved {len(saved)} photos to your Desktop")

    def icloud_failed(self, message):
        self.set_busy(False)
        self.statusbar.clearMessage()
        QtWidgets.QMessageBox.warning(self, "iCloud error", message)

    def set_busy(self, busy):
        self.pushButton.setEnabled(not busy)
        self.progressBar.setValue(0)
        self.progressBar.setVisible(busy)


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())