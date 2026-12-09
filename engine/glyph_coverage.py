"""Pick a character by comparing its 4x4 ink coverage with a target tile.

The idea is lifted from Chafa's coverage-error matching and glyphcss's explicit
glyph modes.  The implementation is deliberately local and allocation-free: the
wallpaper needs a small Python selector, not another rendering runtime.
"""

from functools import lru_cache


_ROWS = {
    " ": ("0000", "0000", "0000", "0000"),
    ".": ("0000", "0000", "0000", "0010"),
    "·": ("0000", "0000", "0010", "0000"),
    ":": ("0000", "0010", "0010", "0000"),
    ",": ("0000", "0000", "0010", "0100"),
    "~": ("0000", "0110", "1001", "0000"),
    "≈": ("0110", "1001", "0110", "0000"),
    "≋": ("0110", "1001", "0110", "1001"),
    "=": ("0000", "1111", "0000", "0000"),
    "≡": ("1111", "0000", "1111", "0000"),
    "-": ("0000", "0000", "1111", "0000"),
    "─": ("0000", "0000", "1111", "0000"),
    "|": ("0010", "0010", "0010", "0010"),
    "│": ("0010", "0010", "0010", "0010"),
    "^": ("0001", "0011", "0101", "1001"),
    "v": ("1001", "0101", "0011", "0001"),
    "/": ("1000", "0100", "0010", "0001"),
    "\\": ("0001", "0010", "0100", "1000"),
    "+": ("0000", "0010", "1111", "0010"),
    "*": ("1001", "0110", "0110", "1001"),
    "%": ("1001", "0010", "0100", "1001"),
    "#": ("1010", "1111", "1010", "1111"),
    "@": ("1111", "1101", "1111", "1011"),
    "░": ("1010", "0101", "1010", "0101"),
    "▒": ("1101", "1011", "1101", "1011"),
    "▓": ("1110", "1011", "1111", "1101"),
    "█": ("1111", "1111", "1111", "1111"),
}

MODES = {
    "natural": ("≋", "≈", "~", "·", ":", "/", "\\", "+", "*", "=", "#", "@"),
    "ascii": (".", ":", "+", "*", "%", "#", "@"),
    "shade": ("░", "▒", "▓", "█"),
    "ramp": (" ", ".", ":", "+", "*", "#", "%", "@"),
}


@lru_cache(maxsize=None)
def glyph_mask(char):
    """Return a glyph's 4x4 row-major coverage mask as a 16-bit integer."""
    try:
        rows = _ROWS[char]
    except KeyError as error:
        raise ValueError(f"没有字符 {char!r} 的覆盖模板") from error
    return int("".join(rows), 2)


@lru_cache(maxsize=4096)
def coverage_error(target, char):
    """Return a stable mismatch score; lower is better."""
    mask = glyph_mask(char)
    return ((target ^ mask).bit_count() << 4) + abs(target.bit_count() - mask.bit_count())


def best_glyph(target, mode="natural", candidates=None):
    """Choose the closest character mask for a 16-bit target tile."""
    if type(target) is not int or not 0 <= target < 1 << 16:
        raise ValueError("覆盖模板必须是 16 位整数")
    if candidates is None:
        try:
            candidates = MODES[mode]
        except KeyError as error:
            raise ValueError(f"未知字符模式：{mode}") from error
    else:
        candidates = tuple(candidates)
        if not candidates:
            raise ValueError("字符候选不能为空")
    return min(candidates, key=lambda char: coverage_error(target, char))

