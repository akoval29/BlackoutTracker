"""Main window geometry, expansion and drawer transitions."""
from blackout_tracker.ui.components.panel_animation import arrange_reveal
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.components.side_selector import SideSelector

class WindowLayoutMixin:
    """Behavior shared with MainWindow; uses its initialized widgets and state."""

    def screen_changed(self, screen):
        self.dock_screen = screen
        if screen:
            screen.availableGeometryChanged.connect(self.anchor)
            self.anchor()

    def anchor(self, *_, animate=False):
        if self.hiding_to_tray:
            return
        screen = self.dock_screen or QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry()
        base = min(420, area.width())
        maximum_drawer_width = min(700, max(0, area.width() - base))
        self.drawer_width = maximum_drawer_width
        # Keep the native translucent canvas fixed: only child widgets animate.
        # This avoids Windows resize/compositor jitter and an end-of-motion snap.
        width = base + maximum_drawer_width
        height = area.height()
        self.panel_animation.stop()
        self.setGeometry(QRect(area.right() - width + 1,
                               area.bottom() - height + 1, width, height))
        self.main_start_height = self.panel_height
        self.main_end_height = min(self.content_height(base), height)
        self.drawer_start = self.drawer_reveal
        self.drawer_end = self.drawer_width if self.settings_open else 0
        if animate and self.isVisible():
            self.panel_animation.setStartValue(0.0)
            self.panel_animation.setEndValue(1.0)
            self.panel_animation.start()
        else:
            self.animate_panels(1.0)

    @staticmethod
    def layout_content_height(layout, width, replacements=None, excluded=()):
        """Measure natural content without scroll-area default size hints."""
        replacements = replacements or {}
        margins = layout.contentsMargins()
        inner_width = max(1, width - margins.left() - margins.right())
        heights = []
        for index in range(layout.count()):
            item = layout.itemAt(index)
            widget = item.widget()
            if item.spacerItem() or widget in excluded or (widget is not None and widget.isHidden()):
                continue
            if widget in replacements:
                height = replacements[widget]
            elif item.hasHeightForWidth():
                height = item.heightForWidth(inner_width)
            else:
                height = item.sizeHint().height()
            heights.append(max(0, height))
        return margins.top() + margins.bottom() + sum(heights) + max(0, len(heights) - 1) * layout.spacing()

    def content_height(self, width):
        details_width = max(1, width - 28)
        details_height = self.layout_content_height(self.details.widget().layout(), details_width)
        desired = self.layout_content_height(self.main_panel.layout(), width,
                                             {self.details: details_height},
                                             excluded=() if self.expanded else (self.details,))
        # Drawers inherit the main panel's height; their scrollable contents
        # must not change it when opening, switching pages, or adding events.
        return max(120, desired)

    def update_content_height(self):
        if not hasattr(self, 'main_end_height') or self.hiding_to_tray or self.quitting:
            return
        desired = min(self.content_height(min(420, self.width())), self.height())
        if abs(desired - self.main_end_height) > 1:
            self.anchor(animate=True)

    def animate_panels(self, progress):
        self.panel_height = self.main_start_height + (self.main_end_height - self.main_start_height) * progress
        self.drawer_reveal = self.drawer_start + (self.drawer_end - self.drawer_start) * progress
        self.arrange_panels()
        if progress >= 1.0 and not self.expanded:
            self.details.hide()

    def arrange_panels(self):
        if not hasattr(self, 'main_panel'):
            return
        base = min(420, self.width())
        main_height = min(self.height(), round(self.panel_height))
        edge = self.width() - base
        self.main_panel.setGeometry(edge, self.height() - main_height, base, main_height)
        drawer_height = main_height
        visible = arrange_reveal(self.drawer_clip, self.drawer_pages, edge,
                                 self.height() - drawer_height, self.drawer_width,
                                 drawer_height, self.drawer_reveal)
        rounded = visible == 0
        if rounded != self.main_corner_rounded:
            self.main_corner_rounded = rounded
            self.main_panel.setStyleSheet(
                '#mainPanel { background: #202b3b; border-top-left-radius: '
                + ('14px' if rounded else '0px') + '; }')
        self.drawer_clip.setVisible(visible > 0)
        self.main_panel.raise_()

    def toggle_expanded(self):
        if self.hiding_to_tray:
            return
        self.expanded = not self.expanded
        if not self.expanded:
            self.pending_drawer_page = None
            self.settings_open = False
        # Keep the contents in the shrinking viewport until the motion ends.
        # content_height measures the requested state independently of visibility.
        if self.expanded:
            self.details.show()
        self.expand_button.set_expanded(self.expanded)
        self.anchor(animate=True)

    def toggle_drawer_page(self, page):
        if self.hiding_to_tray:
            return
        if self.pending_drawer_page == page or (self.pending_drawer_page is None and
                self.settings_open and self.drawer_pages.currentWidget() == page):
            self.close_settings()
            return
        for selector in self.settings_panel.findChildren(SideSelector):
            selector.menu.dismiss(animated=False)
        self.pending_drawer_page = None
        if not self.isVisible():
            self.reveal()
        if self.drawer_reveal > 0 and self.drawer_pages.currentWidget() != page:
            self.pending_drawer_page = page
            self.settings_open = False
            self.anchor(animate=True)
        else:
            self.open_drawer_page(page)

    def open_drawer_page(self, page):
        if page == self.settings_scroll:
            self.settings_panel.load(self.preferences)
            self.settings_panel.ensure_page(self.settings_panel.tabs.currentIndex())
        elif page == self.journal_panel:
            self.journal_panel.refresh(self.event_journal)
        elif page == self.network_panel:
            self.update_network_services()
            if self.network_monitor.enabled:
                self.network_monitor.refresh(detailed=True)
        self.drawer_pages.setCurrentWidget(page)
        self.settings_open = True
        self.anchor(animate=True)

    def finish_drawer_switch(self):
        page = self.pending_drawer_page
        self.pending_drawer_page = None
        if page is not None and not self.hiding_to_tray and self.isVisible():
            self.open_drawer_page(page)

    def close_settings(self):
        self.pending_drawer_page = None
        self.settings_open = False
        self.anchor(animate=True)
