from PySide6.QtGui import QColor

from academy_os.models import Theme


def stylesheet(t: Theme):
    dark = t.mode == "dark"
    base = t.secondary if dark else "#e9edf7"
    primary_text = "#10251e" if QColor(t.primary).lightnessF() > 0.55 else "#ffffff"
    surface = QColor(t.surface_color if dark else "#ffffff")
    surface.setAlpha(int(255 * (1 - t.transparency / 100)))
    rgba = f"rgba({surface.red()},{surface.green()},{surface.blue()},{surface.alpha()})"
    top = surface.lighter(135)
    top.setAlpha(surface.alpha())
    shine = f"rgba({top.red()},{top.green()},{top.blue()},{top.alpha()})"
    rim = QColor(t.border_color)
    primary = QColor(t.primary).lighter(125).name()
    border = 20 + int(t.glass * 0.5)
    padding = 8 if t.density == "compact" else 12
    backgrounds = {"Aurora": t.secondary if dark else "#f2f7fc", "Slate": base, "Pearl": "#c9d4e9"}
    bg = backgrounds.get(t.background, base)
    button_background = (
        f"qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {primary},stop:1 {t.primary})"
        if t.button_style == "glow"
        else t.primary
    )
    image = ""
    if t.background_image:
        path = t.background_image.replace("\\", "/").replace('"', "")
        image = f'border-image: url("{path}") 0 0 0 0 stretch stretch;'
    return f'''
        QWidget {{ font-family: "{t.font}"; font-size: {t.font_size}px; color: {t.font_color}; }}
        QMainWindow, QDialog, QWizard, QWizardPage, QWidget#formbody {{ background: {base}; }}
        QWidget#workspace {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {base}, stop:1 {bg}); {image} }}
        QFrame#card, QWidget#card {{ background:qlineargradient(x1:0,y1:0,x2:0.8,y2:1,
            stop:0 {shine},stop:0.35 {rgba},stop:1 {rgba}); border: 1px solid
            rgba({rim.red()},{rim.green()},{rim.blue()},{border}); border-radius: {t.radius}px; }}
        QFrame#hero {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {t.secondary}, stop:1 {t.primary}); border-radius:{t.radius}px; }}
        QLabel {{ background: transparent; border: none; color:{t.font_color}; }}
        QLabel#title {{ font-size: 30px; font-weight: 650; }}
        QLabel#pulseTitle {{ font-size:26px; font-weight:700; }}
        QLabel#pulseValue {{ font-size:25px; font-weight:650; }}
        QTextEdit#conversation {{ background:transparent; border:none; padding:10px; }}
        QPlainTextEdit#composer, QTextEdit#composer {{ border:1px solid {t.primary};
            background:{rgba}; border-radius:16px; padding:12px; }}
        QFrame#pulseNav {{ background:{rgba}; border:1px solid
            rgba({rim.red()},{rim.green()},{rim.blue()},45); border-radius:20px; }}
        QPushButton#navItem {{ background:transparent; padding:9px 12px; border:none; }}
        QPushButton#navItem:checked {{ background:{button_background}; color:{primary_text}; }}
        QPushButton#navItem:hover {{ border:1px solid {t.primary}; }}
        QFrame#pulseMetric, QFrame#pulseHero, QFrame#pulseCopilot {{
            background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {shine},stop:1 {rgba});
            border:1px solid rgba({rim.red()},{rim.green()},{rim.blue()},65);
            border-radius:{t.radius}px; }}
        QFrame#focusHero {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {shine},stop:1 {rgba}); border:1px solid {t.primary};
            border-radius:{t.radius + 4}px; }}
        QFrame#analyticsCard, QFrame#focusMetric {{ background:{rgba}; border:1px solid
            rgba({rim.red()},{rim.green()},{rim.blue()},55); border-radius:{t.radius}px; }}
        QLabel#focusTitle {{ font-size:30px; font-weight:700; }}
        QFrame#conductorHero {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
            stop:0 {shine},stop:1 {rgba}); border:1px solid {t.accent};
            border-radius:{t.radius + 4}px; }}
        QLabel#conductorTitle {{ font-size:26px; font-weight:700; }}
        QFrame#conductorMetric {{ background:{rgba}; border:1px solid
            rgba({rim.red()},{rim.green()},{rim.blue()},50); border-radius:{t.radius}px; }}
        QPushButton#conductorMetricLink {{ background:transparent; border:none;
            padding:0; color:{t.accent}; font-size:12px; font-weight:650; }}
        QListWidget::item {{ padding:8px; border-bottom:1px solid rgba(160,180,220,25); }}
        QListWidget::item:selected {{ background:{rgba}; color:{t.font_color};
            border-left:3px solid {t.accent}; }}
        QLabel#focusValue {{ font-size:27px; font-weight:650; }}
        QPushButton#focusRow {{ background:transparent; border:none; padding:10px; }}
        QPushButton#focusDecision {{ border-left:3px solid {t.primary}; padding:10px; }}
        QLabel#value {{ font-size: 34px; font-weight: 650; }}
        QLabel#section {{ font-size:17px; font-weight:650; }}
        QLabel#metric {{ font-size:25px; font-weight:650; }}
        QFrame#heroGlass {{ background:{rgba}; border:1px solid
            rgba(205,220,240,65); border-radius:{t.radius}px; }}
        QTableWidget, QTabWidget::pane, QTextEdit, QPlainTextEdit {{ background:{rgba};
            border:1px solid rgba(160,180,220,40); border-radius:12px; }}
        QTableWidget::item {{ padding:8px; border-bottom:1px solid rgba(160,180,220,20); }}
        QTableWidget::item:selected {{ background:rgba(85,130,220,100); }}
        QHeaderView::section {{ background:{base}; color:{t.font_color};
            border:none; padding:12px 6px; font-weight:600; }}
        QTabBar::tab {{ background:{base}; padding:10px; border-radius:8px; }}
        QTabBar::tab:selected {{ background:{rgba}; border-bottom:2px solid {t.accent}; }}
        QMenu {{ background:{base}; padding:8px; border:1px solid {t.primary}; }}
        QMenu::item {{ padding:10px 24px; border-radius:6px; }}
        QMenu::item:selected {{ background:{t.primary}; }}
        QDateEdit, QDateTimeEdit {{ background:{rgba}; padding:8px; border-radius:8px; }}
        QLabel#eyebrow {{ color:{t.accent}; font-size:11px; font-weight:700; }}
        QPushButton {{ background:{rgba}; border:1px solid rgba(160,180,220,40);
            border-radius:10px; padding:{padding}px 18px; text-align:left; }}
        QPushButton:hover {{ border-color:{t.primary}; }}
        QPushButton#primary:disabled, QPushButton:disabled {{ background:{rgba};
            color:rgba(140,160,175,150);
            border-color:rgba(140,160,175,25); }}
        QPushButton:checked, QPushButton#primary {{ background:{button_background};
            color:{primary_text}; }}
        QLineEdit, QComboBox, QTimeEdit, QSpinBox, QFontComboBox {{ background:{rgba};
            color:{t.font_color};
            border:1px solid rgba(160,180,220,65); border-radius:8px; padding:8px; }}
        QLineEdit:focus, QComboBox:focus {{ border-color:{t.primary}; }}
        QComboBox QAbstractItemView, QListWidget {{ background:{base}; color:{t.font_color};
            selection-background-color:{t.primary}; border-radius:8px; padding:8px; }}
        QScrollArea {{ background:transparent; border:none; }}
        QScrollBar:vertical {{ width:8px; background:transparent; }}
        QScrollBar::handle:vertical {{ background:{t.primary};
            border-radius:4px; min-height:30px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
        QSlider::groove:horizontal {{ height:4px; background:{t.secondary}; }}
        QSlider::handle:horizontal {{ background:{t.accent}; width:16px; margin:-6px 0;
            border-radius:8px; }}
        QProgressBar {{ border:1px solid rgba(160,180,220,40); border-radius:8px;
            background:{rgba}; text-align:center; min-height:22px; }}
        QProgressBar::chunk {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,
            stop:0 {t.primary},stop:1 {t.accent}); border-radius:7px; }}
        QToolTip {{ background:{base}; color:{t.font_color}; border:1px solid {t.primary}; }}
    '''
