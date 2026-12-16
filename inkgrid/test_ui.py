import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_window(tmp_path):
    from PyQt6.QtWidgets import QApplication

    from .__main__ import THEME, Window

    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(THEME)
    window = Window()
    window.show()
    window.out.setText(str(tmp_path))
    window.size.setValue(384)
    window.start(True)
    assert window.job.wait(15000)
    assert not window.job.error
    app.processEvents()
    assert not window.pixmap.isNull()
    assert not list(tmp_path.iterdir())
    window.start(False)
    assert window.job.wait(15000)
    assert not window.job.error
    app.processEvents()
    assert (tmp_path / "grid_00000/grid.png").exists()
    assert window.open.isEnabled()
    window.count.setValue(10)
    window.start(False)
    window.cancel()
    assert window.job.wait(15000)
    app.processEvents()
    assert not window.job.done
    window.close()
