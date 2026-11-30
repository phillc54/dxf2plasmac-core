import os
import sys
from pathlib import Path

from PyQt5.QtCore import (
    QSize,
    Qt,
)
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.dxf2plasmac.dxf2plasmac_qt5 import DXFGUI


def get_asset_path(relative_path: str) -> str:
    ''' resolves paths for local pixi development and compiled pyinstaller bundles '''
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('dxf2plasmac')
        self.resize(1000, 650)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.layout = QVBoxLayout(central_widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        self.stack = QStackedWidget()
        self.layout.addWidget(self.stack)
        self.icon_color = '#000000'
        self.material_file = ''
        self.prefs_file = str(Path.home() / 'dxf2plasmac.pref')
        self.create_prefs_frame()
        self.load_preferences()



        self.dxf_gui = DXFGUI('metric', self.icon_color)
        self.stack.insertWidget(0, self.dxf_gui)
        self.stack.setCurrentIndex(0)
        # self.dxf_gui.D2P.lead_type = 'arc'
        # self.dxf_gui.D2P.lead_length = 3.0
        # self.dxf_gui.D2P.last_cut = (0.0, 0.0)
        # self.dxf_gui.D2P.flattening_distance = 0.025
        # self.dxf_gui.D2P.gap_tolerance = 0.001
        # self.dxf_gui.D2P.lead_angle = 45
        # self.dxf_gui.D2P.precision = 2
        # self.dxf_gui.D2P.small_hole = 32
        # self.dxf_gui.load_material_file(self.material_file)#'test/test_material.cfg')
        self.dxf_gui.sidebar_container.setFixedWidth(160)
        self.dxf_gui.menu_width = 160
        self.icon_path = get_asset_path(os.path.join('src', 'dxf2plasmac', 'assets', 'icons'))
        i_size = 32

        # settings toolbutton
        b = QToolButton()
        b.setFixedSize(i_size, i_size)
        b.setIcon(self.dxf_gui.colorize_icon('settings.png', QColor(self.icon_color)))
        b.setIconSize(QSize(i_size, i_size))
        b.clicked.connect(self.settings_toggle)
        self.dxf_gui.toolbar.insertWidget(10, b)
        self.dxf_gui.toolbar.insertSpacing(11, 24)

        # shutdown toolbutton
        b = QToolButton()
        b.setFixedSize(i_size, i_size)
        b.setIcon(self.dxf_gui.colorize_icon('power.png', QColor(self.icon_color)))
        b.setIconSize(QSize(i_size, i_size))
        b.setIconSize(QSize(28, 28))
        b.clicked.connect(self.shutdown)
        self.dxf_gui.toolbar.addStretch()
        self.dxf_gui.toolbar.addWidget(b)

        self.apply_prefs()

        # self.prefs_file = str(Path.home() / 'dxf2plasmac.pref')
        # # self.create_main_page()
        # self.create_prefs_frame()
        # self.create_main_frame()
        # self.create_menu_bar()
        # self.create_side_bar()
        # # all widgets instantiated so apply preferences
        # self.set_preferences()

    def settings_toggle(self):
        self.stack.setCurrentIndex(not self.stack.currentIndex())

    def shutdown(self):
        self.close()

    def combo_right(self, widget):
        widget.setEditable(True)
        line_edit = widget.lineEdit()
        line_edit.setAlignment(Qt.AlignRight)
        line_edit.setReadOnly(True)

    def create_prefs_frame(self):
        # blank frame to cover the window
        pf = QFrame()
        self.stack.addWidget(pf)
        pf_layout = QVBoxLayout(pf)
        # smaller centered frame to contain the widgets
        prefs = QFrame()
        pf_layout.addWidget(prefs, alignment=Qt.AlignCenter)
        # grid layout for widgets
        layout= QGridLayout(prefs)
        # parameter widgets
        params = QLabel('Parameters')
        params.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        layout.addWidget(params, 0, 0, 1, 2)
        units = QLabel('Units')
        units.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(units, 1, 0)
        self.units = QComboBox()
        self.units.addItems(['metric', 'imperial'])
        self.combo_right(self.units)
        layout.addWidget(self.units, 1, 1)
        precision = QLabel('Precision')
        precision.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(precision, 2, 0)
        self.precision = QComboBox()
        self.precision.addItems(['2', '3', '4', '5', '6'])
        self.combo_right(self.precision)
        layout.addWidget(self.precision, 2, 1)
        lead_length = QLabel('Lead-in Length')
        lead_length.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(lead_length, 3, 0)
        self.lead_length = QDoubleSpinBox()
        layout.addWidget(self.lead_length, 3, 1)
        lead_angle = QLabel('Lead-in Angle')
        lead_angle.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(lead_angle, 4, 0)
        self.lead_angle = QSpinBox()
        layout.addWidget(self.lead_angle, 4, 1)
        lead_type = QLabel('Lead-in Type')
        lead_type.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(lead_type, 5, 0)
        self.lead_type = QComboBox()
        self.lead_type.addItems(['line', 'arc'])
        self.combo_right(self.lead_type)
        layout.addWidget(self.lead_type, 5, 1)
        small_hole = QLabel('Small Hole Dimeter')
        small_hole.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(small_hole, 6, 0)
        self.small_hole = QDoubleSpinBox()
        layout.addWidget(self.small_hole, 6, 1)
        flattening = QLabel('Arc Flattening Distance')
        flattening.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(flattening, 7, 0)
        self.flattening = QDoubleSpinBox()
        self.flattening.setDecimals(int(self.precision.currentText()) + 1)
        layout.addWidget(self.flattening, 7, 1)
        gap = QLabel('Gap Tolerance')
        gap.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(gap, 8, 0)
        self.gap = QDoubleSpinBox()
        self.gap.setDecimals(int(self.precision.currentText()) + 1)
        layout.addWidget(self.gap,8, 1)
        # color widgets
        colors = QLabel('Colors')
        colors.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        layout.addWidget(colors, 0, 3, 1, 2)
        canvas = QLabel('Canvas Back')
        canvas.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(canvas, 1, 3)
        self.canvas = QPushButton()
        self.canvas.clicked.connect(self.change_color)
        layout.addWidget(self.canvas, 1, 4)
        rapid = QLabel('Rapid Move')
        rapid.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(rapid, 2, 3)
        self.rapid = QPushButton()
        self.rapid.clicked.connect(self.change_color)
        layout.addWidget(self.rapid, 2, 4)
        internal = QLabel('Internal Cut')
        internal.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(internal, 3, 3)
        self.internal = QPushButton()
        self.internal.clicked.connect(self.change_color)
        layout.addWidget(self.internal, 3, 4)
        external = QLabel('External Cut')
        external.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(external, 4, 3)
        self.external = QPushButton()
        self.external.clicked.connect(self.change_color)
        layout.addWidget(self.external, 4, 4)
        shape = QLabel('Original Shape')
        shape.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(shape, 5, 3)
        self.shape = QPushButton()
        self.shape.clicked.connect(self.change_color)
        layout.addWidget(self.shape, 5, 4)
        leadin = QLabel('Lead-in')
        leadin.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(leadin, 6, 3)
        self.leadin = QPushButton()
        self.leadin.clicked.connect(self.change_color)
        layout.addWidget(self.leadin, 6, 4)
        invalid = QLabel('Invalid')
        invalid.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(invalid, 7, 3)
        self.invalid = QPushButton()
        self.invalid.clicked.connect(self.change_color)
        layout.addWidget(self.invalid, 7, 4)
        # material widgets
        materials = QLabel('Material File')
        materials.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(materials, 9, 0)
        self.materials = QPushButton()
        self.materials.clicked.connect(self.set_material_file)
        layout.addWidget(self.materials, 9, 1, 1, 4)
        # action widgets
        actions = QHBoxLayout()
        layout.addLayout(actions, 11, 0, 1, 5)
        save = QPushButton('Save')
        save.clicked.connect(self.save_prefs)
        actions.addWidget(save)
        apply = QPushButton('Apply')
        apply.clicked.connect(self.apply_prefs)
        actions.addWidget(apply)
        reload = QPushButton('Reload')
        reload.clicked.connect(self.reload_prefs)
        actions.addWidget(reload)
        close = QPushButton('Close')
        close.clicked.connect(self.settings_toggle)
        actions.addWidget(close)
        close.setFocus()

    def change_color(self):
        print(f'change_color from {self.sender()} to {self.sender().text()}')
        # ''' select a new color '''
        # color = Color(title=f'Choose A {title} Color', initial_color=widget.cget('fg_color')).get()
        # if color:
        #     widget.configure(text=color, fg_color=color)
        # self.update_idletasks()
        # self.focus_force()

        color = QColorDialog.getColor(initial=QColor(f'{self.sender().text()}'), parent=self, title="Select a Color")

        # Check if the user clicked "OK" rather than "Cancel"
        if color.isValid():
            hex_code = color.name()          # e.g., '#3498db'
            rgb = color.getRgb()[:3]         # e.g., (52, 152, 219)
            print(f"Selected: {hex_code} | RGB: {rgb}")

            # Apply the selected color to the button's background
            # self.btn.setStyleSheet(f"background-color: {hex_code};")



    def set_material_file(self, _event):
        hint = self.material_file if self.material_file else self.current_path
        file, _ = QFileDialog.getOpenFileName(
            self,
            'Set Material File',
            hint,
            'QtPlasmaC Material File *.cfg;;Any File *')
        if file:
            self.material_file = file
            self.dxf_gui.load_material_file(file)

    def save_prefs(self):
        self.get_preferences()
        self.save_preferences()

    def apply_prefs(self):
        ''' applies preference page widget values to the gui '''
        self.dxf_gui.D2P.units = self.units.currentText()
        self.dxf_gui.D2P.precision = int(self.precision.currentText())
        self.dxf_gui.D2P.lead_length = self.lead_length.value()
        self.dxf_gui.D2P.lead_angle = self.lead_angle.value()
        self.dxf_gui.D2P.lead_type = self.lead_type.currentText()
        self.dxf_gui.D2P.small_hole = self.small_hole.value()
        self.dxf_gui.D2P.flattening_distance = self.flattening.value()
        self.dxf_gui.D2P.gap_tolerance = self.gap.value()
        self.dxf_gui.canvas_color = self.canvas.text()
        self.dxf_gui.rapid_color = self.rapid.text()
        self.dxf_gui.cut_color_internal = self.internal.text()
        self.dxf_gui.cut_color_external = self.external.text()
        self.dxf_gui.shape_color = self.shape.text()
        self.dxf_gui.leadin_color = self.leadin.text()
        self.dxf_gui.invalid_color = self.invalid.text()
        print(f'1 self.canvas.text(): {self.canvas.text()}')
        self.dxf_gui.canvas.setStyleSheet(f'background-color: {self.canvas.text()}')#config(bg=self.canvas_color)
        for layer in self.dxf_gui.D2P.layers:
            for path in self.dxf_gui.D2P.sequences[layer]['lead-in']:
                self.dxf_gui.D2P.sequences[layer]['lead-in'][path]['length'] = self.dxf_gui.D2P.lead_length
                self.dxf_gui.D2P.sequences[layer]['lead-in'][path]['angle'] = self.dxf_gui.D2P.lead_angle
                self.dxf_gui.D2P.sequences[layer]['lead-in'][path]['type'] = self.dxf_gui.D2P.lead_type
        if self.dxf_gui.D2P.loaded_file:
            self.get_points('cut')
            self.do_plot()

    def reload_prefs(self):
        print('relaod_prefs')
        self.load_preferences()
        self.apply_prefs()

    def get_preferences(self):
        ''' applies preference page widget values to the preference variables '''
        self.dxf_gui.D2P.units = self.units.currentText()
        self.dxf_gui.D2P.precision = int(self.precision.currentText())
        self.dxf_gui.D2P.lead_length = self.lead_length.value()
        self.dxf_gui.D2P.lead_angle = self.lead_angle.value()
        self.dxf_gui.D2P.lead_type = self.lead_type.currentText()
        self.dxf_gui.D2P.small_hole = self.small_hole.value()
        self.dxf_gui.D2P.flattening_distance = self.flattening.value()
        self.dxf_gui.D2P.gap_tolerance = self.gap.value()
        self.dxf_gui.canvas_color = self.canvas.text()
        self.dxf_gui.rapid_color = self.rapid.text()
        self.dxf_gui.cut_color_internal = self.internal.text()
        self.dxf_gui.cut_color_external = self.external.text()
        self.dxf_gui.shape_color = self.shape.text()
        self.dxf_gui.leadin_color = self.leadin.text()
        self.dxf_gui.invalid_color = self.invalid.text()

    def set_preferences(self):
        ''' applies preference variable values to the preference page widgets '''
        self.units.setCurrentText(self.dxf_gui.D2P.units)
        self.precision.setCurrentText(f'{self.dxf_gui.D2P.precision}')
        self.lead_length.setValue(self.dxf_gui.D2P.lead_length)
        self.lead_angle.setValue(self.dxf_gui.D2P.lead_angle)
        self.lead_type.setCurrentText(self.dxf_gui.D2P.lead_type)
        self.small_hole.setValue(self.dxf_gui.D2P.small_hole)
        self.flattening.setValue(self.dxf_gui.D2P.flattening_distance)
        self.gap.setValue(self.dxf_gui.D2P.gap_tolerance)
        self.canvas.setText(self.dxf_gui.canvas_color)
        self.rapid.setText(self.dxf_gui.rapid_color)
        self.internal.setText(self.dxf_gui.cut_color_internal)
        self.external.setText(self.dxf_gui.cut_color_external)
        self.shape.setText(self.dxf_gui.shape_color)
        self.leadin.setText(self.dxf_gui.leadin_color)
        self.invalid.setText(self.dxf_gui.invalid_color)

    def load_preferences(self):
        ''' load variables with appropriate values from preferences file '''
        if Path.is_file(Path(self.prefs_file)):
            with open(self.prefs_file, 'r') as f:
                for line in f:
                    parameter, data = line.split('=')
                    match(parameter.strip()):
                        case 'Units':
                            self.units.setCurrentText(data.strip())
                        case 'Precision':
                            self.precision.setCurrentText(data.strip())
                        case 'Lead-in Length':
                            self.lead_length.setValue(float(data.strip()))
                        case  'Lead-in Angle':
                            self.lead_angle.setValue(int(data.strip()))
                        case 'Lead-in Type':
                            self.lead_type.setCurrentText(data.strip())
                        case 'Small Hole Diameter':
                            self.small_hole.setValue(float(data.strip()))
                        case  'Arc Flattening Distance':
                            self.flattening.setValue(float(data.strip()))
                        case  'Gap Tolerance':
                            self.gap.setValue(float(data.strip()))
                        case 'Canvas Back':
                            self.canvas.setText(data.strip())
                        case 'Rapid Move':
                            self.rapid.setText(data.strip())
                        case 'Internal Cut':
                            self.internal.setText(data.strip())
                        case 'External Cut':
                            self.external.setText(data.strip())
                        case 'Original Shape':
                            self.shape.setText(data.strip())
                        case 'Lead-in':
                            self.leadin.setText(data.strip())
                        case 'Invalid':
                            self.invalid.setText(data.strip())
                        case 'Last Path':
                            self.current_path = data.strip()
                        case 'Geometry':
                            x, y, w, h = data.strip().split()
                            self.setGeometry(int(x), int(y), int(w), int(h))
                        case 'Material File':
                            self.material_file = data.strip()
                        case _:
                            pass
        else:
            title='Units Selection'
            message='Should metric be saved as the default units?'
            metric = QMessageBox.question(
                self,
                title,
                message,
                QMessageBox.Yes | QMessageBox.No,  # Buttons to show
                QMessageBox.No,
            )
            match(metric):
                case QMessageBox.Yes:
                    self.units.setCurrentText('metric')
                    self.precision.setCurrentText('2')
                    self.lead_length.setValue(5.0)
                    self.small_hole.setValue(32.0)
                    self.flattening.setValue(0.025)
                    self.gap.setValue(0.025)
                case _:
                    self.units.setCurrentText('dinosaur')
                    self.precision.setCurrentText('3')
                    self.lead_length.setValue(0.2)
                    self.small_hole.setValue(1.25)
                    self.flattening.setValue(0.001)
                    self.gap.setValue(0.001)
            self.lead_angle.setValue(45)
            self.lead_type.setCurrentText('line')
            self.canvas.setText('#bfbfbf')
            self.rapid.setText('#e5e5e5')
            self.internal.setText('#00ffff')
            self.external.setText('#ffa500')
            self.shape.setText('#404040')
            self.leadin.setText('#ffff00')
            self.invalid.setText('#ff0000')
            self.current_path = str(Path.home())
            self.save_preferences()
        self.set_button_colors()

    def set_button_colors(self):
        self.canvas.setStyleSheet(f'background-color: {self.canvas.text()}')
        self.rapid.setStyleSheet(f'background-color: {self.rapid.text()}')
        self.internal.setStyleSheet(f'background-color: {self.internal.text()}')
        self.external.setStyleSheet(f'background-color: {self.external.text()}')
        self.shape.setStyleSheet(f'background-color: {self.shape.text()}')
        self.leadin.setStyleSheet(f'background-color: {self.leadin.text()}')
        self.invalid.setStyleSheet(f'background-color: {self.invalid.text()}')

    def save_preferences(self):
        ''' save variables values to preferences file '''
        with open(self.prefs_file, 'w') as f:
            g = self.geometry()
            geom = f'{g.x()} {g.y()} {g.width()} {g.height()}'
            f.write(f'Units = {self.dxf_gui.D2P.units}\n')
            f.write(f'Precision = {self.dxf_gui.D2P.precision}\n')
            f.write(f'Lead-in Length = {self.dxf_gui.D2P.lead_length}\n')
            f.write(f'Lead-in Angle = {self.dxf_gui.D2P.lead_angle}\n')
            f.write(f'Lead-in Type = {self.dxf_gui.D2P.lead_type}\n')
            f.write(f'Small Hole Diameter = {self.dxf_gui.D2P.small_hole}\n')
            f.write(f'Arc Flattening Distance = {self.dxf_gui.D2P.flattening_distance}\n')
            f.write(f'Gap Tolerance = {self.dxf_gui.D2P.gap_tolerance}\n')
            f.write(f'Canvas Back = {self.dxf_gui.canvas_color}\n')
            f.write(f'Rapid Move = {self.dxf_gui.rapid_color}\n')
            f.write(f'Internal Cut = {self.dxf_gui.cut_color_internal}\n')
            f.write(f'External Cut = {self.dxf_gui.cut_color_external}\n')
            f.write(f'Original Shape = {self.dxf_gui.shape_color}\n')
            f.write(f'Lead-in = {self.dxf_gui.leadin_color}\n')
            f.write(f'Invalid = {self.dxf_gui.invalid_color}\n')
            f.write(f'Last Path = {self.dxf_gui.current_path}\n')
            print(f'writing geom: {geom}')
            f.write(f'Geometry = {geom}\n')
            f.write(f'Material File = {self.material_file}\n')

if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyleSheet("""
        # QWidget {
        #     background-color: #A9A9A9
        # }

/*        QGraphicsView {
            background-color: #808080;
        }*/

        QCheckBox::indicator {
            background-color: #800000;
            border-radius: 4px;
        }
        QCheckBox::indicator:checked {
            background-color: #008000;
        }

        QGroupBox {
            border: 0px;
            margin-top: 20px;
            font-weight: bold;
        }
        QGroupBox::title {
            padding-top: -36px;
        }

        QSpinBox, QDoubleSpinBox {
            border: 1px solid #808080;
            border-radius: 4px;
            padding: 2px;
            qproperty-alignment: AlignRight;
        }
        QSpinBox::up-button, QSpinBox::down-button,
        QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
            width: 0;
            height: 0;
            border: 0;
        }

        QMenu::item:selected {
            background-color: #808080;
        }

        QComboBox QAbstractItemView {
            selection-background-color: #808080;
            selection-color: black;
        }


    """)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
