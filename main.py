import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _apply_dark_theme(app):
    from PyQt5.QtGui import QPalette, QColor

    dark = QPalette()
    dark.setColor(QPalette.Window,          QColor(28, 28, 28))
    dark.setColor(QPalette.WindowText,      QColor(220, 220, 220))
    dark.setColor(QPalette.Base,            QColor(18, 18, 18))
    dark.setColor(QPalette.AlternateBase,   QColor(38, 38, 38))
    dark.setColor(QPalette.ToolTipBase,     QColor(255, 255, 220))
    dark.setColor(QPalette.ToolTipText,     QColor(0, 0, 0))
    dark.setColor(QPalette.Text,            QColor(220, 220, 220))
    dark.setColor(QPalette.Button,          QColor(45, 45, 45))
    dark.setColor(QPalette.ButtonText,      QColor(220, 220, 220))
    dark.setColor(QPalette.BrightText,      QColor(255, 80, 80))
    dark.setColor(QPalette.Link,            QColor(66, 155, 255))
    dark.setColor(QPalette.Highlight,       QColor(66, 155, 255))
    dark.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    dark.setColor(QPalette.Disabled, QPalette.Text,       QColor(90, 90, 90))
    dark.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(90, 90, 90))
    app.setPalette(dark)

    app.setStyleSheet("""
        QToolTip { color:#000; background:#ffffdc; border:1px solid #888; }

        QTabWidget::pane  { border:1px solid #3a3a3a; background:#1c1c1c; }
        QTabBar::tab      { background:#2d2d2d; color:#bbb; padding:8px 18px;
                            margin-right:2px; border-radius:4px 4px 0 0; }
        QTabBar::tab:selected { background:#3c3c3c; color:#fff;
                                border-bottom:2px solid #429bff; }
        QTabBar::tab:hover    { background:#383838; }

        QGroupBox { border:1px solid #3a3a3a; border-radius:4px;
                    margin-top:10px; padding-top:10px; }
        QGroupBox::title { subcontrol-origin:margin; left:10px;
                           padding:0 4px; color:#888; font-size:11px; }

        QLineEdit  { background:#1e1e1e; border:1px solid #3a3a3a;
                     border-radius:3px; padding:5px; color:#dcdcdc; }
        QLineEdit:focus { border:1px solid #429bff; }

        QPushButton { background:#3c3c3c; border:1px solid #4a4a4a;
                      border-radius:4px; padding:6px 14px; color:#dcdcdc; }
        QPushButton:hover    { background:#4a4a4a; }
        QPushButton:pressed  { background:#2a2a2a; }
        QPushButton:disabled { background:#2a2a2a; color:#555; }

        QTableWidget   { gridline-color:#2a2a2a; border:none; }
        QTableWidget::item { padding:4px; }
        QTableWidget::item:selected { background:#2a4a6a; }
        QHeaderView::section { background:#2d2d2d; color:#888; padding:6px;
                               border:none; border-right:1px solid #3a3a3a;
                               font-size:11px; }

        QScrollBar:vertical   { background:#1c1c1c; width:8px; border:none; }
        QScrollBar::handle:vertical   { background:#4a4a4a; border-radius:4px; min-height:20px; }
        QScrollBar:horizontal { background:#1c1c1c; height:8px; border:none; }
        QScrollBar::handle:horizontal { background:#4a4a4a; border-radius:4px; min-width:20px; }
        QScrollBar::add-line, QScrollBar::sub-line { background:none; border:none; }

        QComboBox { background:#3c3c3c; border:1px solid #4a4a4a;
                    border-radius:4px; padding:5px; color:#dcdcdc; }
        QComboBox::drop-down    { border:none; width:20px; }
        QComboBox QAbstractItemView { background:#2d2d2d; color:#dcdcdc;
                                      selection-background-color:#2a4a6a; }

        QTextEdit  { background:#1e1e1e; border:1px solid #3a3a3a; color:#dcdcdc; }
        QSplitter::handle { background:#2a2a2a; }
        QStatusBar { background:#1c1c1c; color:#888; font-size:11px; }
        QLabel     { color:#dcdcdc; }
        QCheckBox  { color:#dcdcdc; }
        QSpinBox   { background:#1e1e1e; border:1px solid #3a3a3a;
                     border-radius:3px; padding:4px; color:#dcdcdc; }
    """)


def main():
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtCore import Qt

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("IBKR AI Trader")
    app.setApplicationVersion("1.0.0")
    app.setStyle("Fusion")
    _apply_dark_theme(app)

    from src.config import Config
    from src.database import Database
    from src.ui.main_window import MainWindow

    config = Config()
    db = Database()

    window = MainWindow(config, db)
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
