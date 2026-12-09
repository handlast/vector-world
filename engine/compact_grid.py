"""Packed truecolor character grid used by the renderer."""

from array import array


class CompactGrid:
    """Packed truecolor grid with per-cell depth for stable compositing."""
    __slots__ = (
        "cols", "rows", "size", "_chars", "_colors", "_depth",
        "_base_chars", "_base_colors", "_base_alpha", "_base_offset",
        "_under_chars", "_under_colors", "_alpha", "_under_alpha",
        "_offset", "_under_offset", "_blank", "_blank_colors", "_blank_depth",
        "_multi", "_bg_colors", "_bg_alpha", "_color_cache", "palette",
    )

    def __init__(self, cols, rows, palette=None):
        self.cols, self.rows = cols, rows
        self.size = cols * rows
        self._blank = array("u", " " * self.size)
        self._chars = array("u", self._blank)
        self._colors = array("I", [0]) * self.size
        self._depth = bytearray(self.size)
        self._base_chars = array("u", self._blank)
        self._base_colors = array("I", [0]) * self.size
        self._base_alpha = bytearray(self.size)
        self._base_offset = bytearray(self.size)
        self._under_chars = array("u", self._blank)
        self._under_colors = array("I", [0]) * self.size
        self._alpha = bytearray(self.size)
        self._under_alpha = bytearray(self.size)
        self._offset = bytearray(self.size)
        self._under_offset = bytearray(self.size)
        self._blank_colors = array("I", [0]) * self.size
        self._blank_depth = bytearray(self.size)
        self._bg_colors = array("I", [0]) * self.size
        self._bg_alpha = bytearray(self.size)
        self._multi = {}
        self._color_cache = {}
        self.palette = palette or {}

    def clear(self):
        self._chars[:] = self._blank
        self._colors[:] = self._blank_colors
        self._depth[:] = self._blank_depth
        self._base_chars[:] = self._blank
        self._base_colors[:] = self._blank_colors
        self._base_alpha[:] = self._blank_depth
        self._base_offset[:] = self._blank_depth
        self._under_chars[:] = self._blank
        self._under_colors[:] = self._blank_colors
        self._alpha[:] = self._blank_depth
        self._under_alpha[:] = self._blank_depth
        self._offset[:] = self._blank_depth
        self._under_offset[:] = self._blank_depth
        self._bg_colors[:] = self._blank_colors
        self._bg_alpha[:] = self._blank_depth
        self._multi.clear()

    def get(self, x, y):
        return self._chars[y * self.cols + x]

    def get_color(self, x, y):
        return self._colors[y * self.cols + x]

    def get_depth(self, x, y):
        return self._depth[y * self.cols + x]

    def _resolve_color(self, level):
        if isinstance(level, int):
            return level
        cached = self._color_cache.get(level)
        if cached is not None:
            return cached
        if isinstance(level, str) and level.startswith("#"):
            value = level.lstrip("#")
            r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
            color = r | (g << 8) | (b << 16)
            self._color_cache[level] = color
            return color
        try:
            color = self.palette.get(str(level), 0x00FFFFFF)
        except AttributeError:
            color = 0x00FFFFFF
        self._color_cache[level] = color
        return color

    def put(self, x, y, char, level):
        if 0 <= x < self.cols and 0 <= y < self.rows:
            index = y * self.cols + x
            self._multi.pop(index, None)
            self._chars[index] = char
            self._colors[index] = self._resolve_color(level)
            self._under_chars[index] = " "
            self._base_chars[index] = " "
            self._alpha[index] = 255
            self._offset[index] = 0
            self._depth[index] = 0

    def put_color(self, x, y, char, color):
        if 0 <= x < self.cols and 0 <= y < self.rows:
            index = y * self.cols + x
            self._multi.pop(index, None)
            self._chars[index] = char
            self._colors[index] = int(color)
            self._under_chars[index] = " "
            self._base_chars[index] = " "
            self._alpha[index] = 255
            self._offset[index] = 0
            self._depth[index] = 0

    def put_layered(self, x, y, char, color, depth, alpha=255, offset=0):
        if 0 <= x < self.cols and 0 <= y < self.rows:
            index = y * self.cols + x
            if depth < self._depth[index]:
                return
            if index in self._multi:
                self._multi[index].append((char, int(color), alpha, offset))
            if alpha < 255 and self._chars[index] != " ":
                self._base_chars[index] = self._under_chars[index]
                self._base_colors[index] = self._under_colors[index]
                self._base_alpha[index] = self._under_alpha[index]
                self._base_offset[index] = self._under_offset[index]
                self._under_chars[index] = self._chars[index]
                self._under_colors[index] = self._colors[index]
                self._under_alpha[index] = self._alpha[index]
                self._under_offset[index] = self._offset[index]
            else:
                self._under_chars[index] = " "
                self._base_chars[index] = " "
            self._chars[index] = char
            self._colors[index] = int(color)
            self._depth[index] = min(255, depth)
            self._alpha[index] = max(0, min(255, alpha))
            self._offset[index] = offset

    def put_authored(self, x, y, char, color, depth, alpha, offset):
        if not (0 <= x < self.cols and 0 <= y < self.rows) or alpha <= 0:
            return
        index = y * self.cols + x
        if depth < self._depth[index]:
            return
        color = int(color)
        stack = self._multi.get(index)
        if stack is not None:
            stack.append((char, color, alpha, offset))
        elif self._base_chars[index] != " ":
            self._multi[index] = [
                (
                    self._base_chars[index],
                    self._base_colors[index],
                    self._base_alpha[index],
                    self._base_offset[index],
                ),
                (
                    self._under_chars[index],
                    self._under_colors[index],
                    self._under_alpha[index],
                    self._under_offset[index],
                ),
                (
                    self._chars[index],
                    self._colors[index],
                    self._alpha[index],
                    self._offset[index],
                ),
                (char, color, alpha, offset),
            ]
        else:
            self._base_chars[index] = self._under_chars[index]
            self._base_colors[index] = self._under_colors[index]
            self._base_alpha[index] = self._under_alpha[index]
            self._base_offset[index] = self._under_offset[index]
            self._under_chars[index] = self._chars[index]
            self._under_colors[index] = self._colors[index]
            self._under_alpha[index] = self._alpha[index]
            self._under_offset[index] = self._offset[index]
        self._chars[index] = char
        self._colors[index] = color
        self._depth[index] = 255 if depth > 255 else depth
        self._alpha[index] = 255 if alpha > 255 else alpha
        self._offset[index] = offset

    def put_authored_batch(
        self,
        xs,
        ys,
        chars,
        colors,
        depths,
        alphas,
        offsets=None,
    ):
        """Apply an ordered run of z-buffered cells with one dispatch."""
        if offsets is None:
            offsets = (0,) * len(xs)
        columns = self.cols
        rows = self.rows
        depth_buffer = self._depth
        grid_chars = self._chars
        grid_colors = self._colors
        grid_alphas = self._alpha
        grid_offsets = self._offset
        base_chars = self._base_chars
        base_colors = self._base_colors
        base_alphas = self._base_alpha
        base_offsets = self._base_offset
        under_chars = self._under_chars
        under_colors = self._under_colors
        under_alphas = self._under_alpha
        under_offsets = self._under_offset
        multi = self._multi
        for x, y, char, color, depth, alpha, offset in zip(
            xs,
            ys,
            chars,
            colors,
            depths,
            alphas,
            offsets,
        ):
            if not (0 <= x < columns and 0 <= y < rows) or alpha <= 0:
                continue
            index = y * columns + x
            if depth < depth_buffer[index]:
                continue
            color = int(color)
            stack = multi.get(index)
            if stack is not None:
                stack.append((char, color, alpha, offset))
            elif base_chars[index] != " ":
                multi[index] = [
                    (
                        base_chars[index],
                        base_colors[index],
                        base_alphas[index],
                        base_offsets[index],
                    ),
                    (
                        under_chars[index],
                        under_colors[index],
                        under_alphas[index],
                        under_offsets[index],
                    ),
                    (
                        grid_chars[index],
                        grid_colors[index],
                        grid_alphas[index],
                        grid_offsets[index],
                    ),
                    (char, color, alpha, offset),
                ]
            else:
                base_chars[index] = under_chars[index]
                base_colors[index] = under_colors[index]
                base_alphas[index] = under_alphas[index]
                base_offsets[index] = under_offsets[index]
                under_chars[index] = grid_chars[index]
                under_colors[index] = grid_colors[index]
                under_alphas[index] = grid_alphas[index]
                under_offsets[index] = grid_offsets[index]
            grid_chars[index] = char
            grid_colors[index] = color
            depth_buffer[index] = 255 if depth > 255 else depth
            grid_alphas[index] = 255 if alpha > 255 else alpha
            grid_offsets[index] = offset

    def text(self, x, y, text, level):
        for offset, char in enumerate(text):
            if char != " ":
                self.put(x + offset, y, char, level)

    def erase(self, x0, y0, x1, y1):
        for y in range(max(0, y0), min(self.rows, y1)):
            start = y * self.cols
            for x in range(max(0, x0), min(self.cols, x1)):
                self._multi.pop(start + x, None)
                self._chars[start + x] = " "
                self._colors[start + x] = 0
                self._depth[start + x] = 0
                self._under_chars[start + x] = " "
                self._base_chars[start + x] = " "
                self._alpha[start + x] = 0
                self._offset[start + x] = 0
                self._bg_colors[start + x] = 0
                self._bg_alpha[start + x] = 0

    def out(self):
        chars, colors = [], []
        for y in range(self.rows):
            start, end = y * self.cols, (y + 1) * self.cols
            chars.append("".join(self._chars[start:end]))
            colors.append(self._colors[start:end])
        return chars, colors
