# Variables para Matplotlib (BarChart en main_frame.py)
CHART_BG_COLOR = "#0b1220"
CHART_PLOT_BG_COLOR = "#1e293b"
CHART_TEXT_COLOR = "#e2e8f0"
CHART_BAR_COLOR = "#2563eb"
CHART_LINE_COLOR = "#f59e0b"
CHART_BORDER_COLOR = "#334155"

# Hoja de estilos global para PyQt5
GLOBAL_STYLESHEET = """

/* =======================================================
   CANVAS / LIENZO DE DIBUJO
   ======================================================= */
QGraphicsView {
    background-color: #ffffff;  /* Fondo completamente blanco */
    border: 1px solid #334155;  /* Borde sutil para separarlo de los paneles */
    border-radius: 10px;
}

/* =======================================================
   ESTILOS BASE (Ventanas y Fondos)
   ======================================================= */
QMainWindow, QDialog, QWidget#LoginFrame, QWidget#MainFrame { 
    background-color: #0f172a; 
}
QWidget { background: transparent; }
QScrollArea { background: transparent; border: none; }

/* =======================================================
   TEXTOS Y ETIQUETAS
   ======================================================= */
QLabel { color: #e2e8f0; font-size: 14px; }
QLabel#Title { font-size: 20px; font-weight: 700; color: #e2e8f0; letter-spacing: 0.3px; }
QLabel#Subtitle { color: #94a3b8; font-size: 13px; font-style: italic; }
QLabel#NIA_Label { color: #e2e8f0; font-size: 20px; font-weight: 700; padding: 5px 0; }
QLabel#SiLabel { font-size: 11px; font-style: italic; color: #94a3b8; }
QLabel#FactorLabel { font-size: 11px; color: #cbd5e1; font-weight: 500; }
QLabel#TicksLabel { font-size: 16px; font-weight: bold; color: #38bdf8; background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 6px; }
QLabel#MatrixDiagText { color: #64748b; font-weight: bold; font-size: 11px; }

/* =======================================================
   INPUTS (Campos de texto, Combos, Spinners)
   ======================================================= */
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox { 
    background: #111827; 
    color: #e5e7eb; 
    border: 1px solid #334155; 
    border-radius: 8px; 
    padding: 6px 8px; 
    font-size: 13px; 
}
QLineEdit#ReadOnly { background: #1e293b; color: #94a3b8; font-weight: bold; border: 1px solid #334155; }
QLineEdit#NIAField { background: #1e293b; color: #38bdf8; font-size: 16px; font-weight: 700; border: 1px solid #2563eb; }
QComboBox::drop-down { border: 0px; padding-right: 10px; }
QComboBox QAbstractItemView { background: #1e293b; color: #e5e7eb; border: 1px solid #334155; selection-background-color: #2563eb; selection-color: white; padding: 4px; outline: 0px; }
QComboBox QAbstractItemView::item:disabled { color: #93a3b8; background: #0b1220; }
QComboBox#ConnectorCombo { color: #f59e0b; font-weight: bold; border: 1px solid #d97706; background: #1e293b; }

QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border; width: 18px; border-left: 1px solid #334155; background: #1e293b;
}
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-position: top right; border-top-right-radius: 8px; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-position: bottom right; border-bottom-right-radius: 8px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background: #334155; }

/* =======================================================
   BOTONES
   ======================================================= */
/* =======================================================
   BOTONES
   ======================================================= */
QPushButton { border-radius: 8px; padding: 6px 8px; font-weight: 600; font-size: 13px; background: #334155; color: white; }
QPushButton:hover { background: #475569; }

/* Efecto hover y estilos para los botones del Login */
QPushButton#PrimaryLarge { background: #2563eb; color: white; border: 1px solid #1d4ed8; padding: 10px; font-size: 14px;}
QPushButton#PrimaryLarge:hover { background: #1d4ed8; }
QPushButton#PrimaryLarge:disabled { background-color: #1e293b; color: #64748b; border: 1px solid #334155; }

/* Eliminamos el max-width para que no corte el texto en pantallas con otra escala */
QPushButton#Primary { background: #2563eb; color: white; border: 1px solid #1d4ed8; min-width: 38px; padding: 4px 6px; font-size: 12px; }
QPushButton#Primary:hover { background: #1d4ed8; }
QPushButton#Primary:disabled { background-color: #1e293b; color: #64748b; border: 1px solid #334155; }

QPushButton#Danger { background: #dc2626; color: white; border: 1px solid #b91c1c; }
QPushButton#Danger:hover { background: #b91c1c; }
QPushButton#Danger:disabled { background: #451a1a; color: #9ca3af; border-color: #451a1a; }

QPushButton#Ghost { background: transparent; color: #93c5fd; border: 1px solid #334155; }
QPushButton#Ghost:hover { background: #1e293b; color: #dbeafe; border-color: #475569; }

/* Eliminamos el max-width para que el texto "Cancel" respire */
QPushButton#CancelButton { min-width: 52px; background: #475569; border: 1px solid #334155; color: #cbd5e1; font-size: 12px; padding: 4px 6px; }
QPushButton#CancelButton:hover { background: #64748b; }

QPushButton#FilterButton { 
    background: #1e293b; 
    color: #cbd5e1; 
    border: 1px solid #334155; 
    padding: 2px;           
    font-size: 11px;       
    min-width: 50px;        
    max-width: 50px;        
    min-height: 24px;       
    max-height: 24px;       
}
QPushButton#FilterButton:hover { background: #334155; border-color: #475569; }
QPushButton#FilterButton:checked { background: #2563eb; color: white; border-color: #1d4ed8; }

QPushButton#MiniAddButton { background: #0f766e; color: #e2e8f0; border: none; border-radius: 4px; padding: 4px 8px; font-size: 11px; margin: 1px; }
QPushButton#MiniAddButton:hover { background: #115e59; }
QPushButton#MiniDelButton { background: #991b1b; color: #e2e8f0; border: none; border-radius: 4px; padding: 4px 8px; font-size: 11px; margin: 1px; }
QPushButton#MiniDelButton:hover { background: #7f1d1d; }

/* =======================================================
   PANELES, CARDS y TABLAS (Frames y GroupBox)
   ======================================================= */
QFrame#Card, QFrame#SidePanel { background: #0b1220; border: 1px solid #1f2937; border-radius: 16px; }
QFrame#FactorCard { background: #1e293b; border: 1px solid #334155; border-radius: 8px; }
QFrame#FactorCard:hover { background: #334155; }
QFrame#MatrixGridContainer { background: #111827; border: 1px solid #334155; border-radius: 16px; padding: 10px; }
QWidget#DockContainer { background: #0b1220; }
QWidget#MatrixCell { background: #1e293b; border: 1px solid #334155; border-radius: 8px; }

QGroupBox { background: #0f172a; border: 1px solid #1e293b; border-radius: 10px; margin-top: 20px; padding: 10px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; padding: 0px 8px; left: 10px; background-color: #0f172a; color: #94a3b8; font-size: 11px; font-weight: 600; border-radius: 4px; }

QLabel#MatrixHeader, QFrame#MatrixCornerSpacer { background-color: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 8px; padding: 5px; font-weight: 600; font-size: 13px; }

/* =======================================================
   MISC (Menús, Scroll, Checkbox, Dialogs)
   ======================================================= */
QMenuBar { background-color: #0f172a; color: #e2e8f0; border-bottom: 1px solid #334155; }
QMenuBar::item:selected { background-color: #1e293b; }
QMenu { background-color: #1e293b; color: #e2e8f0; border: 1px solid #334155; }
QMenu::item:selected { background-color: #2563eb; color: white; }

QToolBar { background: #0f172a; border-bottom: 1px solid #334155; spacing: 4px; }
QToolButton { border-radius: 6px; color: #e2e8f0; }
QToolButton:hover { background: #1e293b; }
QToolButton:checked { background: #2563eb; color: white; }

QStatusBar { background: #0f172a; border-top: 1px solid #334155; color: #94a3b8; }
QDockWidget { color: #e2e8f0; font-weight: 600; }
QDockWidget::title { background: #1e293b; padding: 6px; border-bottom: 1px solid #334155; }

QCheckBox { color: #e2e8f0; spacing: 5px; }
QCheckBox::indicator { width: 16px; height: 16px; background: #111827; border: 1px solid #334155; border-radius: 3px; }
QCheckBox::indicator:checked { background: #2563eb; }
QCheckBox#TendenciaManual { font-weight: bold; color: #93c5fd; }

QScrollBar:vertical { background: #0f172a; width: 8px; margin: 0; border-radius: 4px; border: none; }
QScrollBar::handle:vertical { background: #475569; min-height: 20px; border-radius: 4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }

QToolTip { background: #111827; color: #e5e7eb; border: 1px solid #374151; }
QSplitter::handle:horizontal { background: #1e293b; width: 5px; margin: 2px 0; border-left: 1px solid #334155; border-right: 1px solid #334155; }

QMessageBox { background-color: #0f172a; }
QMessageBox QLabel { color: #e2e8f0; font-size: 14px; }
QMessageBox QPushButton { background-color: #2563eb; color: white; border: 1px solid #1d4ed8; border-radius: 8px; padding: 6px 14px; font-weight: 600; min-width: 60px; }
QMessageBox QPushButton:hover { background-color: #1d4ed8; }

QFrame#SepTendencia { background-color: #334155; margin-top: 10px; margin-bottom: 10px; }

/* Para los elementos compactos dentro de la Matriz */
QWidget#ConditionRow QComboBox { background: #0f172a; border: 1px solid #475569; padding: 2px 4px; font-size: 12px; min-height: 20px; }
QWidget#MatrixCell QLabel { font-size: 10px; color: #94a3b8; }
QWidget#MatrixCell QComboBox { font-size: 10px; padding: 1px; }

/* =======================================================
   MATRIZ DE REGLAS - LEGIBILIDAD Y ACCESIBILIDAD
   ======================================================= */
QFrame#MatrixGuide {
    background: #0b1728;
    border: 1px solid #334b67;
    border-radius: 10px;
}
QLabel#MatrixGuideTitle {
    color: #dbeafe;
    font-size: 13px;
    font-weight: 700;
}
QLabel#MatrixGuideHelp {
    color: #cbd5e1;
    font-size: 11px;
}
QLabel#MatrixCoverageStatus {
    color: #93c5fd;
    font-size: 11px;
    font-weight: 600;
}
QLabel#MatrixHeader[axis="column"] {
    background: #22364e;
    color: #f1f5f9;
    border: 1px solid #526b86;
    border-radius: 8px;
    padding: 9px 8px;
    font-size: 13px;
    font-weight: 700;
}
QLabel#MatrixHeader[axis="row"] {
    background: #203449;
    color: #e2e8f0;
    border: 1px solid #526b86;
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 13px;
    font-weight: 700;
}
/* El encabezado activo identifica el origen o destino de la relación editada. */
QLabel#MatrixHeader[active="true"] {
    background: #31577b;
    color: #ffffff;
    border: 2px solid #60a5fa;
}
QWidget#MatrixCell {
    background: #17263a;
    border: 1px solid #52647d;
    border-radius: 8px;
}
QWidget#MatrixCell[editing="true"] {
    border: 2px solid #60a5fa;
    background: #1e3a5f;
}
/* Sombreado tenue de los ejes que cruzan la celda activa. */
QWidget#MatrixCell[rowActive="true"] {
    background: #1a2b40;
    border-color: #647c98;
}
QWidget#MatrixCell[columnActive="true"] {
    background: #1a2b40;
    border-color: #647c98;
}
QWidget#MatrixCell[rowActive="true"][columnActive="true"] {
    background: #203b59;
    border-color: #7aa2d6;
}
QWidget#MatrixCell[activeCell="true"] {
    background: #1e3a5f;
    border: 2px solid #60a5fa;
}
QLabel#MatrixControlLabel {
    color: #dbe5f1;
    font-size: 13px;
    font-weight: 700;
}
QWidget#MatrixCell QComboBox {
    background: #0d1726;
    color: #f1f5f9;
    border: 1px solid #60758f;
    border-radius: 5px;
    padding: 3px 6px;
    font-size: 12px;
    min-height: 24px;
}
QWidget#MatrixCell QComboBox:focus {
    border: 2px solid #60a5fa;
}
QWidget#MatrixCell QWidget#ConditionRow QComboBox {
    font-size: 12px;
    padding: 1px 4px;
    min-height: 20px;
}
QWidget#MatrixCell QComboBox#ConnectorCombo {
    color: #fbbf24;
    font-size: 12px;
    font-weight: 700;
    padding: 1px 4px;
    min-height: 20px;
}
QWidget#MatrixCell QLabel#SiLabel {
    color: #cbd5e1;
    font-size: 13px;
    font-weight: 600;
}
/* Selector explícito: prevalece sobre la regla compacta genérica de QLabel. */
QWidget#MatrixCell QLabel#MatrixControlLabel {
    color: #e2e8f0;
    font-size: 14px;
    font-weight: 700;
}
QLabel#MatrixEmptyState {
    color: #a8b8ca;
    font-size: 11px;
    font-style: italic;
    padding: 7px;
}
QPushButton#MatrixAddButton {
    background: #0f766e;
    color: #f0fdfa;
    border: 1px solid #0f9b8e;
    border-radius: 5px;
    padding: 4px 7px;
    font-size: 11px;
    min-height: 25px;
}
QPushButton#MatrixAddButton:hover { background: #0d9488; border-color: #5eead4; }
QPushButton#MatrixRemoveButton {
    background: #7f1d1d;
    color: #fee2e2;
    border: 1px solid #b45353;
    border-radius: 5px;
    padding: 4px 7px;
    font-size: 11px;
    min-height: 25px;
}
QPushButton#MatrixRemoveButton:hover { background: #991b1b; border-color: #f87171; }
QToolButton#MatrixExpandButton {
    background: #263b55;
    color: #dbeafe;
    border: 1px solid #6884a5;
    border-radius: 5px;
    font-size: 16px;
    font-weight: 700;
}
QToolButton#MatrixExpandButton:hover {
    background: #1d4ed8;
    color: #ffffff;
    border-color: #93c5fd;
}
QToolButton#MatrixExpandButton:focus,
QPushButton#MatrixAddButton:focus,
QPushButton#MatrixRemoveButton:focus {
    border: 2px solid #bfdbfe;
}
QLabel#MatrixEditorTitle {
    color: #f1f5f9;
    font-size: 18px;
    font-weight: 700;
}
QLabel#MatrixEditorHelp {
    color: #cbd5e1;
    font-size: 12px;
}
QWidget#MatrixCellEditorDialog { background: #0f172a; }

/* =======================================================
   VISTAS DE LISTAS Y ÁRBOLES (QTreeView, QListView, QHeaderView)
   ======================================================= */
QTreeView, QListView {
    background-color: #111827;
    color: #e5e7eb;
    border: 1px solid #334155;
}
QTreeView::item, QListView::item {
    color: #e5e7eb;
    background-color: transparent;
}
QTreeView::item:hover, QListView::item:hover {
    background-color: #1e293b;
}
QTreeView::item:selected, QListView::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}
QHeaderView::section {
    background-color: #1e293b;
    color: #e2e8f0;
    border: 1px solid #334155;
    padding: 4px;
}
QWidget#SectionHeader {
    background: #111827;
    border: 1px solid #334155;
    border-radius: 8px;
}

QWidget#SectionHeader:hover {
    border-color: #475569;
    background: #1e293b;
}

QToolButton#SectionToggle {
    background: transparent;
    color: #e2e8f0;
    border: none;
    font-weight: 600;
    text-align: left;
    padding: 0px;
}

QToolButton#SectionToggle:hover {
    background: transparent;
}

QToolButton#InfoButton {
    background: transparent;
    color: #93c5fd;
    border: none;
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}

QToolButton#InfoButton:hover {
    color: #ffffff;
}
"""

# Inicio CAD: selectores exclusivos de LoginFrame. Las demás ventanas siguen
# usando exactamente la hoja global anterior y las mismas variables de gráficos.
GLOBAL_STYLESHEET += """
QWidget#LoginFrame { background-color: #0f172a; }
QWidget#LoginFrame QLabel { background: transparent; font-family: "Segoe UI"; }
QWidget#LoginFrame QFrame#HomeHeader {
    background-color: #0b1220; border: none; border-bottom: 1px solid #334155;
}
QWidget#LoginFrame QLabel#HomeBrand {
    color: #e2e8f0; font-size: 20px; font-weight: 600; letter-spacing: 2px;
}
QWidget#LoginFrame QLabel#HomeHeaderSeparator { color: #475569; font-size: 22px; }
QWidget#LoginFrame QLabel#HomeHeaderSubtitle { color: #94a3b8; font-size: 13px; }
QWidget#LoginFrame QLabel#HomeEyebrow {
    color: #94a3b8; font-size: 10px; font-weight: 500; letter-spacing: 1.4px;
}
QWidget#LoginFrame QScrollArea#HomeSidebar {
    background-color: #0f172a; border: none;
}
QWidget#LoginFrame QFrame#HomeActionsPanel { background-color: #0f172a; border: none; }
QWidget#LoginFrame QLabel#HomeTitle {
    color: #f1f5f9; font-size: 30px; font-weight: 700;
}
QWidget#LoginFrame QLabel#HomeIntro {
    color: #94a3b8; font-size: 12px; font-weight: 400;
}
QWidget#LoginFrame QPushButton#HomeAction {
    background-color: #1e293b; border: 1px solid #475569;
    border-radius: 5px; padding: 0px;
}
QWidget#LoginFrame QPushButton#HomeAction:hover { background-color: #27364a; border-color: #60a5fa; }
QWidget#LoginFrame QPushButton#HomeAction:pressed { background-color: #111827; border-color: #93c5fd; }
QWidget#LoginFrame QPushButton#HomeAction:focus { border: 2px solid #93c5fd; }
QWidget#LoginFrame QPushButton#HomeAction[primary="true"] { background-color: #2563eb; border-color: #3b82f6; }
QWidget#LoginFrame QPushButton#HomeAction[primary="true"]:hover { background-color: #1d4ed8; border-color: #60a5fa; }
QWidget#LoginFrame QPushButton#HomeAction[primary="true"]:pressed { background-color: #1e40af; }
QWidget#LoginFrame QPushButton#HomeAction[primary="true"]:focus { border: 2px solid #bfdbfe; }
QWidget#LoginFrame QPushButton#HomeAction:disabled {
    background-color: #152032; border: 1px solid #334155;
}
QWidget#LoginFrame QLabel#HomeActionTitle {
    color: #e2e8f0; font-size: 15px; font-weight: 600;
}
QWidget#LoginFrame QLabel#HomeActionDescription {
    color: #94a3b8; font-size: 12px; font-weight: 400;
}
QWidget#LoginFrame QPushButton[primary="true"] QLabel#HomeActionTitle { color: #ffffff; }
QWidget#LoginFrame QPushButton[primary="true"] QLabel#HomeActionDescription { color: #dbeafe; }
QWidget#LoginFrame QLabel#HomeActionTitle:disabled { color: #94a3b8; }
QWidget#LoginFrame QLabel#HomeActionDescription:disabled { color: #94a3b8; }
QWidget#LoginFrame QFrame#HomeStatePanel {
    background: transparent; border: none; border-top: 1px solid #334155;
}
QWidget#LoginFrame QLabel#HomeStateTitle { color: #e2e8f0; font-size: 12px; font-weight: 600; }
QWidget#LoginFrame QLabel#HomeStateHelp { color: #94a3b8; font-size: 11px; }
QWidget#LoginFrame QLabel#HomeCanvasTitle {
    color: #e2e8f0; font-size: 11px; font-weight: 500; letter-spacing: 2.5px;
}
QWidget#LoginFrame QLabel#HomeCanvasSubtitle { color: #94a3b8; font-size: 12px; }
QWidget#LoginFrame QLabel#HomeCanvasCaption { color: #94a3b8; font-size: 10px; }
QWidget#LoginFrame QFrame#HomeFooter {
    background-color: #0b1220; border: none; border-top: 1px solid #334155;
}
QWidget#LoginFrame QLabel#HomeFooterLabel { color: #94a3b8; font-size: 10px; }
QWidget#LoginFrame QLabel#HomeFooterSeparator { color: #475569; font-size: 10px; }
QWidget#LoginFrame QLabel#HomeLicenseLabel { color: #cbd5e1; font-size: 10px; }
QWidget#LoginFrame QLabel#HomeStatusDot { color: #3b82f6; font-size: 12px; }


/* =======================================================
   CAPAS - CONTROL COMPACTO TIPO CAD
   ======================================================= */
QToolButton#LayersButton {
    background: #111827;
    color: #e2e8f0;
    border: 1px solid #334155;
    border-radius: 4px;
    padding: 4px 8px;
    font-weight: 600;
}
QToolButton#LayersButton:hover {
    background: #1e293b;
    border-color: #475569;
}
QToolButton#LayersQuickToggle {
    background: #111827;
    color: #93c5fd;
    border: 1px solid #334155;
    border-radius: 4px;
    padding: 3px;
    font-weight: 700;
}
QToolButton#LayersQuickToggle:hover {
    background: #1e293b;
    border-color: #475569;
    color: #dbeafe;
}
QWidget#LayersPopupPanel {
    background: #1e293b;
}
QWidget#LayerRow {
    background: #111827;
    border: 1px solid #334155;
    border-radius: 4px;
}
QWidget#LayerRow:hover {
    background: #172033;
    border-color: #475569;
}
"""
