import sys
from PyQt5.QtCore import QTimer
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QDoubleValidator, QFont, QStandardItemModel, QStandardItem
from PyQt5.QtWidgets import (
    QApplication, QDialog, QWidget, QLabel, QComboBox, QLineEdit, QDoubleSpinBox,
    QPushButton, QFormLayout, QVBoxLayout, QHBoxLayout, QFrame, QMessageBox, QSpacerItem,
    QSizePolicy, QScrollArea
)

# Importá tu clase de validación (como en tu Tkinter)
try:
    from .validacion import Validacion
except Exception:
    Validacion = None  # si no está disponible, aviso al usuario al guardar


class Card(QFrame):
    """Una 'tarjeta' con sombra suave y bordes redondeados para dar estética moderna."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setFrameShape(QFrame.NoFrame)

class SelectAllDoubleSpinBox(QDoubleSpinBox):
    """QDoubleSpinBox que selecciona todo el texto al enfocarse o al hacer clic."""
    def focusInEvent(self, e):
        super().focusInEvent(e)
        # Esperamos a que Qt termine de setear el foco y luego seleccionamos
        QTimer.singleShot(0, self._select_all)

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        # Si el usuario hace clic, aseguramos seleccionar todo
        QTimer.singleShot(0, self._select_all)

    def _select_all(self):
        le = self.lineEdit()
        if le:
            le.selectAll()


class FactorDialog(QDialog):
    def __init__(self, on_save_callback=None, parent=None):
        super().__init__(parent)
        self.on_save_callback = on_save_callback
        #self._saved = False  # bloquear cierre hasta guardar (mismo comportamiento que tu Tk)

        # --- Ventana ---
        self.setWindowTitle("Ingreso de datos de interface")
        self.setWindowFlag(Qt.WindowCloseButtonHint, True)  # mostramos la X, pero la bloqueamos en closeEvent
        self.resize(500, 700) 
        self.setMinimumWidth(450)
        self.setWindowIcon(QIcon())  # podés poner tu ícono aquí
        
        card = Card(self)
        
        scroll = QScrollArea()
        scroll.setWidget(card)
        scroll.setWidgetResizable(True)
        
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical {
                background: #0f172a;
                width: 8px;
                margin: 0;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: #334155;
                min-height: 20px;
                border-radius: 4px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)

        # --- Estilos (QSS) ---
        self.setStyleSheet("""
            QDialog {
                background: #0f172a;            /* slate-900 */
            }
            QLabel#Title {
                color: #e2e8f0;                /* slate-200 */
                font-size: 20px;
                font-weight: 700;
                letter-spacing: 0.3px;
            }
            QLabel#Subtitle {
                color: #94a3b8;                /* slate-400 */
                font-size: 12.5px;
            }
            QLabel {
                color: #e2e8f0;                /* slate-200 */
                font-size: 14px;
            }
            QLineEdit, QComboBox, QDoubleSpinBox {
                background: #111827;            /* gray-900 */
                color: #e5e7eb;                /* gray-200 */
                border: 1px solid #334155;      /* slate-700 */
                border-radius: 10px;
                padding: 6px 8px;
            }
            QComboBox::drop-down {
                border: 0px;
            }
            QPushButton {
                border-radius: 10px;
                padding: 8px 14px;
                font-weight: 600;
            }
            QPushButton#Primary {
                background: #2563eb;            /* blue-600 */
                color: white;
                border: 1px solid #1d4ed8;      /* blue-700 */
            }
            QPushButton#Primary:hover {
                background: #1d4ed8;
            }
            QPushButton#Ghost {
                background: transparent;
                color: #93c5fd;                /* blue-300 */
                border: 1px dashed #334155;
            }
            QFrame#Card {
                background: #0b1220;            /* oscurecido */
                border: 1px solid #1f2937;      /* gray-800 */
                border-radius: 16px;
            }
            QToolTip {
                background: #111827;
                color: #e5e7eb;
                border: 1px solid #374151;
            }
            /* Opcional: estética de encabezados deshabilitados dentro del popup del combo */
            QComboBox QAbstractItemView::item:disabled {
                color: #93a3b8;
                background: #0b1220;
            }
        """)

        # --- Header ---
        header = QVBoxLayout()
        title = QLabel("Ingreso de datos de interface")
        title.setObjectName("Title")
        subtitle = QLabel("Completá el formulario y guardá el factor (Ctrl+S). No se puede cerrar sin guardar.")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        header.addWidget(title)
        header.addWidget(subtitle)

        # --- Card con formulario ---
        card = Card(self)
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 18, 18, 18)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setFormAlignment(Qt.AlignTop)
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(16)

        # Campos
        self.tipo_factor = QComboBox()
        self.tipo_factor.addItems(["Fisicos", "Sociales", "Simbolicos", "Compuestos"])
        self.tipo_factor.setCurrentText("Fisicos") # <-- CORREGIDO (era "Fisico")
        self.tipo_factor.setToolTip("Seleccioná el tipo general del factor")

        # --------- Componente (con encabezados no seleccionables) ----------
        self.componente = QComboBox()
        self.componente.setToolTip("Elegí el componente (1 a 32)")

        model = QStandardItemModel(self.componente)
        self.componente.setModel(model)


        # --- Cargar datos dinámicamente ---
        # Conectar la señal para que se actualice cuando el usuario cambia el "Tipo de factor"
        self.tipo_factor.currentTextChanged.connect(self._actualizar_componentes)
        
        # Cargar los datos iniciales basados en la selección por defecto ("Fisicos")
        self._actualizar_componentes(self.tipo_factor.currentText())


        # --- El resto de los campos ---
        self.nombre_factor = QLineEdit()
        self.nombre_factor.setPlaceholderText("Ej: Equipamiento barrial")
        self.nombre_factor.setToolTip("Nombre descriptivo del factor")

        # Rango recomendado (ajustable fácilmente)
        rng_min, rng_max, step = 0.0, 7.00, 0.1

        def mk_spin(tooltip):
            w = SelectAllDoubleSpinBox()  # <-- en vez de QDoubleSpinBox()
            w.setRange(rng_min, rng_max)
            w.setSingleStep(step)
            w.setDecimals(2)
            w.setToolTip(tooltip)
            w.setButtonSymbols(QDoubleSpinBox.NoButtons)
            w.setAlignment(Qt.AlignRight)
            w.setFocusPolicy(Qt.StrongFocus)  # Tab o clic dan foco y seleccionan 0.00
            # (opcional) para evitar cambios mientras tipeás, si quieres:
            # w.setKeyboardTracking(False)
            return w


        self.diversidad          = mk_spin("Diversidad (0–7)")
        self.masa_critica        = mk_spin("Masa crítica (0–7)")
        self.orden               = mk_spin("Orden (0–7)")
        self.entropia            = mk_spin("Entropía (0–7)")    
        self.calidad             = mk_spin("Calidad (0–7)")
        self.coef_crecimiento    = mk_spin("Coeficiente de crecimiento (0–7)")
        self.coef_mantenimiento  = mk_spin("Coeficiente de mantenimiento (0–7)")

        self.tipo_rol = QComboBox()
        self.tipo_rol.addItems(["Gestor", "Transmisor", "Productor"])
        self.tipo_rol.setCurrentText("Gestor")
        self.tipo_rol.setToolTip("Rol principal del factor")

        self.tipo_permeabilidad = QComboBox()
        self.tipo_permeabilidad.addItems(["Cerrado", "Abierto"])
        self.tipo_permeabilidad.setCurrentText("Cerrado")
        self.tipo_permeabilidad.setToolTip("Condición de permeabilidad")
        
        self.valoracion_social = QComboBox()
        self.valoracion_social.addItems(["Baja", "Media", "Alta"])
        self.valoracion_social.setCurrentText("Media")
        self.valoracion_social.setToolTip("Valoración social del factor")

        # Agregar al form
        form.addRow("Tipo de factor:", self.tipo_factor)
        form.addRow("Componente del factor:", self.componente)
        form.addRow("Nombre del factor:", self.nombre_factor)
        form.addRow("Diversidad:", self.diversidad)
        form.addRow("Masa Crítica:", self.masa_critica)
        form.addRow("Orden:", self.orden)
        form.addRow("Entropía:", self.entropia)
        form.addRow("Calidad:", self.calidad)
        form.addRow("Coef. de Crecimiento:", self.coef_crecimiento)
        form.addRow("Coef. de Mantenimiento:", self.coef_mantenimiento)
        form.addRow("Tipo de Rol:", self.tipo_rol)
        form.addRow("Tipo de Permeabilidad:", self.tipo_permeabilidad)
        form.addRow("Valoración Social:", self.valoracion_social)

        card_layout.addLayout(form)

        # --- Botonera ---
        buttons = QHBoxLayout()
        buttons.addSpacerItem(QSpacerItem(10, 10, QSizePolicy.Expanding, QSizePolicy.Minimum))

        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.setObjectName("Ghost")
        self.btn_cancel.setToolTip("No se permite cerrar sin guardar (igual te aviso).")
        self.btn_cancel.clicked.connect(self._on_cancel_clicked)

        self.btn_save = QPushButton("Guardar Factor")
        self.btn_save.setObjectName("Primary")
        self.btn_save.clicked.connect(self.guardar_factor)
        self.btn_save.setAutoDefault(True)
        self.btn_save.setDefault(True)

        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_save)

        # --- Layout raíz ---
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)
        root.addLayout(header)
        root.addWidget(card)
        root.addLayout(buttons)

        # Atajo: Ctrl+S
        self.shortcut_save = self.btn_save.shortcut()
        self.btn_save.setShortcut("Ctrl+S")

    # Bloquear cierre como en tu Tkinter
    def closeEvent(self, event):
        if not self._saved:
            # ANTES: QMessageBox.information(self, "Información", ...)
            self._show_styled_message_box(
                "Información",
                "No puedes cerrar esta ventana hasta guardar el factor."
            )
            event.ignore()
        else:
            super().closeEvent(event)

    def _on_cancel_clicked(self):
        # ANTES: QMessageBox.information(self, "Información", ...)
        self._show_styled_message_box(
            "Información",
            "Esta ventana no permite salir sin guardar. Completá y presioná «Guardar Factor»."
        )

    def _show_styled_message_box(self, title: str, text: str, icon: QMessageBox.Icon = QMessageBox.Information):
        """Muestra un QMessageBox con el estilo oscuro de la UI."""
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)

        # 1. Importar QStyleFactory (necesario para Fusion)
        from PyQt5.QtWidgets import QStyleFactory
        
        # 2. Aplicar el estilo de Fusion (esencial para que QSS funcione bien)
        msg.setStyle(QStyleFactory.create("Fusion"))

        # 3. Aplicar QSS al fondo del diálogo y al texto
        msg.setStyleSheet("""
            QMessageBox {
                background-color: #0f172a; /* slate-900 */
            }
            QLabel {
                color: #e2e8f0;            /* slate-200 */
                font-size: 14px;
            }
        """)

        # 4. Estilizar el botón "OK" (o el botón por defecto para el ícono)
        # Usamos Ok como default para .Information, .Warning, .Critical
        ok_btn = msg.addButton(QMessageBox.Ok)
        ok_btn.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;  /* blue-600 */
                color: white;
                border: 1px solid #1d4ed8;
                border-radius: 10px;
                padding: 8px 14px;
                font-weight: 600;
                min-width: 60px; /* Ancho mínimo */
            }
            QPushButton:hover  { background-color: #1d4ed8; }
            QPushButton:pressed{ background-color: #2563eb; }
        """)

        msg.exec_()


    def _first_selectable_row(self, m: QStandardItemModel) -> int:
        """Busca la primera fila habilitada/seleccionable en un modelo."""
        for r in range(m.rowCount()):
            it = m.item(r)
            if it and (it.flags() & Qt.ItemIsEnabled) and (it.flags() & Qt.ItemIsSelectable):
                return r
        return -1

    def _actualizar_componentes(self, tipo_seleccionado: str):
        """
        Limpia y rellena el QComboBox 'componente' basado en el 'tipo_factor' seleccionado.
        """
        model = self.componente.model()
        model.clear()

        # --- Helpers para agregar ítems ---
        def add_header(texto: str):
            it = QStandardItem(texto)
            it.setFlags(Qt.NoItemFlags)  # No seleccionable ni habilitable
            f = QFont()
            f.setBold(True)  # Negrita para verse como título
            it.setFont(f)
            model.appendRow(it)

        def add_item(texto: str):
            it = QStandardItem(texto)
            it.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            model.appendRow(it)

        # --- Lógica de población ---
        if tipo_seleccionado == "Fisicos":
            add_header("Físicos")
            add_item("  1 - TRAZADO")
            add_item("  2 - PARCELARIO")
            add_item("  3 - DENSIDAD EDILICIA")
            add_item("  4 - TIPOLOGÍA EDILICIA")
            add_item("  5 - AREAS ESPECIALES")
            add_item("  6 - INFRAEST. URBANA PROD.")
            add_item("  7 - VERDE URBANO")
            add_item("  8 - CORREDORES VERDES")
            add_item("  9 - ESPACIOS VERDES")
            add_item("  10 - INFRAESTRUCTURA DE")
            add_item("  11 - SERVICIOS")
            add_item("  12 - ESPACIO PÚBLICO")
            add_item("  13 - MEDIO NATURAL")
            add_item("  14 - SERVICIOS URBANOS")
            add_item("  15 - FLUJO VEHICULAR")
            add_item("  16 - NORMATIVA")
            add_item("  17 - ARTE URBANO")

        elif tipo_seleccionado == "Sociales":
            add_header("Sociales")
            add_item("  18 - POBLACION/DENSIDAD")
            add_item("  19 - POBLACION/NSE")
            add_item("  20 - APOB/AMBIENTE SOCIAL")
            add_item("  21 - ACTIV. EN EL ESPACIO PUB.")
            add_item("  22 - EQUIPAMIENTO")
            add_item("  23 - COMERCIO")
            add_item("  24 - USO DEL SUELO")
            add_item("  25 - FLUJO PEATONAL")
            add_item("  26 - FLUJO PEATONAL ESTAC.")

        elif tipo_seleccionado == "Simbolicos":
            add_header("Simbólicos")
            add_item("  27 - SIMBOLISMO ESPACIO PÚB.")
            add_item("  28 - SIMBOLISMO ACTIVIDADES")
            add_item("  29 - SIMBOLISMO EDIFICIOS")

        elif tipo_seleccionado == "Compuestos":
            add_header("Compuestos")
            add_item("  30 - CONFORT AMBIENTAL")
            add_item("  31 - ACCESIBILIDAD")
            add_item("  32 - VALOR DEL SUELO")

        # Seleccionar por defecto el primer ítem real (no encabezado)
        idx = self._first_selectable_row(model)
        if idx >= 0:
            self.componente.setCurrentIndex(idx)


    def _collect_data(self):
        # recolectar datos en los mismos nombres que usás
        propiedades = {
            "tipo_factor": self.tipo_factor.currentText(),
            "componente": self.componente.currentText().strip(), # .strip() para sacar espacios
            "nombre_factor": self.nombre_factor.text().strip(),
            "diversidad": float(self.diversidad.value()),
            "masa_critica": float(self.masa_critica.value()),
            "orden": float(self.orden.value()),
            "entropía": float(self.entropia.value()),
            "calidad": float(self.calidad.value()),
            "coef_crecimiento": float(self.coef_crecimiento.value()),
            "coef_mantenimiento": float(self.coef_mantenimiento.value()),
            "tipo_permeabilidad": self.tipo_permeabilidad.currentText(),
            "tipo_rol": self.tipo_rol.currentText(),
            "valoracion_social": self.valoracion_social.currentText()
        }
        return propiedades

    def guardar_factor(self):
        try:
            props = self._collect_data()

            # Compatibilidad con tu Validacion: validar_campos(nombre, diversidad, masa, orden, entropía, calidad, coef_crec, coef_mant)
            if Validacion is None:
                proceed = QMessageBox.question(
                    self, "Validación no disponible",
                    "No se pudo importar Validacion. ¿Deseás guardar de todas formas?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No
                )
                if proceed != QMessageBox.Yes:
                    return
            else:
                v = Validacion()
                # 1. Llamamos a la validación
                validation_result = v.validar_campos(
                    str(props["nombre_factor"]),
                    str(props["diversidad"]),
                    str(props["masa_critica"]),
                    str(props["orden"]),
                    str(props["entropía"]),
                    str(props["calidad"]),
                    str(props["coef_crecimiento"]),
                    str(props["coef_mantenimiento"]),
                )
                
                # 2. Comprobamos el resultado. Si NO es True, es un string de error.
                if validation_result is not True:
                    # 3. Mostramos el error con NUESTRO estilo
                    self._show_styled_message_box(
                        "Error de Validación",
                        validation_result,  # <-- El mensaje de error de la clase Validacion
                        QMessageBox.Warning
                    )
                    return # Detenemos el guardado

            # ── Mensaje de éxito con botón OK bien visible ──
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Information)
            msg.setWindowTitle("Éxito")
            msg.setText("Factor guardado exitosamente.")

            ok_btn = msg.addButton("OK", QMessageBox.AcceptRole)

            # Estilo aplicado DIRECTO al botón (fiable en Windows)
            ok_btn.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;  /* blue-600 */
                color: white;
                border: 1px solid #1d4ed8;
                border-radius: 10px;
                padding: 8px 14px;
                font-weight: 600;
            }
            QPushButton:hover  { background-color: #1d4ed8; }
            QPushButton:pressed{ background-color: #2563eb; }
            """)
            

            # (Opcional) Fondo/texto del QMessageBox para que combine con tu UI
            msg.setStyleSheet("""
            QMessageBox { background-color: #0f172a; }
            QLabel { color: #e2e8f0; }
            """)

            # Usar estilo Fusion SOLO en este diálogo para evitar que el tema nativo pise el QSS
            from PyQt5.QtWidgets import QStyleFactory
            msg.setStyle(QStyleFactory.create("Fusion"))

            msg.exec_()

            self._saved = True
            if callable(self.on_save_callback):
                self.on_save_callback(props)
            self.accept()  # cierra el diálogo

        except Exception as e:
            # ANTES: QMessageBox.critical(self, "Error", f"Ocurrió un error al guardar:\n{e}")
            self._show_styled_message_box(
                "Error",
                f"Ocurrió un error al guardar:\n{e}",
                QMessageBox.Critical
            )

# Ejemplo de uso autónomo
def on_saved(propiedades: dict):
    # Acá recibís el diccionario final validado
    print("Callback on_save:", propiedades)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    dlg = FactorDialog(on_save_callback=on_saved)
    dlg.exec_()