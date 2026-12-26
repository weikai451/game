"""
INDIE CROSS - Viewport Scaler & DPI-Safe Window Presentation
------------------------------------------------------------
Renders the entire game onto a fixed logical canvas (WIDTH x HEIGHT = 1280 x 720),
then scales it cleanly onto a resizable OS window using NEAREST-neighbor scaling
(`pygame.transform.scale`) with zero per-frame Surface allocation.

Features:
  - Fit / Letterbox mode (default): preserves 16:9 aspect ratio, fills side/top
    bars with abyssal void black (#07080F), never distorts sprites or UI.
  - Stretch mode (optional): fills 100% of the window.
  - Exact inverse coordinate mapping `window_to_virtual(pos)` returning
    `(vx, vy, inside_viewport)` so letterbox clicks can be cleanly ignored while
    motion/release events stay safely clamped inside `[0, base_w - 1] x [0, base_h - 1]`.
  - Crash-proof handling for minimized (`0 x 0`) and tiny (`< 10 px`) windows.
"""

import ctypes
import sys
import pygame

ABYSSAL_LETTERBOX_COLOR = (7, 8, 15)  # #07080F matching INDIE CROSS Main Menu void
MIN_PRESENT_DIM = 10


def enable_windows_dpi_awareness():
    """
    Request Per-Monitor V2 DPI awareness on Windows BEFORE `pygame.init()` / `set_mode()`.
    Prevents 125%/150% Windows display scaling from offsetting mouse coordinates or
    shrinking the window canvas into a corner.
    """
    if sys.platform != "win32":
        return
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        user32 = ctypes.windll.user32
        if hasattr(user32, "SetProcessDpiAwarenessContext"):
            if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                return
    except (AttributeError, OSError) as exc:
        print(f"[Viewport] Warning: SetProcessDpiAwarenessContext(-4) unavailable: {exc}")

    try:
        shcore = ctypes.windll.shcore
        if hasattr(shcore, "SetProcessDpiAwareness"):
            # PROCESS_PER_MONITOR_DPI_AWARE = 2
            shcore.SetProcessDpiAwareness(2)
            return
    except (AttributeError, OSError) as exc:
        print(f"[Viewport] Warning: SetProcessDpiAwareness(2) unavailable: {exc}")

    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError) as exc:
        print(f"[Viewport] Warning: SetProcessDPIAware() unavailable: {exc}")


class ViewportScaler:
    """Manages logical-to-window scaling, cached NEAREST buffer, and mouse remapping."""

    def __init__(
        self,
        base_w: int,
        base_h: int,
        mode: str = "fit",
        letterbox_color=ABYSSAL_LETTERBOX_COLOR,
    ):
        self.base_w = max(1, int(base_w))
        self.base_h = max(1, int(base_h))
        self.mode = "stretch" if str(mode).lower() == "stretch" else "fit"
        self.letterbox_color = tuple(letterbox_color)

        self.win_w = self.base_w
        self.win_h = self.base_h
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.viewport_rect = pygame.Rect(0, 0, self.base_w, self.base_h)
        self.minimized = False

        # Reused NEAREST destination buffer (reallocated ONLY when viewport size changes)
        self._scaled_buf = None
        self._scaled_buf_size = (0, 0)
        self.update_window_size(self.base_w, self.base_h)

    def set_minimized(self, is_minimized: bool):
        self.minimized = bool(is_minimized)

    def update_window_size(self, win_w: int, win_h: int):
        """Recompute viewport_rect & scaling factors for a new OS window size."""
        w = int(win_w) if win_w is not None else 0
        h = int(win_h) if win_h is not None else 0
        self.win_w = max(0, w)
        self.win_h = max(0, h)

        if w < MIN_PRESENT_DIM or h < MIN_PRESENT_DIM:
            self.minimized = True
            return

        self.minimized = False
        if self.mode == "stretch":
            dest_w = max(1, w)
            dest_h = max(1, h)
            dest_x = 0
            dest_y = 0
        else:
            s = min(w / float(self.base_w), h / float(self.base_h))
            dest_w = max(1, min(w, int(round(self.base_w * s))))
            dest_h = max(1, min(h, int(round(self.base_h * s))))
            dest_x = (w - dest_w) // 2
            dest_y = (h - dest_h) // 2

        self.viewport_rect = pygame.Rect(dest_x, dest_y, dest_w, dest_h)
        self.scale_x = dest_w / float(self.base_w)
        self.scale_y = dest_h / float(self.base_h)

    def _ensure_scaled_buffer(self, dest_w: int, dest_h: int, template_surface: pygame.Surface):
        size = (max(1, int(dest_w)), max(1, int(dest_h)))
        if self._scaled_buf is None or self._scaled_buf_size != size:
            self._scaled_buf = pygame.Surface(size, flags=0, depth=template_surface.get_bitsize())
            if template_surface.get_bitsize() == 32 and pygame.display.get_surface() is not None:
                try:
                    self._scaled_buf = self._scaled_buf.convert(template_surface)
                except pygame.error as exc:
                    print(f"[Viewport] Warning: scaled buffer convert failed: {exc}")
            self._scaled_buf_size = size
        return self._scaled_buf

    def window_to_virtual(self, pos):
        """
        Map OS window coordinates `(wx, wy)` -> `(vx, vy, inside)`.
        - `inside` is True iff `(wx, wy)` falls inside the active `viewport_rect`
          (False when clicking inside letterbox bars or while minimized).
        - `(vx, vy)` is always safely clamped to `[0, base_w - 1] x [0, base_h - 1]`.
        """
        if pos is None or len(pos) < 2:
            return (self.base_w // 2, self.base_h // 2, False)

        wx = float(pos[0])
        wy = float(pos[1])
        vp = self.viewport_rect

        if self.minimized or vp.width <= 0 or vp.height <= 0 or self.scale_x <= 0.0 or self.scale_y <= 0.0:
            return (self.base_w // 2, self.base_h // 2, False)

        inside = (vp.left <= wx < vp.right) and (vp.top <= wy < vp.bottom)
        vx_f = (wx - vp.left) / self.scale_x
        vy_f = (wy - vp.top) / self.scale_y
        vx = max(0, min(self.base_w - 1, int(round(vx_f))))
        vy = max(0, min(self.base_h - 1, int(round(vy_f))))
        return (vx, vy, inside)

    def virtual_to_window(self, pos):
        """Inverse helper (useful for diagnostics & automated coordinate tests)."""
        vp = self.viewport_rect
        wx = vp.left + float(pos[0]) * self.scale_x
        wy = vp.top + float(pos[1]) * self.scale_y
        return (int(round(wx)), int(round(wy)))

    def present(self, virtual_surface: pygame.Surface, window_surface: pygame.Surface):
        """
        Scale and blit `virtual_surface` (fixed base_w x base_h) onto `window_surface`
        using NEAREST-neighbor `pygame.transform.scale` and cached destination buffer.
        Returns True if a frame was presented, False if safely skipped (minimized/tiny).
        """
        if window_surface is None or virtual_surface is None:
            return False

        cur_w, cur_h = window_surface.get_size()
        if cur_w < MIN_PRESENT_DIM or cur_h < MIN_PRESENT_DIM:
            self.minimized = True
            return False

        if self.minimized or cur_w != self.win_w or cur_h != self.win_h:
            self.update_window_size(cur_w, cur_h)

        if self.minimized:
            return False

        vp = self.viewport_rect
        has_bars = vp.left > 0 or vp.top > 0 or vp.width < cur_w or vp.height < cur_h
        if has_bars:
            window_surface.fill(self.letterbox_color)

        if vp.width == self.base_w and vp.height == self.base_h:
            window_surface.blit(virtual_surface, vp.topleft)
            return True

        buf = self._ensure_scaled_buffer(vp.width, vp.height, virtual_surface)
        pygame.transform.scale(virtual_surface, (vp.width, vp.height), buf)
        window_surface.blit(buf, vp.topleft)
        return True
