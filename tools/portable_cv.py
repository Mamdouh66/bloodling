"""OpenCV's portable code for two steps, where its code for ARM processors rounds in another way."""
import cv2
import numpy as np

opencv_resize, opencv_warp = cv2.resize, cv2.warpPerspective


def warp(image, matrix, size, **how):
    """With 32-bit floats, OpenCV has the same code for all processors."""
    return np.clip(np.rint(opencv_warp(image.astype(np.float32), matrix, size, **how)), 0, 255).astype(np.uint8)


def weights(size, to, across):
    place = ((np.arange(to) + 0.5) * (1 / (to / size)) - 0.5).astype(np.float32)
    first = np.floor(place).astype(int)
    part = place - first.astype(np.float32)
    if across:
        part[(first < 0) | (first >= size - 1)] = 0
    both = [np.rint(v * np.float32(2048)).astype(int) for v in (np.float32(1) - part, part)]
    return np.clip(first, 0, size - 1), np.clip(first + 1, 0, size - 1), *both


def resize(image, size):
    """INTER_LINEAR in numpy."""
    width, height = size
    if image.shape[:2] == (height, width):
        return image.copy()
    if image.shape[:2] == (2 * height, 2 * width):
        return opencv_resize(image, size, interpolation=cv2.INTER_AREA)
    left, right, a, b = weights(image.shape[1], width, True)
    top, bottom, c, d = weights(image.shape[0], height, False)
    lines = (image[:, left].astype(int) * a[None, :, None] + image[:, right].astype(int) * b[None, :, None]) >> 4
    mixed = ((c[:, None, None] * lines[top]) >> 16) + ((d[:, None, None] * lines[bottom]) >> 16)
    return ((mixed + 2) >> 2).astype(np.uint8)
