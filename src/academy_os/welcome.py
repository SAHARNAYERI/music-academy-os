"""Shared emerald/gold entry canvas; native widgets and no network assets."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QRadialGradient
from PySide6.QtWidgets import QDialog, QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from academy_os.models import Theme

EMERALD_GOLD = Theme(
    name="Emerald Gold",
    primary="#d9b25b",
    secondary="#052c22",
    accent="#69d8b5",
    font_color="#f3f7f3",
    surface_color="#082b22",
    border_color="#78a994",
    background="Slate",
    background_dim=68,
    radius=24,
    chart_color="#74d7b6",
)

ENTRY_STYLE = """
QWidget{color:#edf6ee;
font-family:"Segoe UI";
font-size:14px;
}
QDialog,QScrollArea,QWidget#entryContent{background:transparent;
}
QFrame#entryCard{background:rgba(3,40,29,228);
border:1px solid #365b49;
border-radius:30px;
}
QLabel{background:transparent;
border:0;
}
QLabel#entryTitle{font-size:29px;
font-weight:700;
color:#f8fbf8;
}
QLabel#entryEyebrow{color:#e4c471;
font-size:11px;
font-weight:700;
letter-spacing:2px;
}
QLabel#entryHint{color:#a4bfb1;
line-height:1.5;
}
QLabel#entryError{color:#ffb9a7;
font-size:12px;
}
QLineEdit,QComboBox,QTimeEdit{background:#031d15;
color:#f2f7f1;

 border:1px solid #315848;
border-radius:14px;
padding:13px;
min-height:22px;
}
QLineEdit:focus,QComboBox:focus,QTimeEdit:focus{border:2px solid #62ba94;
padding:12px;
}
QComboBox::drop-down{border:0;
width:25px;
} QComboBox QAbstractItemView{background:#082e22;
selection-background-color:#325c46;
}
QPushButton{background:#143c2d;
color:#dcebdc;
border:1px solid #365d49;
border-radius:14px;
padding:13px;
}
QPushButton#entryPrimary{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,
stop:0 #d5a745,stop:1 #f1d37e);

 color:#142017;
border:0;
font-weight:600;
font-size:16px;
min-height:28px;
}
QPushButton#entryPrimary:hover{background:#f0d88d;
}
QPushButton#entryLink{background:transparent;
border:0;
color:#afc5b6;
padding:7px;
font-size:12px;
}
QPushButton:disabled{background:#1c392d;
color:#768f7f;
}
QCheckBox{spacing:7px;
color:#a9c4b4;
} QCheckBox::indicator{width:16px;
height:16px;
}
QScrollBar:vertical{background:transparent;
width:5px;
} QScrollBar::handle:vertical{background:#3f7057;
border-radius:2px;
min-height:30px;
}
QScrollBar::add-line,QScrollBar::sub-line{height:0px;
}
"""


class EntryCanvas(QWidget):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#04160f"))
        glow = QRadialGradient(
            self.width() / 2, self.height() * 0.35, max(self.width(), self.height()) * 0.62
        )
        glow.setColorAt(0, QColor("#0b4936"))
        glow.setColorAt(0.55, QColor("#062a1d"))
        glow.setColorAt(1, QColor("#04160f"))
        painter.fillRect(self.rect(), glow)


class EntryDialog(QDialog):
    def __init__(self, title, hint, parent=None, wide=False):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMinMaxButtonsHint)
        self.setWindowTitle("Music Academy OS")
        self.setStyleSheet(ENTRY_STYLE)
        self.resize(1100, 840)
        self.setMinimumSize(520, 460)
        screen = self.screen().availableGeometry()
        self.resize(min(1100, screen.width()), min(840, screen.height()))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        canvas = EntryCanvas()
        outer.addWidget(canvas)
        frame_layout = QVBoxLayout(canvas)
        frame_layout.setContentsMargins(28, 20, 28, 20)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        content = QWidget()
        content.setObjectName("entryContent")
        arrangement = QVBoxLayout(content)
        arrangement.setContentsMargins(0, 0, 0, 0)
        arrangement.addStretch()
        self.card = QFrame()
        self.card.setObjectName("entryCard")
        self.card.setMaximumWidth(660 if wide else 500)
        self.card.setMinimumWidth(430)
        self.body = QVBoxLayout(self.card)
        self.body.setContentsMargins(42, 32, 42, 30)
        self.body.setSpacing(15)
        self.crest = QLabel()
        self.crest.setAlignment(Qt.AlignCenter)
        self.set_logo("")
        self.body.addWidget(self.crest)
        self.eyebrow = QLabel("PRIVATE & OFFLINE")
        self.eyebrow.setObjectName("entryEyebrow")
        self.eyebrow.setAlignment(Qt.AlignCenter)
        self.body.addWidget(self.eyebrow)
        self.title = QLabel(title)
        self.title.setWordWrap(True)
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setObjectName("entryTitle")
        self.body.addWidget(self.title)
        self.hint = QLabel(hint)
        self.hint.setObjectName("entryHint")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        self.body.addWidget(self.hint)
        arrangement.addWidget(self.card, 0, Qt.AlignHCenter)
        arrangement.addStretch()
        self.scroll.setWidget(content)
        frame_layout.addWidget(self.scroll)

    def set_logo(self, path):
        icon = QIcon(path) if path else QIcon(str(Path(__file__).parent / "assets/app.ico"))
        self.crest.setPixmap(icon.pixmap(84, 84))

    def show_error(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))
        if message:
            self.scroll.ensureWidgetVisible(self.error)
