def style(dark):
    bg, card, ink, muted, line, soft, accent = (
        ("#151823", "#202433", "#f0f1fa", "#b7bfd6", "#323749", "#343151", "#b3abff")
        if dark
        else (
            "#f5f6fb",
            "#ffffff",
            "#20253b",
            "#606b84",
            "#e5e7f1",
            "#eeedff",
            "#5c50d8",
        )
    )
    return f"""
    * {{font-family:'Microsoft YaHei UI';font-size:14px;color:{ink};}}
    QMainWindow,QScrollArea,QWidget#body {{background:{bg};border:0}}
    QFrame#side {{background:{card};border-right:1px solid {line}}}
    QFrame#card {{background:{card};border:1px solid {line};border-radius:16px}}
    QTabWidget::pane {{border:0;padding-top:8px}}
    QTabBar::tab {{padding:9px 19px;margin-right:6px;border-radius:9px;color:{muted}}}
    QTabBar::tab:hover,QListWidget::item:hover {{background:{bg};color:{ink}}}
    QTabBar::tab:selected {{color:{accent};background:{soft};font-weight:bold}}
    QListWidget {{background:{card};border:1px solid {line};border-radius:9px}}
    QListWidget::item {{padding:10px 5px;border-bottom:1px solid {line}}}
    QListWidget::item:selected {{background:{soft};color:{accent}}}
    QRadioButton {{spacing:6px;color:{ink}}}
    QFrame#metric {{background:{soft};border-radius:12px}}
    QSpinBox {{background:{card};border:1px solid {line};padding:8px 20px 8px 10px;border-radius:8px;min-width:76px}}
    QFrame#hero {{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #5344cb,stop:1 #8277f4);border-radius:18px}}
    QLabel {{background:transparent}}
    QLabel#brand {{font: bold 23px 'Segoe UI';}}
    QLabel#title {{font-weight:bold;font-size:25px}}
    QLabel#head {{font-weight:bold;font-size:17px}}
    QLabel#white {{color:white;font-size:25px;font-weight:bold}}
    QLabel#light {{color:#efedff;font-size:14px}}
    QLabel#muted {{color:{muted};font-size:13px}}
    QLabel#small {{color:{muted};font-size:12px;font-weight:bold}}
    QLabel#pill {{background:{soft};color:{accent};border-radius:10px;padding:5px 10px;font-size:12px}}
    QLabel#rule {{background:{line};}}
    QPushButton {{border:0;background:transparent;padding:9px 13px;border-radius:9px;color:{muted};font-weight:500}}
    QPushButton:hover {{background:{soft};color:{accent}}}
    QPushButton#ghost {{color:white;border:1px solid #afa8f5;padding:9px 16px}}
    QPushButton#ghost:hover {{background:#776be6}}
    QPushButton#shortcut {{background:{card};color:{ink};border:1px solid {line};padding:15px 6px;font-weight:bold;border-radius:12px}}
    QPushButton#shortcut:hover {{background:{soft};color:{accent};border-color:{accent}}}
    QPushButton#nav {{text-align:left;padding:12px 15px;font-size:15px}}
    QPushButton#nav:checked {{background:{soft};color:{accent};font-weight:bold}}
    QPushButton#primary {{background:#6356dc;color:white;font-weight:bold;padding:10px 18px}}
    QPushButton#primary:hover {{background:#786bf2}}
    QPushButton#danger {{background:{card};color:#da5b5b;border:1px solid #da7878;padding:9px 14px}}
    QPushButton#danger:hover {{color:white;background:#ce5353}}
    QPushButton#danger:disabled,QPushButton#primary:disabled {{background:{line};color:{muted};border:0}}
    QCheckBox {{spacing:6px;font-size:13px;color:{muted}}}
    QPushButton#cta {{background:white;color:#5444c9;font-weight:bold;padding:10px 18px}}
    QPushButton#cta:hover {{background:#ebe9ff}}
    QPushButton#outline,QLineEdit {{border:1px solid {line};border-radius:9px;background:{card};padding:9px 12px}}
    QPushButton#outline:hover,QLineEdit:focus {{border:1px solid {accent}}}
    QDialog,QMenu {{background:{card}}}
    QFrame#drop {{background:{soft};border:1px dashed {accent};border-radius:15px}}
    QFrame#drop[active="true"] {{border:3px solid {accent}}}
    QComboBox,QPlainTextEdit,QTextBrowser {{border:1px solid {line};background:{card};border-radius:9px;padding:9px 12px;selection-background-color:#6755df;selection-color:white}}
    QTextBrowser#messages {{border:0;padding:4px 9px;font-size:15px}}
    QPlainTextEdit#composer {{background:{bg};border:1px solid {line};padding:8px 12px}}
    QPlainTextEdit#composer:focus {{border-color:{accent}}}
    QComboBox:focus,QPlainTextEdit:focus,QSpinBox:focus {{border-color:{accent}}}
    QLineEdit,QPlainTextEdit {{placeholder-text-color:{muted}}}
    QComboBox::drop-down {{border:none;width:27px}}
    QMenu,QComboBox QAbstractItemView {{background:{card};color:{ink};padding:5px;border:1px solid {line};selection-background-color:{soft};selection-color:{accent}}}
    QMenu::item {{padding:9px 24px 9px 12px}}
    QMenu::item:selected {{color:{accent};background:{soft}}}
    QTableWidget {{border:none;gridline-color:{line};background:{card};selection-background-color:{soft};selection-color:{accent}}}
    QTableWidget::item {{border-bottom:1px solid {line};padding:0 5px;font-size:13px}}
    QHeaderView::section {{background:{bg};color:{muted};padding:8px 5px;border:0;font-size:12px}}
    QPushButton#smallAction {{color:{accent};padding:7px 4px;font-size:13px}}
    QProgressBar {{background:{line};border:0}}
    QProgressBar::chunk {{background:{accent}}}
    QPushButton:disabled {{color:{muted};background:{line}}}
    QScrollBar:vertical{{background:transparent;width:8px}}
    QScrollBar::handle:vertical{{background:{line};min-height:30px;border-radius:4px}}
    QScrollBar::handle:vertical:hover{{background:{muted}}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0}}
    """
