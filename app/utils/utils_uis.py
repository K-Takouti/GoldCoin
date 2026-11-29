import sys

from PyQt6.QtCore import Qt,QPoint,QRect
from PyQt6.QtGui import QIcon, QColor, QDoubleValidator,QPainter, QPen,QPainter,QFont,QRegion
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel,QSizePolicy,QApplication,QWidget,QStyle, QGroupBox, QStyledItemDelegate,QStyleOptionViewItem,QFrame,QVBoxLayout, QFormLayout, QLineEdit, QDoubleSpinBox, QPushButton, QStackedWidget
from app.utils.main_utils import get_path_icon


from app.resources.manager_resources import ResourceManager

get_icon = ResourceManager.icon


class ScrollableSectionStack(QStackedWidget):
    def heightForWidth(self, width):
        return self.minimumSizeHint().height()


################################################################
#                        Validator                             #
################################################################
class WrappingCheckBox(QCheckBox):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.setAccessibleName(text)
        layout = QHBoxLayout(self)
        indicator = self.style().pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth)
        layout.setContentsMargins(indicator + 14, 6, 6, 6)
        self.label = label = QLabel(text)
        font = label.font()
        font.setBold(True)
        label.setFont(font)
        label.setWordWrap(True)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(label)

    def text(self):
        return self.label.text()

    def setText(self, text):
        self.label.setText(text)
        self.setAccessibleName(text)

    def sizeHint(self):
        return self.layout().sizeHint()

    def minimumSizeHint(self):
        return self.layout().minimumSize()

    def hitButton(self, position):
        return self.rect().contains(position)


class CustomDoubleValidator(QDoubleValidator):
    ''' Implemented in View'''
    def validate(self, input_str, pos):
        input_str = input_str.replace(",", ".")
        return super().validate(input_str, pos)
    
################################################################
#                          Font                                #    
################################################################
def get_font(isBold: bool = True, size: int = 12) -> QFont:
    font = QFont()
    font.setBold(isBold)
    font.setPointSize(size)
    return font

################################################################
#                   Drawing QListWidgetItems                   #
################################################################
# Allows to avoid the drawing of a recantalge around a ListWdidgetItem while on foucs
class NoFocusDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        option.state &= ~QStyle.StateFlag.State_HasFocus
        if option.text:
            option.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, option, painter, option.widget)
            return
        icon = QIcon(option.icon)
        option.icon = QIcon()
        option.features &= ~type(option).ViewItemFeature.HasDecoration
        option.state &= ~QStyle.StateFlag.State_HasFocus
        option.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, option, painter, option.widget)
        rect = QStyle.alignedRect(option.direction, Qt.AlignmentFlag.AlignCenter, option.widget.iconSize(), option.rect)
        mode = QIcon.Mode.Normal if option.state & QStyle.StateFlag.State_Enabled else QIcon.Mode.Disabled
        icon.paint(painter, rect, Qt.AlignmentFlag.AlignCenter, mode)

################################################################
#                     Styled Widgets                           #    
################################################################
LINESTYLES = {
    "-"  : Qt.PenStyle.SolidLine,
    "--" : Qt.PenStyle.DashLine,
    ":"  : Qt.PenStyle.DotLine,
    "-." : Qt.PenStyle.DashDotLine,
}

# --- Base Mixin Class for stylable obkects
class StylableObject:
    ''' Mixin class to add styling capabilities to widgets 
        Any class mixing StylableObject must also inherit a Qt widget'''
    
    def __init__(self, color="black", thickness=2, style="-",marker='o', markersize=2,zorder=0):
        self.color = QColor(color)
        self.thickness = thickness
        self.linestyle = self._style_from_str(style)
        self.marker = marker
        self.markersize = markersize
        self.zorder = zorder # Zorder doesnt influence drawing order in PyQt, but we keep it for consistency with matplotlib

    def _style_from_str(self, s):
        return LINESTYLES.get(s, Qt.PenStyle.SolidLine)

    def set_color(self, color):
        self.color = QColor(color)
        self.update()   # QtWidget method to trigger repaint

    def set_thickness(self, thickness):
        self.thickness = thickness
        self.update()

    def set_linestyle(self, style):
        self.linestyle = self._style_from_str(style)
        self.update()

    def set_marker(self, marker):
        self.marker = marker
        self.update()

    def set_markersize(self, size):
        self.markersize = size
        self.update()

    def set_zorder(self, z):
        self.zorder = z

# --- Stylable Line Widget
class StylableLine(QFrame, StylableObject):
    ''' A horizontal or vertical line with customizable color, thickness, and style.'''
    def __init__(self,  color="black", thickness=2, style="-" ,orientation="H", parent=None):
        QFrame.__init__(self, parent)
        StylableObject.__init__(self, color, thickness, style)

        # --- Orientation & fixed thickness
        self.orientation = orientation.upper()
        if self.orientation == "H":
            self.setFrameShape(QFrame.Shape.HLine)
            self.setMaximumHeight(thickness)
        elif self.orientation == "V":
            self.setFrameShape(QFrame.Shape.VLine)
            self.setMaximumWidth(thickness)
        else:
            raise ValueError("Orientation must be 'H' or 'V'")
        self.setFrameShadow(QFrame.Shadow.Plain)
        self.setLineWidth(thickness)
        self.setAutoFillBackground(False)  # We paint manually

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        pen = QPen(self.color, self.thickness)
        pen.setStyle(self.linestyle)
        painter.setPen(pen)
        if self.orientation == "H":
            y = self.height() // 2
            painter.drawLine(0, y, self.width(), y)
        else:
            x = self.width() // 2
            painter.drawLine(x, 0, x, self.height())

    def set_thickness(self, thickness):
        self.thickness = thickness
        self.setLineWidth(thickness)
        if self.orientation == "H":
            self.setMaximumHeight(thickness)
        else:
            self.setMaximumWidth(thickness)
        self.update()


# --- Stylable Group Box Widget
class StylableGroupBox(QGroupBox, StylableObject):
    ''' A QGroupBox with a customizable border color, thickness, and style.'''
    _BORDER_RADIUS = 8
    _MARGINS = (6, 14, 6, 6)   # left, top, right, bottom
    _TITLE_PADDING_H = 8
    _TITLE_PADDING_V = 2
    _SPACING_H = 8
    _SPACING_V = 6

    def __init__(self, widget_name :str , title_label: str,
        color="black", thickness=2, style="-" , parent = None):
        QGroupBox.__init__(self, "", parent)   # suppress native title
        StylableObject.__init__(self, color, thickness, style)
        self._title = title_label

        self.setObjectName(widget_name)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding) # NOTE parent shouldnt have fixed size
        self.setFlat(True)
        self.setContentsMargins(*self._MARGINS)

        self._layout = QFormLayout()
        self._layout.setContentsMargins(*self._MARGINS)
        self._layout.setVerticalSpacing(self._SPACING_V)
        self._layout.setHorizontalSpacing(self._SPACING_H)
        self.setLayout(self._layout)

    def formLayout(self) -> QFormLayout:
        return self._layout

    def paintEvent(self, event) -> None:
        QWidget.paintEvent(self,event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        thickness = max(1, int(self.thickness))
        inset = (thickness // 2) + 1
        frame_rect = self.rect().adjusted( inset, inset + 10, -inset,-inset)

        pen = QPen(self.color, thickness)
        pen.setStyle(self.linestyle)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)

        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(frame_rect, self._BORDER_RADIUS, self._BORDER_RADIUS)

        # ---- custom title ----
        SCALE = 1.2
        title_font = get_font(isBold=True, size=10)  # pick a title size
        painter.setFont(title_font)

        fm = painter.fontMetrics()
        text_width  = int(fm.horizontalAdvance(self._title))
        text_height = int(fm.height() * SCALE)

        title_rect = QRect( 0, 0, text_width, text_height)
        title_rect.adjust( -self._TITLE_PADDING_H ,0,self._TITLE_PADDING_H,0)
        title_rect.moveTo(self._MARGINS[0], inset)

        # erase border behind title
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.palette().window())
        painter.drawRect(title_rect)

        # draw title text
        painter.setPen(self.palette().text().color())
        painter.drawText(
            title_rect.adjusted( self._TITLE_PADDING_H,self._TITLE_PADDING_V,-self._TITLE_PADDING_H,-self._TITLE_PADDING_V),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._title)
        painter.end()


#%% Test
"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

''' python -m app.utils.utils_uis '''

if __name__ == "__main__":

    # --- Path Icon Test
    def sep(*val):
        print("============ ",*val)

    path = get_path_icon("gold_icon")
    sep("Path:", path)

    # --- Stylable Group Box Test
    def main():
        app = QApplication(sys.argv)

        # Main Widget
        root = QWidget()
        root.setWindowTitle("StylableGroupBox Test")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(8, 8, 8, 8)   # Margins to the groupboxes
        layout.setSpacing(12)                   # Spacing between group boxes

        # The Stylable GroupBox
        gb = StylableGroupBox(widget_name="test_model", title_label="Inner Frame")
        form = gb.formLayout()
        form.addRow("Amplitude", QDoubleSpinBox())
        form.addRow("Frequency", QDoubleSpinBox())
        form.addRow("Phase", QLineEdit("0.0"))
        form.addRow("", QPushButton("Plot"))
        layout.addWidget(gb)

        # Another Stylable GroupBox to compare with a default formLayout
        gb2 = StylableGroupBox(widget_name="test_model", title_label="Outer Frame")
        old_layout = gb2.formLayout()
        QWidget().setLayout(old_layout)  
        form2 = QFormLayout()
        gb2.setLayout(form2)
        form2.addRow("Amplitude", QDoubleSpinBox())
        form2.addRow("Frequency", QDoubleSpinBox())
        form2.addRow("Phase", QLineEdit("0.0"))
        form2.addRow("", QPushButton("Plot"))
        layout.addWidget(gb2)

        # A Default GroupBox with Default Layout for Comparison   
        gb3 = QGroupBox("Some Title")
        form3 = QFormLayout()
        gb3.setLayout(form3)
        form3.addRow(QLabel("Titel"))
        form3.addRow("Amplitude", QDoubleSpinBox())
        form3.addRow("Frequency", QDoubleSpinBox())
        form3.addRow("Phase", QLineEdit("0.0"))
        form3.addRow("", QPushButton("Plot"))
        layout.addWidget(gb3)

        root.show()

        sys.exit(app.exec())

    if __name__ == "__main__":
        main()
