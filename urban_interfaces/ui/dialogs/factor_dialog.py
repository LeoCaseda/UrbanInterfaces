import sys
from PyQt5.QtCore import QTimer
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QFont, QStandardItemModel, QStandardItem, QMouseEvent
from PyQt5.QtWidgets import (
    QApplication, QDialog, QLabel, QComboBox, QLineEdit, QDoubleSpinBox,
    QPushButton, QFormLayout, QVBoxLayout, QHBoxLayout, QFrame, QMessageBox, QSpacerItem,
    QSizePolicy, QScrollArea, QCheckBox, QSlider, QStyleOptionSlider, QStyle, QWidget
)

# Dependencias internas de la estructura H2 organizada.
# factor_dialog.py vive en urban_interfaces/ui/dialogs/, mientras que
# Validacion y el catálogo fijo pertenecen a urban_interfaces/utils/.
from ...utils.validacion import Validacion
from ...utils.component_catalog import (
    get_default_factors_strings,
    get_default_factors_dict,
)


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

class ClickableSlider(QSlider):
    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            opt = QStyleOptionSlider()
            self.initStyleOption(opt)
            sr = self.style().subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderGroove, self)
            
            # Calcular posición relativa del clic
            val_pixel = event.pos().x() - sr.x()
            max_pixel = sr.width()
            
            if max_pixel > 0:
                # Convertir pixel a valor del rango
                new_val = self.minimum() + ((self.maximum() - self.minimum()) * val_pixel) / max_pixel
                
                # Lógica para "saltar" al valor más cercano (-1, 0, 1)
                # Esto hace que si clickeas cerca del medio, vaya al 0 exacto.
                if new_val < -0.33:
                    final_val = -1
                elif new_val > 0.33:
                    final_val = 1
                else:
                    final_val = 0
                    
                self.setValue(final_val)
                event.accept()
        super().mousePressEvent(event)
        
        
class FactorDialog(QDialog):
    def __init__(self, on_save_callback=None, parent=None, allowed_factors=None, categories_map=None, initial_data=None, edit_mode=False):
        super().__init__(parent)
        self.on_save_callback = on_save_callback
        self._saved = False  # bandera de guardado
        self.initial_data = dict(initial_data or {})
        self.edit_mode = bool(edit_mode)

        # Control de cambios sin guardar.
        self._loading_data = False
        self._initial_snapshot = None
        self._dirty = False

        self.allowed_factors_strings = allowed_factors if allowed_factors else []
        self.categories_map = categories_map if categories_map else {}
        
        if not self.allowed_factors_strings:
            # Si DrawingView no entrega un catálogo explícito, usar el catálogo
            # fijo centralizado de 32 componentes. No se importan módulos legacy
            # de la antigua carpeta ``data``.
            self.allowed_factors_strings = get_default_factors_strings()
            self.categories_map = get_default_factors_dict()
        # --- Ventana ---
        self.setWindowTitle("Editar datos del factor" if self.edit_mode else "Ingreso de datos de interface")
        self.setWindowFlag(Qt.WindowCloseButtonHint, True)  # mostramos la X, pero la bloqueamos en closeEvent
        # UI-FIX-01: altura adaptable a pantalla; los botones quedan fijos.
        pantalla = QApplication.primaryScreen()
        alto_disponible = pantalla.availableGeometry().height() if pantalla else 850
        alto_dialogo = min(700, max(420, int(alto_disponible * 0.78)))
        self.resize(510, alto_dialogo)
        self.setMinimumWidth(450)
        self.setWindowIcon(QIcon())  # podés poner tu ícono aquí
        
        card = Card(self)

        # --- Header ---
        header = QVBoxLayout()

        title = QLabel(
            "Editar datos del factor"
            if self.edit_mode
            else "Ingreso de datos de interface"
        )
        title.setObjectName("Title")

        subtitle = QLabel(
            "Modificá los datos del factor seleccionado. Los cambios se aplican al guardar."
            if self.edit_mode
            else "Completá el formulario y guardá el factor. Si cancelás, se descartará la figura actual."
        )
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)

        header.addWidget(title)
        header.addWidget(subtitle)

        # Identificador visible del factor en modo edición.
        self.lbl_factor_id = QLabel("ID del factor: —")
        self.lbl_factor_id.setObjectName("Subtitle")
        self.lbl_factor_id.setVisible(self.edit_mode)
        header.addWidget(self.lbl_factor_id)

        # --- Card con formulario ---
        card = Card(self)
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setFormAlignment(Qt.AlignTop)
        form.setVerticalSpacing(8)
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

        # Dominios definidos por la especificación técnica del motor v1.1.
        # Propiedades del modelo: 1.0 .. 7.0.
        # Coeficientes relativos: 0.0 .. 2.0, con 1.0 como valor neutro.
        step = 0.1

        def mk_spin(tooltip, min_value, max_value, default_value):
            w = SelectAllDoubleSpinBox()
            w.setRange(float(min_value), float(max_value))
            w.setSingleStep(step)
            w.setDecimals(2)
            w.setValue(float(default_value))
            w.setToolTip(tooltip)
            w.setButtonSymbols(QDoubleSpinBox.NoButtons)
            w.setAlignment(Qt.AlignRight)
            w.setFocusPolicy(Qt.StrongFocus)
            return w


        self.masa_critica = mk_spin("Masa crítica (1–7)", 1.0, 7.0, 1.0)
        self.diversidad = mk_spin("Diversidad (1–7)", 1.0, 7.0, 1.0)
        self.orden = mk_spin("Orden (1–7)", 1.0, 7.0, 1.0)
        self.entropia = mk_spin("Entropía (1–7)", 1.0, 7.0, 1.0)
        self.calidad = mk_spin("Calidad (1–7)", 1.0, 7.0, 1.0)

        self.coef_crecimiento = mk_spin(
            "Coeficiente relativo de crecimiento (0–2; 1 = neutro)",
            0.0, 2.0, 1.0
        )
        self.coef_mantenimiento = mk_spin(
            "Coeficiente relativo de mantenimiento (0–2; 1 = neutro)",
            0.0, 2.0, 1.0
        )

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
        # ------------------------------------------------------------
        # Formulario principal
        # ------------------------------------------------------------
        form.addRow("Tipo de factor:", self.tipo_factor)
        form.addRow("Componente del factor:", self.componente)
        form.addRow("Nombre del factor:", self.nombre_factor)

        form.addRow("Masa Crítica:", self.masa_critica)
        form.addRow("Diversidad:", self.diversidad)
        form.addRow("Orden:", self.orden)
        form.addRow("Entropía:", self.entropia)
        form.addRow("Calidad:", self.calidad)

        # NIA = promedio simple de las cinco propiedades principales.
        # Es un valor derivado: se muestra en tiempo real y no se edita ni
        # se persiste como una fuente de verdad independiente.
        self.nia_value = QLineEdit()
        self.nia_value.setReadOnly(True)
        self.nia_value.setObjectName("NIAField")
        self.nia_value.setAlignment(Qt.AlignCenter)
        self.nia_value.setToolTip(
            "Nivel de Inteligencia Ambiental (NIA): promedio de Masa Crítica, "
            "Diversidad, Orden, Entropía y Calidad."
        )
        form.addRow("NIA:", self.nia_value)

        for spin in (
            self.masa_critica,
            self.diversidad,
            self.orden,
            self.entropia,
            self.calidad,
        ):
            spin.valueChanged.connect(self._update_nia_preview)

        self._update_nia_preview()

        form.addRow("Coef. de Crecimiento:", self.coef_crecimiento)
        form.addRow("Coef. de Mantenimiento:", self.coef_mantenimiento)

        form.addRow("Tipo de Rol:", self.tipo_rol)
        form.addRow("Tipo de Permeabilidad:", self.tipo_permeabilidad)
        form.addRow("Valoración Social:", self.valoracion_social)

        card_layout.addLayout(form)

        # ------------------------------------------------------------
        # Separador visual simple para tendencias
        # ------------------------------------------------------------
        sep_tendencia = QFrame()
        sep_tendencia.setFrameShape(QFrame.HLine)
        sep_tendencia.setFrameShadow(QFrame.Sunken)
        sep_tendencia.setObjectName("SepTendencia")
        form.addRow(sep_tendencia)

        # 2. Checkbox maestro
        self.chk_tendencia_manual = QCheckBox("Elegir tendencia manualmente")
        self.chk_tendencia_manual.setToolTip("Si está desmarcado, se calcula automáticamente según los coeficientes.")
        self.chk_tendencia_manual.setObjectName("TendenciaManual")
        self.chk_tendencia_manual.toggled.connect(self._toggle_tendencia_mode)
        form.addRow(self.chk_tendencia_manual)

        # 3. Diccionario para guardar los sliders y poder leerlos luego
        self.sliders_tendencia = {}
        
        # Lista de propiedades que llevan tendencia
        # (Texto visible, Clave interna)
        props_tendencia = [
            ("Tend. Masa Crítica:", "masa_critica"),
            ("Tend. Diversidad:",   "diversidad"),
            ("Tend. Orden:",        "orden"),
            ("Tend. Entropía:",     "entropia"),
            ("Tend. Calidad:",      "calidad")
        ]
        
        self.labels_tendencia = {}

        for label_text, key in props_tendencia:
            row_widget = QWidget() if 'QWidget' in globals() else QFrame()
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(10) 
            
            # Etiquetas visuales de menos/más
            lbl_menos = QLabel("-")
            lbl_menos.setStyleSheet("color: #ef4444; font-weight: 900; font-size: 16px;") # Rojo
            
            lbl_mas = QLabel("+")
            lbl_mas.setStyleSheet("color: #22c55e; font-weight: 900; font-size: 16px;") # Verde

            # USAMOS LA NUEVA CLASE ClickableSlider
            slider = ClickableSlider(Qt.Horizontal)
            slider.setRange(-1, 1) # -1: baja, 0: igual, 1: sube
            slider.setValue(0)
            slider.setFixedWidth(80)
            slider.setEnabled(False) # Empieza bloqueado (automático)
            
            # Label Dinámico de Estado (Estable, Sube, Baja)
            lbl_estado = QLabel("Estable")
            lbl_estado.setFixedWidth(70)
            lbl_estado.setStyleSheet("color: #eab308; font-size: 11px; font-weight: bold;")
            lbl_estado.setAlignment(Qt.AlignCenter)

            # Guardar referencias
            self.sliders_tendencia[key] = slider
            self.labels_tendencia[key] = lbl_estado

            # Conectar cambio para actualizar texto y color
            # Usamos lambda para pasar el label específico de esta fila
            slider.valueChanged.connect(lambda val, l=lbl_estado: self._update_trend_label(val, l))

            # Layout: [ - ] [ Slider ] [ + ]  [ Texto Estado ]
            row_layout.addWidget(lbl_menos)
            row_layout.addWidget(slider)
            row_layout.addWidget(lbl_mas)
            row_layout.addWidget(lbl_estado)
            row_layout.addStretch()

            form.addRow(label_text, row_widget)

        # 4. Conectar los coeficientes para el cálculo automático
        self.coef_crecimiento.valueChanged.connect(self._actualizar_tendencias_auto)
        self.coef_mantenimiento.valueChanged.connect(self._actualizar_tendencias_auto)
        
        # Ejecutar lógica inicial
        self._actualizar_tendencias_auto()

        # --- Botonera ---
        buttons = QHBoxLayout()
        buttons.addSpacerItem(QSpacerItem(10, 10, QSizePolicy.Expanding, QSizePolicy.Minimum))

        self.btn_cancel = QPushButton("Cerrar" if self.edit_mode else "Cancelar")
        self.btn_cancel.setObjectName("Ghost")

        self.btn_cancel.setToolTip(
            "Cerrar el formulario de edición."
            if self.edit_mode
            else "Cancelar el ingreso de datos y descartar la figura actual."
        )

        self.btn_cancel.clicked.connect(self._on_cancel_clicked)

        self.btn_save = QPushButton("Guardar cambios" if self.edit_mode else "Guardar Factor")
        self.btn_save.setObjectName("Primary")
        self.btn_save.clicked.connect(self.guardar_factor)
        self.btn_save.setAutoDefault(True)
        self.btn_save.setDefault(True)

        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_save)

        # Scroll para que el formulario no quede apretado en pantallas chicas.
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        root.addLayout(header)
        # El contenido puede desplazarse, pero Guardar/Cancelar permanece visible.
        self.form_scroll = QScrollArea(self)
        self.form_scroll.setWidgetResizable(True)
        self.form_scroll.setFrameShape(QFrame.NoFrame)
        self.form_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.form_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.form_scroll.setWidget(card)
        root.addWidget(self.form_scroll, 1)
        root.addLayout(buttons)

        # Atajo: Ctrl+S
        self.shortcut_save = self.btn_save.shortcut()
        self.btn_save.setShortcut("Ctrl+S")

        self._connect_dirty_tracking()

        if self.initial_data:
            QTimer.singleShot(0, lambda: self.load_data(self.initial_data))
        else:
            QTimer.singleShot(0, self._finalize_initial_state)


    def _update_trend_label(self, val, label):
        """Actualiza el texto y color al mover el slider."""
        if val == -1:
            label.setText("Disminuye")
            label.setStyleSheet("color: #ef4444; font-size: 11px; font-weight: bold;") # Rojo
        elif val == 1:
            label.setText("Aumenta")
            label.setStyleSheet("color: #22c55e; font-size: 11px; font-weight: bold;") # Verde
        else:
            label.setText("Estable")
            label.setStyleSheet("color: #eab308; font-size: 11px; font-weight: bold;") # Amarillo
    
    def _current_snapshot(self) -> dict:
        """
        Devuelve una captura simple del estado actual del formulario.
        Se usa para detectar cambios sin guardar en modo edición.
        """
        try:
            return self._collect_data()
        except Exception:
            return {}


    def _finalize_initial_state(self):
        """
        Guarda el estado inicial del formulario.

        En modo edición, esto se hace después de cargar initial_data.
        """
        self._initial_snapshot = self._current_snapshot()
        self._dirty = False


    def _mark_dirty(self, *args):
        """
        Marca el formulario como modificado.
        """
        if self._loading_data:
            return

        if self._initial_snapshot is None:
            return

        current = self._current_snapshot()
        self._dirty = current != self._initial_snapshot


    def _has_unsaved_changes(self) -> bool:
        """
        Indica si hay cambios sin guardar.
        """
        if self._saved:
            return False

        if not self.edit_mode:
            return True

        if self._initial_snapshot is None:
            return False

        return self._current_snapshot() != self._initial_snapshot


    def _calculate_nia_value(self) -> float:
        """
        Calcula el Nivel de Inteligencia Ambiental del formulario.

        El modelo vigente define NIA como el promedio simple de las cinco
        propiedades principales: Masa Crítica, Diversidad, Orden, Entropía y
        Calidad. El resultado permanece en la escala 1..7.
        """
        values = (
            float(self.masa_critica.value()),
            float(self.diversidad.value()),
            float(self.orden.value()),
            float(self.entropia.value()),
            float(self.calidad.value()),
        )
        return sum(values) / len(values)


    def _update_nia_preview(self, *args):
        """Actualiza el NIA mostrado mientras el usuario modifica propiedades."""
        try:
            nia = self._calculate_nia_value()
            self.nia_value.setText(f"{nia:.2f}")
        except Exception:
            if hasattr(self, "nia_value"):
                self.nia_value.setText("—")


    def _connect_dirty_tracking(self):
        """
        Conecta los campos del formulario para detectar cambios.
        """
        widgets = [
            self.tipo_factor,
            self.componente,
            self.nombre_factor,
            self.masa_critica,
            self.diversidad,
            self.orden,
            self.entropia,
            self.calidad,
            self.coef_crecimiento,
            self.coef_mantenimiento,
            self.tipo_rol,
            self.tipo_permeabilidad,
            self.valoracion_social,
            self.chk_tendencia_manual,
        ]

        for w in widgets:
            try:
                if isinstance(w, QLineEdit):
                    w.textChanged.connect(self._mark_dirty)
                elif isinstance(w, QCheckBox):
                    w.toggled.connect(self._mark_dirty)
                elif isinstance(w, QComboBox):
                    w.currentTextChanged.connect(self._mark_dirty)
                elif isinstance(w, QDoubleSpinBox):
                    w.valueChanged.connect(self._mark_dirty)
            except Exception:
                pass

        for slider in getattr(self, "sliders_tendencia", {}).values():
            try:
                slider.valueChanged.connect(self._mark_dirty)
            except Exception:
                pass

    def closeEvent(self, event):
        """
        Controla el cierre del formulario.

        - En creación: si no guardó, pregunta si quiere descartar la figura.
        - En edición: permite cerrar, pero avisa si hay cambios sin guardar.
        """
        if self._saved:
            event.accept()
            return

        # ------------------------------------------------------------
        # Modo edición
        # ------------------------------------------------------------
        if self.edit_mode:
            if self._has_unsaved_changes():
                reply = QMessageBox.question(
                    self,
                    "Cambios sin guardar",
                    "Hay cambios sin guardar.\n\n¿Deseás cerrar sin guardar?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )

                if reply == QMessageBox.Yes:
                    self.reject()
                    event.accept()
                else:
                    event.ignore()

                return

            self.reject()
            event.accept()
            return

        # ------------------------------------------------------------
        # Modo creación
        # ------------------------------------------------------------
        reply = QMessageBox.question(
            self,
            "Descartar figura",
            "¿Deseás cancelar el ingreso de datos y descartar la figura actual?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.reject()
            event.accept()
        else:
            event.ignore()

    def _on_cancel_clicked(self):
        """
        Usa la misma lógica que cerrar con X.
        """
        self.close()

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

        # 4. Estilizar el botón "OK" (o el botón por defecto para el ícono)
        # Usamos Ok como default para .Information, .Warning, .Critical
        ok_btn = msg.addButton(QMessageBox.Ok)

        msg.exec_()


    def _first_selectable_row(self, m: QStandardItemModel) -> int:
        """Busca la primera fila habilitada/seleccionable en un modelo."""
        for r in range(m.rowCount()):
            it = m.item(r)
            if it and (it.flags() & Qt.ItemIsEnabled) and (it.flags() & Qt.ItemIsSelectable):
                return r
        return -1

    def _actualizar_componentes(self, tipo_seleccionado: str):
        model = self.componente.model()
        model.clear()

        # Helpers (Header / Item) igual que antes...
        def add_header(texto):
            from PyQt5.QtGui import QFont, QStandardItem
            it = QStandardItem(texto); it.setFlags(Qt.NoItemFlags)
            f = QFont(); f.setBold(True); it.setFont(f); model.appendRow(it)
        def add_item(texto):
            from PyQt5.QtGui import QStandardItem
            it = QStandardItem(texto); it.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            model.appendRow(it)

        # Mapeo de seguridad para tildes
        cat_map = { "Fisicos": "Fisicos", "Sociales": "Sociales", "Simbolicos": "Simbolicos", "Compuestos": "Compuestos" }
        target_cat = cat_map.get(tipo_seleccionado, tipo_seleccionado)

        items_to_show = []
        
        for f_str in self.allowed_factors_strings:
            try:
                fid = int(f_str.split(' - ')[0])
                # Buscar categoría en el mapa que recibimos
                cat = self.categories_map.get(fid, "Otros")
                
                if cat == target_cat:
                    items_to_show.append((fid, f_str))
            except: continue

        if items_to_show:
            items_to_show.sort(key=lambda x: x[0])
            add_header(f"--- {tipo_seleccionado.upper()} ---")
            for _, text in items_to_show:
                add_item(f"  {text}")
        else:
            add_header("(Vacío)")

        idx = self._first_selectable_row(model)
        if idx >= 0: self.componente.setCurrentIndex(idx)


    def _toggle_tendencia_mode(self, checked):
        """Habilita o deshabilita los sliders según el checkbox."""
        for slider in self.sliders_tendencia.values():
            slider.setEnabled(checked)
        
        if not checked:
            # Si desmarcamos, volvemos a calcular automático
            self._actualizar_tendencias_auto()

    def _actualizar_tendencias_auto(self):
        """Calcula las tendencias basándose en los coeficientes si no es manual."""
        if self.chk_tendencia_manual.isChecked():
            return

        # 1. Diversidad, Orden, Entropía -> SIEMPRE "=" (0)
        for key in ["diversidad", "orden", "entropia"]:
            if key in self.sliders_tendencia:
                self.sliders_tendencia[key].setValue(0)

        # 2. Masa Crítica depende de Coef. Crecimiento
        # Asumiendo que usas self.coef_crecimiento (SelectAllDoubleSpinBox)
        val_crec = self.coef_crecimiento.value()
        slider_masa = self.sliders_tendencia.get("masa_critica")
        if slider_masa:
            if val_crec > 1:
                slider_masa.setValue(1)  # >
            elif val_crec < 1:
                slider_masa.setValue(-1) # <
            else:
                slider_masa.setValue(0)  # =

        # 3. Calidad depende de Coef. Mantenimiento
        val_mant = self.coef_mantenimiento.value()
        slider_calidad = self.sliders_tendencia.get("calidad")
        if slider_calidad:
            if val_mant > 1:
                slider_calidad.setValue(1)
            elif val_mant < 1:
                slider_calidad.setValue(-1)
            else:
                slider_calidad.setValue(0)

    def _set_combo_text_loose(self, combo, value):
        """
        Selecciona un valor en un QComboBox comparando de forma flexible.
        Sirve especialmente para 'componente', porque puede tener espacios al inicio.
        """
        target = str(value or "").strip()

        if not target:
            return

        for i in range(combo.count()):
            current = combo.itemText(i).strip()

            if current == target:
                combo.setCurrentIndex(i)
                return

        # Intento directo por si coincide exactamente
        idx = combo.findText(str(value))
        if idx >= 0:
            combo.setCurrentIndex(idx)


    def _set_spin_value(self, spin, value, default=0.0):
        try:
            spin.setValue(float(value))
        except Exception:
            spin.setValue(float(default))


    def _normalize_trends_for_dialog(self, data: dict) -> dict:
        """
        Devuelve tendencias en formato:
        {
            "masa_critica": -1/0/1,
            "diversidad": -1/0/1,
            ...
        }

        Acepta tanto dict como lista.
        """
        keys = ["masa_critica", "diversidad", "orden", "entropia", "calidad"]

        raw = data.get("init_trends", None)

        if raw is None:
            raw = data.get("trends", None)

        if isinstance(raw, dict):
            return {
                k: int(raw.get(k, data.get(f"tendencia_{k}", 0)))
                for k in keys
            }

        if isinstance(raw, list):
            out = {}
            for i, k in enumerate(keys):
                try:
                    out[k] = int(raw[i])
                except Exception:
                    out[k] = 0
            return out

        return {
            k: int(data.get(f"tendencia_{k}", 0))
            for k in keys
        }


    def load_data(self, data: dict):
        """
        Carga datos existentes en el formulario.
        Se usa cuando el diálogo se abre en modo edición.
        """
        if not isinstance(data, dict):
            return
        
        self._loading_data = True

        # ------------------------------------------------------------
        # Metadata
        # ------------------------------------------------------------
        tipo = data.get("tipo_factor", "Fisicos")
        self.tipo_factor.setCurrentText(str(tipo))

        # Al cambiar tipo_factor se reconstruye el combo de componente.
        try:
            self._actualizar_componentes(self.tipo_factor.currentText())
        except Exception:
            pass

        self._set_combo_text_loose(
            self.componente,
            data.get("componente", "")
        )

        self.nombre_factor.setText(str(data.get("nombre_factor", "")))

        # ------------------------------------------------------------
        # Propiedades numéricas
        # ------------------------------------------------------------
        self._set_spin_value(self.masa_critica, data.get("masa_critica", 0.0))
        self._set_spin_value(self.diversidad, data.get("diversidad", 0.0))
        self._set_spin_value(self.orden, data.get("orden", 0.0))
        self._set_spin_value(self.entropia, data.get("entropia", 0.0))
        self._set_spin_value(self.calidad, data.get("calidad", 0.0))
        self._update_nia_preview()
        self._set_spin_value(self.coef_crecimiento, data.get("coef_crecimiento", 1.0), 1.0)
        self._set_spin_value(self.coef_mantenimiento, data.get("coef_mantenimiento", 1.0), 1.0)

        # ------------------------------------------------------------
        # Combos
        # ------------------------------------------------------------
        self._set_combo_text_loose(
            self.tipo_rol,
            data.get("tipo_rol", "Gestor")
        )

        self._set_combo_text_loose(
            self.tipo_permeabilidad,
            data.get("tipo_permeabilidad", data.get("permeabilidad", "Cerrado"))
        )

        self._set_combo_text_loose(
            self.valoracion_social,
            data.get("valoracion_social", "Media")
        )

        # ------------------------------------------------------------
        # Tendencias
        # ------------------------------------------------------------
        manual = bool(data.get("tendencia_manual", data.get("init_mode", "auto") == "manual"))
        self.chk_tendencia_manual.setChecked(manual)

        trends = self._normalize_trends_for_dialog(data)

        for key, value in trends.items():
            slider = self.sliders_tendencia.get(key)

            if slider is not None:
                try:
                    slider.setValue(int(value))
                except Exception:
                    slider.setValue(0)

        # Mostrar ID del factor en modo edición.
        try:
            fid = data.get("factor_id", data.get("id", "—"))
            self.lbl_factor_id.setText(f"ID del factor: {fid}")
        except Exception:
            pass

        self._loading_data = False
        QTimer.singleShot(0, self._finalize_initial_state)
                
    def _collect_data(self):
        # recolectar datos en los mismos nombres que usás
        propiedades = {
            "tipo_factor": self.tipo_factor.currentText(),
            "componente": self.componente.currentText().strip(), # .strip() para sacar espacios
            "nombre_factor": self.nombre_factor.text().strip(),
            "masa_critica": float(self.masa_critica.value()),
            "diversidad": float(self.diversidad.value()),
            "orden": float(self.orden.value()),
            "entropia": float(self.entropia.value()),
            "calidad": float(self.calidad.value()),
            "coef_crecimiento": float(self.coef_crecimiento.value()),
            "coef_mantenimiento": float(self.coef_mantenimiento.value()),
            "tipo_permeabilidad": self.tipo_permeabilidad.currentText(),
            "tipo_rol": self.tipo_rol.currentText(),
            "valoracion_social": self.valoracion_social.currentText(),
            
            "tendencia_manual": self.chk_tendencia_manual.isChecked(),
            "tendencia_masa_critica": self.sliders_tendencia["masa_critica"].value(),
            "tendencia_diversidad": self.sliders_tendencia["diversidad"].value(),
            "tendencia_orden": self.sliders_tendencia["orden"].value(),
            "tendencia_entropia": self.sliders_tendencia["entropia"].value(),
            "tendencia_calidad": self.sliders_tendencia["calidad"].value(),
        }
                
        init_trends_dict = {}
        
        for key, slider in self.sliders_tendencia.items():
            val = slider.value()
            init_trends_dict[key] = val
            propiedades[f"tendencia_{key}"] = val 
            
        propiedades["init_trends"] = init_trends_dict
        return propiedades

    def guardar_factor(self):
        try:
            props = self._collect_data()

            # Validación centralizada según la especificación del motor v1.1.
            v = Validacion()
            validation_result = v.validar_campos(
                str(props["nombre_factor"]),
                str(props["diversidad"]),
                str(props["masa_critica"]),
                str(props["orden"]),
                str(props["entropia"]),
                str(props["calidad"]),
                str(props["coef_crecimiento"]),
                str(props["coef_mantenimiento"]),
            )

            if validation_result is not True:
                self._show_styled_message_box(
                    "Error de Validación",
                    validation_result,
                    QMessageBox.Warning
                )
                return

            # ── Mensaje de éxito con botón OK bien visible ──
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Information)
            msg.setWindowTitle("Éxito")
            msg.setText(
                "Cambios guardados correctamente."
                if self.edit_mode
                else "Factor guardado exitosamente."
            )
            ok_btn = msg.addButton("OK", QMessageBox.AcceptRole)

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