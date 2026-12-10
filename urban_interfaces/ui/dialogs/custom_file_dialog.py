import os
import re
from PyQt5.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QLineEdit, QStyleFactory, QStyle
from PyQt5.QtCore import Qt, QSize

class CustomFileSelector(QDialog):
    def __init__(self, parent=None, title="Seleccionar Archivo", start_dir=".", file_filter=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(600, 450)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyle(QStyleFactory.create("Fusion"))
        
        # Resolve home symbol or relative path
        self.current_dir = os.path.abspath(os.path.expanduser(start_dir))
        if not os.path.exists(self.current_dir) or not os.path.isdir(self.current_dir):
            self.current_dir = os.getcwd()
            
        self.file_filter = file_filter # list of extensions: ['.json', '.png']
        self.selected_file_path = None
        
        self.setup_ui()
        self.refresh_list()
        
        self.setStyleSheet("""
            QDialog {
                background-color: #0f172a;
            }
            QLineEdit {
                background: #111827;
                color: #e5e7eb;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px;
                font-size: 13px;
            }
            QListWidget {
                background-color: #111827;
                color: #e5e7eb;
                border: 1px solid #334155;
                border-radius: 8px;
                font-size: 13px;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid #1e293b;
            }
            QListWidget::item:hover {
                background-color: #1e293b;
                border-radius: 4px;
            }
            QListWidget::item:selected {
                background-color: #2563eb;
                color: white;
                border-radius: 4px;
            }
            QPushButton {
                background-color: #334155;
                color: white;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 6px 14px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #475569;
            }
            QPushButton#btn_open {
                background-color: #2563eb;
                border: 1px solid #1d4ed8;
            }
            QPushButton#btn_open:hover {
                background-color: #1d4ed8;
            }
        """)

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)
        
        # Path and Up button row
        top_layout = QHBoxLayout()
        self.txt_path = QLineEdit(self.current_dir)
        self.txt_path.setReadOnly(True)
        
        self.btn_up = QPushButton("⬆ Subir")
        self.btn_up.setFixedWidth(90)
        self.btn_up.clicked.connect(self.go_up)
        
        top_layout.addWidget(self.txt_path)
        top_layout.addWidget(self.btn_up)
        layout.addLayout(top_layout)
        
        # File/Directory list
        self.list_widget = QListWidget()
        self.list_widget.setIconSize(QSize(20, 20))
        self.list_widget.itemDoubleClicked.connect(self.item_double_clicked)
        layout.addWidget(self.list_widget)
        
        # Bottom controls
        bottom_layout = QHBoxLayout()
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        
        self.btn_open = QPushButton("Seleccionar")
        self.btn_open.setObjectName("btn_open")
        self.btn_open.clicked.connect(self.accept_selection)
        
        bottom_layout.addStretch(1)
        bottom_layout.addWidget(self.btn_cancel)
        bottom_layout.addWidget(self.btn_open)
        layout.addLayout(bottom_layout)

    def refresh_list(self):
        self.list_widget.clear()
        self.txt_path.setText(self.current_dir)
        
        try:
            items = os.listdir(self.current_dir)
        except Exception as e:
            self.list_widget.addItem(f"[Error leyendo directorio: {e}]")
            return
            
        dirs = []
        files = []
        
        for item in sorted(items, key=str.lower):
            # Ignore hidden files/folders (starting with dot) except '.' or '..'
            if item.startswith('.') and item != '..':
                continue
                
            full_path = os.path.join(self.current_dir, item)
            if os.path.isdir(full_path):
                dirs.append(item)
            else:
                if self.file_filter:
                    lower_name = item.lower()
                    # Admitir extensiones compuestas como .uirun.json, además
                    # de extensiones simples (.json, .png, etc.).
                    if any(lower_name.endswith(ext.lower()) for ext in self.file_filter):
                        files.append(item)
                else:
                    files.append(item)
                    
        # Get standard Qt icons
        dir_icon = self.style().standardIcon(QStyle.SP_DirIcon)
        file_icon = self.style().standardIcon(QStyle.SP_FileIcon)
        up_icon = self.style().standardIcon(QStyle.SP_FileDialogToParent)

        # Add a special item to go up if not at root
        parent_dir = os.path.dirname(self.current_dir)
        if parent_dir != self.current_dir:
            up_item = QListWidgetItem(up_icon, ".. (Subir directorio)")
            up_item.setData(Qt.UserRole, "..")
            self.list_widget.addItem(up_item)
            
        for d in dirs:
            dir_item = QListWidgetItem(dir_icon, d)
            dir_item.setData(Qt.UserRole, d)
            self.list_widget.addItem(dir_item)
            
        for f in files:
            file_item = QListWidgetItem(file_icon, f)
            file_item.setData(Qt.UserRole, f)
            self.list_widget.addItem(file_item)

    def go_up(self):
        parent_dir = os.path.dirname(self.current_dir)
        if parent_dir != self.current_dir:
            self.current_dir = parent_dir
            self.refresh_list()

    def item_double_clicked(self, item):
        name = item.data(Qt.UserRole)
        if not name:
            return
        if name == "..":
            self.go_up()
            return
            
        full_path = os.path.abspath(os.path.join(self.current_dir, name))
        if os.path.isdir(full_path):
            self.current_dir = full_path
            self.refresh_list()
        else:
            self.selected_file_path = full_path
            self.accept()

    def accept_selection(self):
        current_item = self.list_widget.currentItem()
        if not current_item:
            return
        name = current_item.data(Qt.UserRole)
        if not name:
            return
        if name == "..":
            self.go_up()
            return
            
        full_path = os.path.abspath(os.path.join(self.current_dir, name))
        if os.path.isdir(full_path):
            self.current_dir = full_path
            self.refresh_list()
        else:
            self.selected_file_path = full_path
            self.accept()

    @staticmethod
    def _parse_filter(filter_str):
        if not filter_str:
            return None
        matches = re.findall(r'\((.*?)\)', filter_str)
        if not matches:
            return None
        extensions = []
        for m in matches:
            for ext in m.split():
                ext_clean = ext.replace('*', '').strip().lower()
                if ext_clean:
                    extensions.append(ext_clean)
        return extensions if extensions else None

    @staticmethod
    def getOpenFileName(parent=None, title="Seleccionar Archivo", start_dir=".", file_filter="", *args, **kwargs):
        if not start_dir:
            start_dir = "."
        parsed_filter = CustomFileSelector._parse_filter(file_filter)
        dialog = CustomFileSelector(parent, title, start_dir, parsed_filter)
        if dialog.exec_() == QDialog.Accepted:
            return dialog.selected_file_path, ""
        return "", ""
