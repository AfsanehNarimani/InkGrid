"""Local stroke rendering. Coordinates follow pen movement in a 10 by 16 box."""

import itertools

import cv2
import numpy as np

PATHS = {
    "0": [[(4, 9), (5, 8), (6, 9), (5, 10), (4, 9), (5, 9)]],
    "1": [[(3, 0), (5, 6), (6, 15)]],
    "2": [[(0, 3), (3, 7), (4, 15)], [(3, 7), (7, 6), (9, 2)]],
    "3": [[(0, 3), (2, 7), (3, 15)], [(2, 7), (5, 6), (5, 2), (6, 6), (9, 5), (10, 1)]],
    "4": [[(6, 0), (2, 3), (3, 6), (7, 7), (10, 5), (6, 8), (1, 9), (5, 15)]],
    "5": [[(5, 2), (1, 8), (0, 12), (2, 14), (5, 12), (8, 14), (10, 11), (9, 7), (5, 2)]],
    "6": [[(8, 5), (6, 2), (3, 2), (1, 5), (3, 7), (8, 6), (10, 4), (2, 15)]],
    "7": [[(0, 2), (5, 15), (10, 2)]],
    "8": [[(0, 15), (5, 2), (10, 15)]],
    "9": [[(8, 6), (6, 2), (3, 2), (1, 5), (2, 8), (5, 8), (8, 5), (9, 15)]],
    "I": [[(4, 1), (4, 15)], [(1, 1), (7, 1)], [(1, 15), (7, 15)]],
    "R": [[(1, 15), (1, 1), (7, 1), (9, 4), (7, 7), (1, 8), (10, 15)]],
}
# RGB paper, RGB ink, pen width, shape jitter, spacing, slant
STYLES = [
    ((246, 247, 247), (20, 58, 158), 1, 0.25, 14, 0),
    ((250, 227, 186), (32, 28, 24), 1, 0.45, 12, 0.04),
    ((255, 235, 105), (24, 63, 167), 1.2, 1, 14, -0.12),
    ((186, 150, 108), (24, 22, 22), 2, 0.65, 15, 0.07),
    ((187, 185, 177), (99, 96, 92), 0.78, 0.65, 14, 0),
    ((247, 241, 234), (183, 32, 42), 1, 0.55, 13, 0.27),
    ((218, 231, 236), (17, 22, 28), 1.9, 0.8, 16, -0.05),
    ((224, 216, 198), (28, 54, 132), 1.1, 1.15, 13, 0.16),
    ((234, 235, 241), (39, 55, 142), 1.15, 0.65, 12.5, -0.1),
]


def strokes(mask, line, center, style, rng):
    _, _, width, jitter, spacing, lean = STYLES[style]
    n = len(mask)
    scale = (
        n * rng.uniform(0.72, 0.86) / (len(line.replace(" ", "")) * spacing + line.count(" ") * 7)
    )
    height = scale * [1, 0.78, 1.38, 1.14, 1, 1.17, 1.21, 1.15, 0.96][style]
    x = n * 0.5 - scale * (len(line.replace(" ", "")) * spacing + line.count(" ") * 7) / 2
    for char in line:
        if char == " ":
            x += scale * rng.uniform(5, 9)
            continue
        baseline = center + height * rng.normal(0, jitter * 1.35)
        h = height * rng.uniform(0.9, 1.1)
        slope = lean + rng.normal(0, 0.05 * jitter)
        for path in PATHS[char]:
            pts = np.array(path, float)
            pts += rng.normal(0, jitter * 0.45, pts.shape)
            for _ in range(2):
                a, b = pts[:-1], pts[1:]
                pts = np.vstack(
                    [
                        pts[0],
                        np.stack([0.76 * a + 0.24 * b, 0.24 * a + 0.76 * b], 1).reshape(-1, 2),
                        pts[-1],
                    ]
                )
            pts[:, 0] = x + scale * (pts[:, 0] + slope * (8 - pts[:, 1]))
            pts[:, 1] = baseline + h * (pts[:, 1] - 8)
            pts += rng.normal(0, scale * (0.18 if style == 4 else 0.06), pts.shape)
            for a, b in itertools.pairwise(pts):
                cv2.line(
                    mask,
                    tuple(a.astype(int)),
                    tuple(b.astype(int)),
                    255,
                    max(1, round(scale * width * rng.uniform(0.8, 1.2))),
                    cv2.LINE_AA,
                )
        x += scale * (spacing + rng.uniform(-1, 1))


def render(lines, style, seed, size, angle):
    rng = np.random.default_rng(seed)
    paper, ink = STYLES[style][:2]
    n = 1536
    mask = np.zeros((n, n), np.uint8)
    for line, y in zip(lines, [0.5] if len(lines) == 1 else [0.417, 0.583], strict=False):
        strokes(mask, line, n * y, style, rng)
    canvas = np.full((n, n, 3), paper, np.float32)
    if style == 1:
        for y in range(0, n, 98):
            cv2.line(canvas, (0, y), (n, y), (166, 164, 159), 2)
    if style == 3:
        canvas += rng.normal(0, 3, (1, n, 1)).astype("f")
    alpha = mask.astype("f")[:, :, None] / 255
    canvas += (np.array(ink, dtype="f") - canvas) * alpha
    corners = np.float32([[0, 0], [n, 0], [n, n], [0, n]])
    dst = cv2.transform(corners[None], cv2.getRotationMatrix2D((n / 2, n / 2), angle, 1))[0]
    dst += rng.uniform(-0.043, 0.043, (4, 2)) * n
    matrix = cv2.getPerspectiveTransform(corners, dst * (size / n))
    # Fit the projected ink box inside a 7% margin, including tilted two-line samples.
    left, top, w, h = cv2.boundingRect(mask)
    box = np.float32([[left, top], [left + w, top], [left + w, top + h], [left, top + h]])
    projected = cv2.perspectiveTransform(box[None], matrix)[0]
    factor = min(1.0, 0.43 * size / np.abs(projected - size / 2).max())
    offset = size * (1 - factor) / 2
    matrix = np.array([[factor, 0, offset], [0, factor, offset], [0, 0, 1]]) @ matrix
    canvas = cv2.warpPerspective(canvas, matrix, (size, size), borderMode=cv2.BORDER_REPLICATE)
    y, x = np.mgrid[-1 : 1 : complex(size), -1 : 1 : complex(size)].astype("f")
    light = (
        1 + x * rng.uniform(-0.16, 0.16) + y * rng.uniform(-0.12, 0.12) - 0.045 * (x * x + y * y)
    )
    if style in (2, 4, 5, 7):
        light -= 0.23 / (
            1 + np.exp(np.clip((x + 0.48 * y + 0.55) * (65 if style == 2 else 6), -50, 50))
        )
    if style == 6:
        light += 0.25 * np.exp(-30 * ((x - 0.3) ** 2 + (y + 0.6) ** 2))
    if style == 4:
        for _ in range(24):
            d = x * rng.uniform(-1, 1) + y + rng.uniform(-1, 1)
            light += 0.085 * np.sign(d) * np.exp(-45 * abs(d))
    noise = rng.normal(0, [3, 4, 3, 10, 8, 4, 2, 12, 3][style], x.shape).astype("f")
    canvas = canvas * light[:, :, None] + noise[:, :, None]
    return cv2.GaussianBlur(canvas, (5, 5), rng.uniform(0.32, 0.85)).clip(0, 255).astype("uint8")
