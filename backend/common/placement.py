"""Where a watermark goes on a page. Shared by text and image watermarks."""
MARGIN = 24  # Points kept clear at every page edge.


def fit_scale(rect, box_width: float, box_height: float) -> float:
    """Shrink factor (at most 1) that keeps a rotated watermark inside the margins."""
    return min(1, (rect.width - MARGIN * 2) / max(box_width, 1), (rect.height - MARGIN * 2) / max(box_height, 1))


def centre(rect, box_width: float, box_height: float, settings) -> tuple[float, float]:
    """Centre of the watermark's bounding box, always inside the page margins.

    Presets name a side or corner of the page; ``custom`` uses page-relative
    percentages and is clamped so the rotated box never crosses the margin.
    """
    left, right = MARGIN + box_width / 2, rect.width - MARGIN - box_width / 2
    top, bottom = MARGIN + box_height / 2, rect.height - MARGIN - box_height / 2
    position = settings.position
    if position == 'custom':
        x, y = rect.width * settings.position_x / 100, rect.height * settings.position_y / 100
    else:
        x = left if position in ('left', 'top_left', 'bottom_left') else right if position in ('right', 'top_right', 'bottom_right') else rect.width / 2
        y = top if position in ('top', 'top_left', 'top_right') else bottom if position in ('bottom', 'bottom_left', 'bottom_right') else rect.height / 2
    return max(left, min(right, x)), max(top, min(bottom, y))
