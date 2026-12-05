import math

from app.services.pricing import (
    DeliveryTier,
    LanguagePair,
    TurnaroundUrgency,
    calculate_quote,
)

# ---------------------------------------------------------------------------
# Statutory boundary edge cases
# ---------------------------------------------------------------------------


def test_1125_raw_chars_applies_expansion():
    # en_to_pl expansion 1.12: 1125 * 1.12 = 1260 -> ceil = 1261 -> 2 pages
    est = calculate_quote(raw_characters=1125)
    assert est.adjusted_characters == math.ceil(1125 * 1.12)
    assert est.statutory_pages == 2


def test_1004_raw_chars_is_one_page_after_expansion():
    # 1004 * 1.12 = 1124.48 -> ceil = 1125 -> exactly 1 page
    est = calculate_quote(raw_characters=1004)
    assert est.adjusted_characters == 1125
    assert est.statutory_pages == 1


def test_empty_input_still_one_minimum_page():
    est = calculate_quote(raw_characters=0)
    assert est.statutory_pages == 1
    assert est.raw_characters == 0


def test_vat_rounding_accuracy():
    est = calculate_quote(raw_characters=1125, language_pair=LanguagePair.EN_TO_PL)
    expected_net = round(est.statutory_pages * 55.0 * 1.0, 2)
    expected_vat = round(expected_net * 0.23, 2)
    assert est.net_total == expected_net
    assert est.vat_amount == expected_vat
    assert est.gross_total == round(expected_net + expected_vat, 2)


# ---------------------------------------------------------------------------
# Per-page stamp buffer
# ---------------------------------------------------------------------------


def test_no_stamp_buffer_by_default():
    est = calculate_quote(raw_characters=1000)
    assert est.stamp_buffer_chars == 0
    # adjusted = ceil(1000 * 1.12) = 1120 -> 1 page
    assert est.adjusted_characters == 1120
    assert est.statutory_pages == 1


def test_stamp_buffer_increases_adjusted_chars():
    est_no_stamp = calculate_quote(raw_characters=1000, stamp_buffer_chars=0)
    est_stamp = calculate_quote(raw_characters=1000, stamp_buffer_chars=250)
    assert est_stamp.adjusted_characters > est_no_stamp.adjusted_characters
    assert est_stamp.stamp_buffer_chars == 250


def test_stamp_buffer_can_push_to_extra_page():
    # 1000 raw + 250 buffer = 1250 working chars; * 1.12 = 1400 -> ceil = 2 pages
    est = calculate_quote(raw_characters=1000, stamp_buffer_chars=250)
    assert est.statutory_pages == 2


def test_multi_page_stamp_buffer_sums():
    # Two annotated pages => 500 buffer chars
    est = calculate_quote(raw_characters=1000, stamp_buffer_chars=500)
    assert est.stamp_buffer_chars == 500
    # (1000 + 500) * 1.12 = 1680 -> ceil = 2 pages
    assert est.statutory_pages == 2


def test_stamp_buffer_affects_net_total():
    est_no = calculate_quote(raw_characters=1000, stamp_buffer_chars=0)
    est_yes = calculate_quote(raw_characters=1000, stamp_buffer_chars=250)
    assert est_yes.net_total > est_no.net_total


# ---------------------------------------------------------------------------
# Urgency multipliers
# ---------------------------------------------------------------------------


def test_urgency_multipliers():
    base = calculate_quote(raw_characters=1125, urgency=TurnaroundUrgency.STANDARD)
    priority = calculate_quote(raw_characters=1125, urgency=TurnaroundUrgency.PRIORITY)
    express = calculate_quote(raw_characters=1125, urgency=TurnaroundUrgency.EXPRESS)

    assert base.urgency_multiplier == 1.0
    assert priority.urgency_multiplier == 1.25
    assert express.urgency_multiplier == 1.5
    assert base.estimated_working_days == 3
    assert priority.estimated_working_days == 2
    assert express.estimated_working_days == 1


def test_express_costs_more_than_standard():
    base = calculate_quote(raw_characters=2250, urgency=TurnaroundUrgency.STANDARD)
    express = calculate_quote(raw_characters=2250, urgency=TurnaroundUrgency.EXPRESS)
    assert express.net_total == round(base.net_total * 1.5, 2)


# ---------------------------------------------------------------------------
# Delivery tier logic
# ---------------------------------------------------------------------------


def test_qes_pdf_has_no_shipping_fee():
    est = calculate_quote(raw_characters=1125, delivery_tier=DeliveryTier.QES_PDF)
    assert est.delivery_tier == DeliveryTier.QES_PDF
    assert est.shipping_fee == 0.0
    assert len(est.legal_warnings) == 1
    assert "lose legal validity" in est.legal_warnings[0]


def test_paper_from_scan_has_shipping_and_warning():
    est = calculate_quote(
        raw_characters=1125, delivery_tier=DeliveryTier.PAPER_FROM_SCAN
    )
    assert est.shipping_fee == 25.0
    assert any("kopii" in w for w in est.legal_warnings)


def test_paper_from_original_has_shipping_and_warning():
    est = calculate_quote(
        raw_characters=1125, delivery_tier=DeliveryTier.PAPER_FROM_ORIGINAL
    )
    assert est.shipping_fee == 25.0
    assert any("physical original" in w for w in est.legal_warnings)


def test_shipping_fee_added_to_net_and_vat():
    qes = calculate_quote(raw_characters=1125, delivery_tier=DeliveryTier.QES_PDF)
    paper = calculate_quote(
        raw_characters=1125, delivery_tier=DeliveryTier.PAPER_FROM_SCAN
    )
    # Same translation, paper adds 25 PLN shipping to net, VAT on top
    assert paper.net_total == round(qes.net_total + 25.0, 2)
    expected_vat = round(paper.net_total * 0.23, 2)
    assert paper.vat_amount == expected_vat
    assert paper.gross_total == round(paper.net_total + expected_vat, 2)


def test_default_delivery_tier_is_qes_pdf():
    est = calculate_quote(raw_characters=1125)
    assert est.delivery_tier == DeliveryTier.QES_PDF
    assert est.shipping_fee == 0.0
