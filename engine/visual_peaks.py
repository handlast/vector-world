"""Luminance measurements on the final sRGB player canvas, not a difference mask."""

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

# Fixed measurement convention. These are signal thresholds, not a human vision model.
PROMINENCE = 0.08
MIN_Y = 0.5


def relative_luminance(rgba, width, height):
    rgb = np.frombuffer(rgba, np.uint8).reshape(height, width, 4)[..., :3] / 255.0
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    return linear @ np.array([0.2126, 0.7152, 0.0722])


def contrast(high, low):
    return round(float((high - low) / (high + low)), 4) if high + low else None


def measure_peaks(on, off, mask, width, height):
    # Use only the extent of the independent projection to locate the strip.
    # Never mask its gaps or count geometry components as photometric peaks.
    y, x = np.nonzero(np.frombuffer(mask, np.uint8).reshape(height, width))
    if not x.size:
        return None
    vertical = np.ptp(y) > np.ptp(x)
    if vertical:
        x, y = y, x
    start, stop = int(x.min()), int(x.max()) + 1
    top, bottom = int(y.min()), int(y.max()) + 1
    if stop - start < max(8, 2 * (bottom - top)):
        return None

    def profile(buf):
        image = relative_luminance(buf, width, height)
        strip = (image.T if vertical else image)[top:bottom]
        # Follow bright cores across a staggered row without fitting one line per piece.
        return gaussian_filter1d(np.percentile(strip, 90, axis=0), sigma=1.0)

    light, background = profile(on), profile(off)
    indices, props = find_peaks(light, height=MIN_Y, prominence=PROMINENCE, distance=3)
    prominences = dict(zip(indices, props["prominences"]))
    # OFF is only a background veto. All reported levels are from ON.
    indices = [int(i) for i in indices if start <= i < stop and light[i] - background[i] >= PROMINENCE]
    valleys = []
    for left, right in zip(indices, indices[1:]):
        at = left + int(np.argmin(light[left : right + 1]))
        low, high = light[at], min(light[left], light[right])
        valleys.append(
            dict(
                at=at,
                luminance=round(float(low), 4),
                drop=round(float(high - low), 4),
                separated=bool(high - low >= PROMINENCE),
                michelson=contrast(high, low),
            )
        )
    low, high = np.percentile(light[start:stop], [5, 95])
    return dict(
        source="canvas_srgb_on",
        axis="y" if vertical else "x",
        span=[start, stop],
        cross_span=[top, bottom],
        min_prominence=PROMINENCE,
        min_luminance=MIN_Y,
        luminance_range=[round(float(fn(light[start:stop])), 5) for fn in (np.min, np.max)],
        peak_count=len(indices),
        # Equal-height peaks may share a distant baseline in scipy. Count
        # intervening dips independently, without inferring a human count.
        deep_gaps=sum(v["separated"] for v in valleys),
        peaks=[
            dict(at=i, luminance=round(float(light[i]), 4), prominence=round(float(prominences[i]), 4))
            for i in indices
        ],
        valleys=valleys,
        strip_contrast=contrast(high, low),
        profile=light[start:stop].round(5).tolist(),
    )


def describe_peaks(measurement):
    axis = "纵向" if measurement["axis"] == "y" else "横向"
    valleys = measurement["valleys"]
    prominences = [p["prominence"] for p in measurement["peaks"] if "prominence" in p]
    extent = ""
    if prominences:
        extent = f"实测范围{min(prominences):.4f}～{max(prominences):.4f}。"
    pairs = "、".join(f"{v['drop']:.3f}/{v['michelson']:.3f}" for v in valleys[:24])
    if len(valleys) > 24:
        pairs += "…"
    return (
        f"最终画面{axis}亮度剖面范围{measurement['luminance_range']}（0黑，1白），"
        f"测得{measurement['peak_count']}个候选亮峰（相对亮度≥{MIN_Y}，整条剖面突出度≥{PROMINENCE}）。"
        f"{extent}等高峰可共用远处低谷，分隔程度另看相邻两峰之间的谷底。"
        f"相邻峰间落差≥{PROMINENCE}的间隔共{measurement['deep_gaps']}个。"
        + (f"相邻峰间落差/局部米歇尔逊对比度依次为{pairs}。" if valleys else "无可比较的相邻峰对。")
        + f"目标区剖面对比度（P95、P5）为{measurement['strip_contrast']}。"
    )
