def style(dark):
    bg, card, ink, muted, line, soft, accent = (
        ("#151823", "#202433", "#f0f1fa", "#a8b0c8", "#323749", "#343151", "#b3abff")
        if dark
        else (
            "#f5f6fb",
            "#ffffff",
            "#20253b",
            "#707992",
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
    QPushButton#nav {{text-align:left;padding:12px 15px;font-size:15px}}
    QPushButton#nav:checked {{background:{soft};color:{accent};font-weight:bold}}
    QPushButton#primary {{background:#6356dc;color:white;font-weight:bold;padding:10px 18px}}
    QPushButton#primary:hover {{background:#786bf2}}
    QPushButton#cta {{background:white;color:#5444c9;font-weight:bold;padding:10px 18px}}
    QPushButton#cta:hover {{background:#ebe9ff}}
    QPushButton#outline,QLineEdit {{border:1px solid {line};border-radius:9px;background:{card};padding:9px 12px}}
    QPushButton#outline:hover,QLineEdit:focus {{border:1px solid {accent}}}
    QDialog,QMenu {{background:{card}}}
    QScrollBar:vertical{{background:transparent;width:8px}}
    QScrollBar::handle:vertical{{background:{line};min-height:30px;border-radius:4px}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0}}
    """
