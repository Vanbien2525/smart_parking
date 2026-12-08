"""Bảng ca trực có cột cố định và đủ rộng theo nội dung."""

from modules.monitoring_notify_stats.client.theme.components import FittedTable


class ShiftTable(FittedTable):
    def __init__(self, headers, parent=None):
        super().__init__(headers, parent)
        self.setStyleSheet("""
            QHeaderView::section { border-right: 1px solid #D2DFE8; }
            QTableWidget::item { border-right: 1px solid #E7EEF3; }
        """)
