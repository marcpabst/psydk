from psydk.visual.color import rgb
from psydk.visual.geometry import px, cm, Shape, rectangle_rounded
from psydk.visual.stimuli import BaseStimulus
from psydk.visual.renderer import Brush, StrokeStyle


class SliderStimulus(BaseStimulus):
    """Stimulus class for drawing an interactive slider (a knob that moves along a bar).

    The slider is horizontal by default (minimum at the left). With
    ``orientation="vertical"`` the minimum is at the top and the maximum at the bottom.
    The knob can be moved with the mouse or by touch. The value is snapped to
    multiples of ``step`` (starting at ``min_value``).

    Parameters
    ----------
    ctx : object
        Experiment context provided by the psydk framework.
    x : unit, optional
        X position of the left end of the slider (default: ``px(0)``).
    y : unit, optional
        Y position of the top of the slider (default: ``px(0)``).
    width : unit, optional
        Width of the slider's bounding box (default: ``cm(8)``, or ``cm(1)`` if vertical).
        For a horizontal slider this is the bar length, for a vertical one the knob diameter.
    height : unit, optional
        Height of the slider's bounding box (default: ``cm(1)``, or ``cm(8)`` if vertical).
        For a horizontal slider this is the knob diameter, for a vertical one the bar length.
    orientation : str, optional
        ``"horizontal"`` or ``"vertical"`` (default: ``"horizontal"``).
    min_value : float, optional
        Value at the left end of the bar (default: 0).
    max_value : float, optional
        Value at the right end of the bar (default: 1).
    step : float or None, optional
        Step size. If None, the value is continuous (default: None).
    value : float or None, optional
        Initial value. If None, ``min_value`` is used (default: None).
    bar_height : unit, optional
        Thickness of the bar (default: ``cm(0.3)``).
    fill_color : rgba, optional
        Fill color of the bar (default: ``rgb(1, 1, 1)``).
    filled_color : rgba, optional
        Fill color of the part of the bar left of the knob (default: ``rgb(0.6, 0.6, 0.6)``).
    knob_color : rgba, optional
        Fill color of the knob in its normal state (default: ``rgb(1, 1, 1)``).
    knob_color_hovered : rgba, optional
        Fill color of the knob when hovered (default: ``rgb(0.8, 0.8, 0.8)``).
    knob_color_pressed : rgba, optional
        Fill color of the knob while dragged (default: ``rgb(0.6, 0.6, 0.6)``).
    stroke_color : rgba, optional
        Color of the outlines (default: ``rgb(0, 0, 0, 1)``).
    stroke_width : unit, optional
        Width of the outlines (default: ``px(5)``).
    """

    def __init__(self, ctx, x=px(0), y=px(0),
        width=None, height=None, orientation="horizontal",
        min_value=0.0, max_value=1.0, step=None, value=None,
        bar_height=cm(0.3),
        fill_color=rgb(1, 1, 1),
        filled_color=rgb(0.6, 0.6, 0.6),
        knob_color=rgb(1, 1, 1),
        knob_color_hovered=rgb(0.8, 0.8, 0.8),
        knob_color_pressed=rgb(0.6, 0.6, 0.6),
        stroke_color=rgb(0, 0, 0, 1),
        stroke_width=px(5)):
        if orientation not in ("horizontal", "vertical"):
            raise ValueError('orientation must be "horizontal" or "vertical"')
        self.vertical = orientation == "vertical"
        if width is None:
            width = cm(1) if self.vertical else cm(8)
        if height is None:
            height = cm(8) if self.vertical else cm(1)
        if max_value <= min_value:
            raise ValueError("max_value must be greater than min_value")
        if step is not None and step <= 0:
            raise ValueError("step must be positive")

        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.min_value = min_value
        self.max_value = max_value
        self.step = step
        self.bar_height = bar_height
        self.fill_color = fill_color
        self.filled_color = filled_color
        self.knob_color = knob_color
        self.knob_color_hovered = knob_color_hovered
        self.knob_color_pressed = knob_color_pressed
        self.stroke_color = stroke_color
        self.stroke_width = stroke_width

        self.value = self._snap(min_value if value is None else value)
        self.click_status = "normal"  # "normal", "hovered" or "pressed" (dragging)
        self.change_handlers = []
        self._touch_id = None
        self._geometry = None  # (x, y, width, height) in px, updated in draw()

    # -- value handling ----------------------------------------------------

    def _snap(self, value):
        value = min(max(value, self.min_value), self.max_value)
        if self.step is not None:
            n = round((value - self.min_value) / self.step)
            value = self.min_value + n * self.step
            # the last step may not land on max_value; never exceed it
            if value > self.max_value:
                value -= self.step
            value = min(max(value, self.min_value), self.max_value)
        return value

    def set_value(self, value):
        """Set the value (clamped and snapped to the step size)."""
        value = self._snap(value)
        if value != self.value:
            self.value = value
            for handler in self.change_handlers:
                handler(value)

    def get_value(self):
        return self.value

    def add_change_handler(self, handler):
        """Register a function that is called with the new value whenever it changes."""
        self.change_handlers.append(handler)

    # -- geometry ----------------------------------------------------------

    def _axes(self, geometry):
        """Return (start, length, cross_start, thickness) along / across the slider axis, in px."""
        gx, gy, gw, gh = geometry
        if self.vertical:
            return gy, gh, gx, gw
        return gx, gw, gy, gh

    def _knob_center(self, geometry):
        """Position of the knob centre along the slider axis, in px."""
        start, length, _, thickness = self._axes(geometry)
        radius = thickness / 2.0
        frac = (self.value - self.min_value) / (self.max_value - self.min_value)
        return start + radius + frac * (length - 2 * radius)

    def _value_at(self, position):
        start, length, _, thickness = self._axes(self._geometry)
        radius = thickness / 2.0
        track = length - 2 * radius
        if track <= 0:
            return self.min_value
        frac = (position[1 if self.vertical else 0] - start - radius) / track
        return self.min_value + frac * (self.max_value - self.min_value)

    def contains_point(self, point, window_state):
        if self._geometry is None:
            return False
        gx, gy, gw, gh = self._geometry
        return gx <= point[0] <= gx + gw and gy <= point[1] <= gy + gh

    def _on_knob(self, point):
        if self._geometry is None:
            return False
        _, _, cross_start, thickness = self._axes(self._geometry)
        along = self._knob_center(self._geometry)
        across = cross_start + thickness / 2.0
        cx, cy = (across, along) if self.vertical else (along, across)
        dx = point[0] - cx
        dy = point[1] - cy
        return dx * dx + dy * dy <= (thickness / 2.0) ** 2

    # -- drawing -----------------------------------------------------------

    def draw(self, scene, window_state):
        gx = self.x.to_px(window_state)
        gy = self.y.to_px(window_state)
        gw = self.width.to_px(window_state)
        gh = self.height.to_px(window_state)
        bar_h = self.bar_height.to_px(window_state)
        self._geometry = (gx, gy, gw, gh)

        stroke_brush = Brush.solid(self.stroke_color, window_state)
        stroke_options = StrokeStyle(self.stroke_width, window_state)

        if self.click_status == "pressed":
            knob_fill = self.knob_color_pressed
        elif self.click_status == "hovered":
            knob_fill = self.knob_color_hovered
        else:
            knob_fill = self.knob_color

        start, length, cross_start, thickness = self._axes(self._geometry)
        radius = thickness / 2.0
        knob_pos = self._knob_center(self._geometry)
        bar_cross = cross_start + (thickness - bar_h) / 2.0
        bar_r = px(bar_h / 2.0)

        def bar_shape(bar_length):
            if self.vertical:
                return rectangle_rounded(px(bar_h), px(bar_length), x=px(bar_cross), y=px(start),
                                               radius_x=bar_r, radius_y=bar_r)
            return rectangle_rounded(px(bar_length), px(bar_h), x=px(start), y=px(bar_cross),
                                           radius_x=bar_r, radius_y=bar_r)

        # bar (background)
        bar = bar_shape(length)
        scene.draw_shape_filled(window_state, bar, Brush.solid(self.fill_color, window_state))

        # filled part of the bar, up to the knob
        filled_len = knob_pos - start
        if filled_len > bar_h:
            scene.draw_shape_filled(window_state, bar_shape(filled_len), Brush.solid(self.filled_color, window_state))
        scene.draw_shape_stroked(window_state, bar, stroke_brush, stroke_options)

        # knob
        across = cross_start + radius
        kx, ky = (across, knob_pos) if self.vertical else (knob_pos, across)
        knob = Shape.circle(px(radius), x=px(kx), y=px(ky))
        scene.draw_shape_filled(window_state, knob, Brush.solid(knob_fill, window_state))
        scene.draw_shape_stroked(window_state, knob, stroke_brush, stroke_options)

    # -- events ------------------------------------------------------------

    def _begin_drag(self, position):
        self.click_status = "pressed"
        self.set_value(self._value_at(position))

    def dispatch_event(self, event, window_state):
        kind = event.kind
        if kind == "cursor_moved":
            if self.click_status == "pressed" and self._touch_id is None:
                self.set_value(self._value_at(event.position))
            elif self.click_status != "pressed":
                self.click_status = "hovered" if self._on_knob(event.position) else "normal"
        elif kind == "mouse_button_press":
            # a touch also emits a (synthetic) button press after touch_start; ignore it
            if self._touch_id is None and self.contains_point(event.position, window_state):
                self._begin_drag(event.position)
        elif kind == "mouse_button_release":
            if self.click_status == "pressed" and self._touch_id is None:
                self.click_status = "hovered" if self._on_knob(event.position) else "normal"
        elif kind == "touch_start":
            if self._touch_id is None and self.contains_point(event.position, window_state):
                self._touch_id = event.id
                self._begin_drag(event.position)
        elif kind == "touch_move":
            if self.click_status == "pressed" and self._touch_id is not None and event.id == self._touch_id:
                self.set_value(self._value_at(event.position))
        elif kind in ("touch_end", "touch_cancel"):
            if self._touch_id is not None and event.id == self._touch_id:
                self._touch_id = None
                self.click_status = "normal"

        return False
