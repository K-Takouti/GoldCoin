from PyQt6.QtCore import QSize
from PyQt6.QtWidgets import QTabBar, QTabWidget


class BundleTabBar(QTabBar):
    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        size.setWidth(self.parentWidget().width() // max(self.count(), 1))
        return size

    def minimumTabSizeHint(self, index):
        return QSize(0, self.tabSizeHint(index).height())


class BundleTabs(QTabWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabBar(BundleTabBar(self))
        self.tabBar().setExpanding(True)
