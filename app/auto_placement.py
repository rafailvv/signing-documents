from uuid import uuid4

from .models import (
    BoundingBox,
    ImageOverlay,
    PageAnalysis,
    PageSize,
    Placement,
    ProcessingOptions,
    SignatureTarget,
)


POINTS_PER_MM = 72 / 25.4
STAMP_MIN_SIZE_POINTS = 35 * POINTS_PER_MM
STAMP_SIZE_POINTS = 40 * POINTS_PER_MM


def create_auto_placements(
    analyses: list[PageAnalysis],
    options: ProcessingOptions,
) -> list[Placement]:
    placements: list[Placement] = []
    analyses_by_page = {analysis.page_number: analysis for analysis in analyses}

    for candidate in select_auto_targets(analyses):
        analysis = analyses_by_page[candidate.page_number]
        placement = create_placement_from_target(
            analysis=analysis,
            target=candidate,
            options=options,
        )
        if placement is not None:
            placements.append(placement)

    return placements


def select_auto_targets(analyses: list[PageAnalysis]) -> list[SignatureTarget]:
    """Prefer unambiguous signing zones over incidental matches elsewhere."""
    eligible = [
        candidate
        for analysis in analyses
        for candidate in analysis.candidates
        if candidate.confidence >= 0.7 and candidate.line_bbox is not None
    ]
    unambiguous = [candidate for candidate in eligible if not candidate.warnings]
    return unambiguous or eligible


def create_placement_from_target(
    *,
    analysis: PageAnalysis,
    target: SignatureTarget,
    options: ProcessingOptions,
) -> Placement | None:
    signature = None
    stamp = None

    signature_bbox = calculate_signature_bbox(
        target.line_bbox,
        analysis.page_size,
        anchor=target.anchor,
    )

    if options.place_signature:
        signature = ImageOverlay(enabled=True, bbox=signature_bbox, rotation=0)

    if options.place_stamp:
        stamp_bbox = calculate_stamp_bbox(
            signature_bbox,
            analysis.page_size,
            line_bbox=target.line_bbox,
            anchor=target.anchor,
        )
        stamp = ImageOverlay(enabled=True, bbox=stamp_bbox, rotation=0)

    if signature is None and stamp is None:
        return None

    return Placement(
        placement_id=f"auto_{uuid4().hex}",
        page_number=target.page_number,
        signature=signature,
        stamp=stamp,
        confidence=target.confidence,
        needs_manual_review=bool(target.warnings),
        source="auto",
    )


def calculate_signature_bbox(
    line_bbox: BoundingBox,
    page_size: PageSize,
    *,
    anchor: str | None = None,
) -> BoundingBox:
    line_width = line_bbox.x1 - line_bbox.x0
    if anchor == "подпись" and line_width < 150:
        signature_width = max(line_width * 1.65, 165)
    elif line_width < 150:
        signature_width = max(line_width * 2.05, 225)
    else:
        signature_width = max(line_width * 1.55, 230)
    signature_width = min(signature_width, min(360, page_size.width * 0.62))
    signature_height = signature_width * 0.32
    center_x = (line_bbox.x0 + line_bbox.x1) / 2
    baseline_y = (line_bbox.y0 + line_bbox.y1) / 2

    x0 = center_x - signature_width / 2
    y1 = baseline_y + signature_height * 0.45
    y0 = y1 - signature_height
    return clamped_bbox_from_size(
        x0=x0,
        y0=y0,
        width=signature_width,
        height=signature_height,
        page_size=page_size,
    )


def calculate_stamp_bbox(
    signature_bbox: BoundingBox,
    page_size: PageSize,
    *,
    line_bbox: BoundingBox | None = None,
    anchor: str | None = None,
) -> BoundingBox:
    signature_width = signature_bbox.x1 - signature_bbox.x0
    signature_height = signature_bbox.y1 - signature_bbox.y0
    size = STAMP_MIN_SIZE_POINTS if signature_width < 180 else STAMP_SIZE_POINTS

    anchor_bbox = line_bbox or signature_bbox
    anchor_center_x = (anchor_bbox.x0 + anchor_bbox.x1) / 2
    anchor_center_y = (anchor_bbox.y0 + anchor_bbox.y1) / 2
    line_width = anchor_bbox.x1 - anchor_bbox.x0
    is_short_named_line = (
        anchor in {"Венедиктов", "Венедиктов Р.В.", "Генеральный директор"}
        and line_width < 150
    )
    is_lower_page_signing_line = is_short_named_line and anchor_center_y >= page_size.height * 0.45
    if anchor == "подпись" and signature_width < 180:
        x0 = signature_bbox.x0 - size * 0.18
    elif is_lower_page_signing_line:
        # Orders use a short name line in the lower half of the page. Align the
        # stamp with the left edge of the signature container, as in the approved layout.
        x0 = signature_bbox.x0 - size * 0.04
    elif is_short_named_line:
        x0 = signature_bbox.x0 - size * 0.55
    elif anchor_center_x < page_size.width * 0.42:
        x0 = signature_bbox.x1 - size * 0.35
    else:
        x0 = signature_bbox.x0 + signature_width * 0.08
    if anchor == "подпись" and signature_width < 180:
        overlap_ratio = 0.28
    elif is_lower_page_signing_line:
        overlap_ratio = 0.47
    elif is_short_named_line:
        overlap_ratio = 0.8
    else:
        overlap_ratio = 0.42
    y0 = signature_bbox.y1 - size * overlap_ratio
    return clamped_bbox_from_size(
        x0=x0,
        y0=y0,
        width=size,
        height=size,
        page_size=page_size,
    )


def clamped_bbox_from_size(
    *,
    x0: float,
    y0: float,
    width: float,
    height: float,
    page_size: PageSize,
) -> BoundingBox:
    width = min(width, page_size.width)
    height = min(height, page_size.height)
    x0 = min(max(0, x0), max(0, page_size.width - width))
    y0 = min(max(0, y0), max(0, page_size.height - height))
    return BoundingBox(
        x0=x0,
        y0=y0,
        x1=min(page_size.width, x0 + width),
        y1=min(page_size.height, y0 + height),
    )
