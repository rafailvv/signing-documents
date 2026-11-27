import fitz

from app.auto_placement import (
    STAMP_SIZE_POINTS,
    calculate_signature_bbox,
    calculate_stamp_bbox,
    create_auto_placements,
)
from app.local_analysis import analyze_pdf
from app.models import BoundingBox, PageAnalysis, PageSize, ProcessingOptions, SignatureTarget
from app.pdf_export import find_unicode_font
from tests.pdf_factory import make_signature_pdf_bytes


def test_signature_bbox_scales_from_line_width():
    page_size = PageSize(width=595, height=842)
    line = BoundingBox(x0=210, y0=720, x1=430, y1=721)

    bbox = calculate_signature_bbox(line, page_size)

    assert 335 <= bbox.x1 - bbox.x0 <= 350
    assert bbox.y0 < line.y0 < bbox.y1
    assert bbox.x0 >= 0
    assert bbox.x1 <= page_size.width


def test_signature_bbox_is_larger_and_lower_for_short_approval_line():
    page_size = PageSize(width=595, height=842)
    line = BoundingBox(x0=354, y0=208, x1=445, y1=209)

    bbox = calculate_signature_bbox(line, page_size)

    assert bbox.x1 - bbox.x0 >= 225
    assert bbox.y0 < line.y0 < bbox.y1
    assert bbox.y1 - line.y1 > 20


def test_signature_bbox_is_compact_for_explicit_signature_word_line():
    page_size = PageSize(width=595, height=842)
    line = BoundingBox(x0=338, y0=634, x1=430, y1=635)

    bbox = calculate_signature_bbox(line, page_size, anchor="подпись")

    assert 160 <= bbox.x1 - bbox.x0 <= 175
    assert bbox.y0 < line.y0 < bbox.y1
    assert bbox.x0 > 295
    assert bbox.x1 < 475


def test_signature_bbox_clamps_when_line_is_near_left_page_edge():
    page_size = PageSize(width=595.32, height=841.92)
    line = BoundingBox(x0=37.38, y0=633.62, x1=311.05, y1=634.62)

    bbox = calculate_signature_bbox(line, page_size)

    assert bbox.x0 == 0
    assert bbox.x1 <= page_size.width
    assert bbox.y0 < line.y0 < bbox.y1


def test_stamp_bbox_is_40mm_and_overlaps_signature():
    page_size = PageSize(width=595, height=842)
    signature = BoundingBox(x0=330, y0=610, x1=540, y1=690)
    line = BoundingBox(x0=360, y0=650, x1=500, y1=651)

    stamp = calculate_stamp_bbox(signature, page_size, line_bbox=line)

    assert abs((stamp.x1 - stamp.x0) - STAMP_SIZE_POINTS) < 0.01
    assert abs((stamp.y1 - stamp.y0) - STAMP_SIZE_POINTS) < 0.01
    assert signature.x0 < stamp.x0 < signature.x1
    assert signature.x0 < stamp.x1 < signature.x1
    assert stamp.y0 < signature.y1 and stamp.y1 > signature.y0
    assert 40 <= signature.y1 - stamp.y0 <= 55


def test_stamp_moves_right_for_left_side_signature_line():
    page_size = PageSize(width=595, height=842)
    signature = BoundingBox(x0=55, y0=518, x1=220, y1=571)
    line = BoundingBox(x0=92, y0=547, x1=182, y1=548)

    stamp = calculate_stamp_bbox(signature, page_size, line_bbox=line)

    assert signature.x0 < stamp.x0 < signature.x1
    assert stamp.x1 > signature.x1
    assert stamp.y0 < signature.y1 and stamp.y1 > signature.y0
    assert 40 <= signature.y1 - stamp.y0 <= 55


def test_stamp_slightly_overlaps_compact_signature_word_line():
    page_size = PageSize(width=595, height=842)
    line = BoundingBox(x0=338, y0=634, x1=430, y1=635)
    signature = calculate_signature_bbox(line, page_size, anchor="подпись")

    stamp = calculate_stamp_bbox(
        signature,
        page_size,
        line_bbox=line,
        anchor="подпись",
    )

    assert stamp.x0 < signature.x0
    assert stamp.x1 < signature.x1
    assert stamp.x1 > signature.x0
    assert 20 <= signature.y1 - stamp.y0 <= 35


def test_stamp_moves_left_of_short_cover_approval_line():
    page_size = PageSize(width=595, height=842)
    line = BoundingBox(x0=255, y0=249, x1=346, y1=250)
    signature = calculate_signature_bbox(line, page_size, anchor="Венедиктов Р.В.")

    stamp = calculate_stamp_bbox(
        signature,
        page_size,
        line_bbox=line,
        anchor="Венедиктов Р.В.",
    )

    assert stamp.x1 < line.x0
    assert stamp.x1 > signature.x0
    assert stamp.y1 < 310


def test_stamp_matches_approved_order_position_relative_to_signature():
    page_size = PageSize(width=595.2, height=841.92)
    line = BoundingBox(x0=387.30, y0=452.82, x1=464.32, y1=453.82)
    signature = calculate_signature_bbox(
        line,
        page_size,
        anchor="Венедиктов Р.В.",
    )

    stamp = calculate_stamp_bbox(
        signature,
        page_size,
        line_bbox=line,
        anchor="Венедиктов Р.В.",
    )

    assert abs(stamp.x0 - (signature.x0 - 4.54)) < 0.1
    assert abs(stamp.y0 - (signature.y0 + 18.71)) < 0.1
    assert 52 <= signature.y1 - stamp.y0 <= 54


def test_stamp_sits_lower_left_for_written_full_name_signature_line():
    page_size = PageSize(width=595.2, height=841.92)
    line = BoundingBox(x0=201.9, y0=569.4, x1=363.8, y1=570.4)

    signature = calculate_signature_bbox(line, page_size)
    stamp = calculate_stamp_bbox(signature, page_size, line_bbox=line)

    assert signature.x0 < stamp.x0 < signature.x1
    assert signature.x0 < stamp.x1 < signature.x1
    assert stamp.y0 < signature.y1
    assert 40 <= signature.y1 - stamp.y0 <= 55


def test_create_auto_placement_skips_missing_name_even_with_legacy_option(tmp_path):
    pdf_path = tmp_path / "director.pdf"
    pdf_path.write_bytes(
        make_signature_pdf_bytes(
            text="Генеральный директор",
            line=(230, 720, 430, 720),
        )
    )
    analyses = analyze_pdf(pdf_path)

    placements = create_auto_placements(
        analyses,
        ProcessingOptions(
            place_signature=True,
            place_stamp=True,
            add_name_if_missing=True,
        ),
    )

    assert len(placements) == 1
    placement = placements[0]
    assert placement.source == "auto"
    assert placement.signature is not None
    assert placement.stamp is not None
    assert placement.name is None


def test_create_auto_placement_does_not_duplicate_existing_full_name(tmp_path):
    pdf_path = tmp_path / "venediktov.pdf"
    pdf_path.write_bytes(
        make_signature_pdf_bytes(
            text="Венедиктов Р.В.",
            line=(210, 720, 430, 720),
        )
    )
    analyses = analyze_pdf(pdf_path)

    placements = create_auto_placements(
        analyses,
        ProcessingOptions(add_name_if_missing=True),
    )

    assert len(placements) == 1
    assert placements[0].name is None


def test_create_auto_placement_does_not_add_initials_when_full_written_name_exists(tmp_path):
    pdf_path = tmp_path / "full_written_name.pdf"
    pdf_path.write_bytes(
        make_signature_pdf_bytes(
            text="Генеральный директор Венедиктов Рафаил Владимирович",
            line=(210, 720, 430, 720),
        )
    )
    analyses = analyze_pdf(pdf_path)

    placements = create_auto_placements(
        analyses,
        ProcessingOptions(add_name_if_missing=True),
    )

    assert len(placements) == 1
    assert placements[0].name is None


def test_create_auto_placement_uses_lower_signer_line_with_written_full_name(tmp_path):
    pdf_path = tmp_path / "enrollment_order.pdf"
    pdf_path.write_bytes(
        make_signature_pdf_bytes(
            text="/ Венедиктов Рафаил Владимирович",
            text_position=(365, 570),
            line=(202, 570, 364, 570),
            extra_lines=[
                (85, 301, 421, 301),
                (91, 363, 505, 363),
                (85, 465, 194, 465),
            ],
        )
    )
    analyses = analyze_pdf(pdf_path)

    placements = create_auto_placements(
        analyses,
        ProcessingOptions(add_name_if_missing=True),
    )

    assert len(placements) == 1
    placement = placements[0]
    assert placement.name is None
    assert placement.signature is not None
    assert placement.stamp is not None
    assert 145 <= placement.signature.bbox.x0 <= 170
    assert 520 <= placement.signature.bbox.y0 <= 535
    assert placement.signature.bbox.x0 < placement.stamp.bbox.x0 < placement.signature.bbox.x1
    assert 40 <= placement.signature.bbox.y1 - placement.stamp.bbox.y0 <= 55


def test_create_auto_placement_uses_signature_line_not_name_line(tmp_path):
    pdf_path = tmp_path / "income_form.pdf"
    document = fitz.open()
    page = document.new_page(width=595, height=842)
    font_path = find_unicode_font()
    kwargs = {"fontfile": str(font_path), "fontname": "testfont"} if font_path else {}
    page.draw_line((37, 634), (311, 634), width=1)
    page.draw_line((338, 634), (430, 634), width=1)
    page.insert_text((103, 633), "Венедиктов Рафаил Владимирович", fontsize=10, **kwargs)
    page.insert_text((102, 645), "налоговый агент (фамилия, имя, отчество)", fontsize=8, **kwargs)
    page.insert_text((369, 644), "(подпись)", fontsize=8, **kwargs)
    document.save(pdf_path)
    document.close()

    placements = create_auto_placements(
        analyze_pdf(pdf_path),
        ProcessingOptions(add_name_if_missing=True),
    )

    assert len(placements) == 1
    placement = placements[0]
    assert placement.name is None
    assert placement.signature is not None
    assert placement.stamp is not None
    assert placement.signature.bbox.x0 > 250
    assert placement.signature.bbox.x1 < 480
    assert placement.stamp.bbox.x0 > 280
    assert placement.stamp.bbox.x0 < placement.signature.bbox.x1


def test_create_auto_placement_respects_signature_and_stamp_options(tmp_path):
    pdf_path = tmp_path / "options.pdf"
    pdf_path.write_bytes(
        make_signature_pdf_bytes(
            text="Венедиктов Р.В.",
            line=(210, 720, 430, 720),
        )
    )
    analyses = analyze_pdf(pdf_path)

    placements = create_auto_placements(
        analyses,
        ProcessingOptions(
            place_signature=False,
            place_stamp=True,
            add_name_if_missing=False,
        ),
    )

    assert len(placements) == 1
    assert placements[0].signature is None
    assert placements[0].stamp is not None
    assert placements[0].name is None


def test_clean_cover_target_suppresses_ambiguous_secondary_match():
    page_size = PageSize(width=595, height=842)
    clean_target = SignatureTarget(
        candidate_id="cover",
        page_number=1,
        line_bbox=BoundingBox(x0=255, y0=249, x1=346, y1=250),
        context_bbox=BoundingBox(x0=205, y0=199, x1=396, y1=300),
        anchor="Венедиктов Р.В.",
        reason="line_near_venediktov",
        confidence=0.9,
        warnings=[],
    )
    incidental_target = SignatureTarget(
        candidate_id="table",
        page_number=53,
        line_bbox=BoundingBox(x0=85, y0=301, x1=553, y1=302),
        context_bbox=BoundingBox(x0=35, y0=251, x1=595, y1=352),
        anchor="подпись",
        reason="line_near_signature_word",
        confidence=0.78,
        warnings=["ambiguous_multiple_lines"],
    )
    analyses = [
        PageAnalysis(page_number=1, page_size=page_size, candidates=[clean_target]),
        PageAnalysis(page_number=53, page_size=page_size, candidates=[incidental_target]),
    ]

    placements = create_auto_placements(analyses, ProcessingOptions(use_ai=False))

    assert [placement.page_number for placement in placements] == [1]
    assert placements[0].confidence == 0.9
    assert not placements[0].needs_manual_review
