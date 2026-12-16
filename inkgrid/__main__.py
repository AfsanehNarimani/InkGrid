import os
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .generate import generate

THEME = """
QWidget {background:#f1f4fa;color:#192f4a;font-size:14px}
QWidget#panel, #panel QLabel {background:white;border-radius:14px}
QLabel#brand {font-size:29px;font-weight:800;color:#193e62}
QLabel#muted {color:#576882;font-size:13px}
QLineEdit,QComboBox,QSpinBox {background:#f7f9fc;padding:7px;border:1px solid #d5deeb;border-radius:6px}
QPushButton {background:#deebf8;color:#184772;border:0;border-radius:8px;padding:10px;font-weight:600}
QPushButton:hover {background:#c9e2f5}
QPushButton#primary {background:#007a70;color:white}
QPushButton#primary:hover {background:#00645e}
QPushButton:disabled {background:#e8edf4;color:#8492a8}
QProgressBar {background:#dbe4ef;border:0;border-radius:4px;max-height:8px}
QProgressBar::chunk {background:#009c86;border-radius:4px}
QLabel#canvas {background:#e3eaf3;border-radius:12px}
"""


class Job(QThread):
    progress = pyqtSignal(int)

    def __init__(self, args):
        super().__init__()
        self.args = args
        self.error = ""
        self.done = False

    def run(self):
        try:
            self.done = generate(self.args, self.progress.emit, self.isInterruptionRequested)
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


def button(text, action):
    widget = QPushButton(text)
    widget.clicked.connect(action)
    return widget


def spin(low, high, value):
    field = QSpinBox()
    field.setRange(low, high)
    field.setValue(value)
    return field


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("InkGrid • ساخت دیتاست دست‌خط فارسی")
        self.resize(1060, 730)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.job = None
        self.temp = None
        self.pixmap = QPixmap()
        root = QWidget()
        self.setCentralWidget(root)
        row = QHBoxLayout(root)
        row.setContentsMargins(24, 24, 24, 24)
        row.setSpacing(24)
        self.panel = QWidget()
        self.panel.setObjectName("panel")
        self.panel.setFixedWidth(370)
        row.addWidget(self.panel)
        controls = QVBoxLayout(self.panel)
        controls.setContentsMargins(20, 18, 20, 20)
        controls.setSpacing(12)
        title = QLabel("InkGrid")
        title.setObjectName("brand")
        controls.addWidget(title)
        controls.addWidget(QLabel("ساخت دیتاست دست‌خط فارسی"))
        self.mode = QComboBox()
        self.mode.addItems(
            ["محلی • شماره‌های ساختگی", "محلی • فایل CSV", "OpenRouter • ساختگی و هزینه‌دار"]
        )
        controls.addWidget(self.mode)
        self.source = QLineEdit()
        self.source.setPlaceholderText("CSV • pan,iban")
        self.pick = button("انتخاب فایل", self.browse)
        line = QHBoxLayout()
        line.addWidget(self.source)
        line.addWidget(self.pick)
        controls.addLayout(line)
        self.model = QLineEdit("google/gemini-3.1-flash-image")
        controls.addWidget(self.model)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setObjectName("muted")
        controls.addWidget(self.info)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        self.kind = QComboBox()
        self.kind.addItems(["ترکیبی • سهم برابر", "فقط کارت", "فقط شبا", "هر دو در یک تصویر"])
        self.count = spin(1, 10000, 1)
        self.size = spin(256, 2048, 768)
        self.size.setSingleStep(128)
        self.angle = spin(0, 30, 15)
        self.seed = spin(0, 2147483647, 42)
        for label, field in [
            ("محتوای نمونه", self.kind),
            ("تعداد شبکه‌ها", self.count),
            ("ضلع هر خانه (پیکسل)", self.size),
            ("حداکثر زاویه (درجه)", self.angle),
            ("بذر تصادفی", self.seed),
        ]:
            form.addRow(label, field)
        controls.addLayout(form)
        self.out = QLineEdit(str(Path.home() / "InkGrid" / "run-001"))
        for field in [self.out, self.model, self.source]:
            field.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        controls.addWidget(QLabel("پوشهٔ خروجی"))
        output = QHBoxLayout()
        output.addWidget(self.out)
        output.addWidget(button("انتخاب", self.destination))
        controls.addLayout(output)
        controls.addStretch()
        controls.addWidget(button("پیش‌نمایش محلی با اعداد ساختگی", lambda: self.start(True)))
        self.go = button("", lambda: self.start(False))
        self.go.setObjectName("primary")
        controls.addWidget(self.go)
        self.mode.currentIndexChanged.connect(self.update_mode)
        self.count.valueChanged.connect(self.update_mode)
        self.update_mode()
        view = QVBoxLayout()
        row.addLayout(view, 1)
        self.heading = QLabel("پیش‌نمایش شبکهٔ ۳ × ۳")
        view.addWidget(self.heading)
        self.canvas = QLabel("برای دیدن نمونه، پیش‌نمایش محلی را بزنید.")
        self.canvas.setObjectName("canvas")
        self.canvas.setMinimumSize(320, 320)
        self.canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.canvas.setSizePolicy(
            self.canvas.sizePolicy().Policy.Ignored, self.canvas.sizePolicy().Policy.Ignored
        )
        view.addWidget(self.canvas, 1)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setValue(0)
        view.addWidget(self.bar)
        actions = QHBoxLayout()
        self.status = QLabel("آماده")
        self.status.setWordWrap(True)
        actions.addWidget(self.status, 1)
        self.stop = button("توقف", self.cancel)
        self.open = button("نمایش پوشه", self.reveal)
        for widget in [self.stop, self.open]:
            widget.setEnabled(False)
            actions.addWidget(widget)
        view.addLayout(actions)

    def update_mode(self):
        mode = self.mode.currentIndex()
        self.source.setVisible(mode == 1)
        self.pick.setVisible(mode == 1)
        self.model.setVisible(mode == 2)
        self.info.setText(
            [
                "تولید آفلاین با ۹ سبک نوشتار و نور متفاوت.",
                "فقط ردیف‌های دارای کارت و شبا خوانده می‌شوند. شماره‌ها در خروجی هم ذخیره می‌شوند.",
                "کلید از OPENROUTER_API_KEY خوانده می‌شود. فقط دادهٔ ساختگی ارسال می‌شود.",
            ][mode]
        )
        self.go.setText(f"تولید {9 * self.count.value():,} نمونه")

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "فایل شماره‌ها", "", "CSV (*.csv)")
        if path:
            self.source.setText(path)

    def destination(self):
        path = QFileDialog.getExistingDirectory(self, "پوشهٔ خروجی")
        if path:
            self.out.setText(path)

    def start(self, preview):
        mode = 0 if preview else self.mode.currentIndex()
        source = Path(self.source.text()).expanduser() if mode == 1 else None
        model = [self.model.text().strip()] if mode == 2 else None
        if source and not source.is_file():
            return QMessageBox.warning(self, "ورودی", "فایل CSV را انتخاب کنید.")
        if not preview and not self.out.text().strip():
            return QMessageBox.warning(self, "خروجی", "پوشهٔ خروجی را انتخاب کنید.")
        if model:
            if not model[0] or not os.getenv("OPENROUTER_API_KEY"):
                return QMessageBox.warning(
                    self, "OpenRouter", "نام مدل و OPENROUTER_API_KEY لازم است."
                )
            if (
                QMessageBox.question(
                    self, "OpenRouter", f"تا {9 * self.count.value()} درخواست هزینه‌دار ارسال شود؟"
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
        self.temp = tempfile.TemporaryDirectory() if preview else None
        args = Namespace(
            source=source,
            model=model,
            grids=1 if preview else self.count.value(),
            size=min(512, self.size.value()) if preview else self.size.value(),
            seed=self.seed.value(),
            kind=["mixed", "pan", "iban", "both"][self.kind.currentIndex()],
            angle=self.angle.value(),
            out=Path(self.temp.name if preview else self.out.text()).expanduser().resolve(),
        )
        self.panel.setEnabled(False)
        self.open.setEnabled(False)
        self.stop.setEnabled(True)
        self.bar.setRange(0, args.grids * 9)
        self.bar.setValue(0)
        self.status.setText("در حال تولید…")
        self.heading.setText("پیش‌نمایش ساختگی" if preview else "آخرین شبکهٔ کامل")
        self.pixmap = QPixmap()
        self.canvas.clear()
        self.job = Job(args)
        self.job.progress.connect(self.progress)
        self.job.finished.connect(self.finish)
        self.job.start()

    def cancel(self):
        self.job.requestInterruption()
        self.stop.setEnabled(False)
        self.status.setText("توقف پس از پایان نمونهٔ جاری…")

    def progress(self, n):
        self.bar.setValue(n)
        self.status.setText(f"{n} از {self.bar.maximum()} نمونه")
        if n > 9 and n % 9 == 1:
            self.show_grid(n // 9 - 1)

    def show_grid(self, index):
        self.pixmap = QPixmap(str(self.job.args.out / f"grid_{index:05}" / "grid.png"))
        self.scale_preview()

    def scale_preview(self):
        if not self.pixmap.isNull():
            self.canvas.setPixmap(
                self.pixmap.scaled(
                    self.canvas.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.scale_preview()

    def finish(self):
        self.panel.setEnabled(True)
        self.stop.setEnabled(False)
        self.open.setEnabled(self.temp is None and self.job.args.out.is_dir())
        if self.job.error:
            self.status.setText("خطا در تولید")
            QMessageBox.warning(self, "InkGrid", self.job.error)
        elif self.job.done:
            self.show_grid(self.job.args.grids - 1)
            self.status.setText(
                "پیش‌نمایش موقت"
                if self.temp
                else f"{self.bar.maximum()} نمونه ذخیره شد • نیازمند بررسی"
            )
        else:
            self.status.setText("متوقف شد. برای ادامه، با همان تنظیمات اجرا کنید.")
        if self.temp:
            self.temp.cleanup()
            self.temp = None

    def reveal(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.job.args.out)))

    def closeEvent(self, event):
        if self.job and self.job.isRunning():
            self.cancel()
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(THEME)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
