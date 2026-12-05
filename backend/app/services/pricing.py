import math
from dataclasses import dataclass, field
from enum import Enum


class LanguagePair(str, Enum):
    EN_TO_PL = "en_to_pl"
    PL_TO_EN = "pl_to_en"
    DE_TO_PL = "de_to_pl"
    PL_TO_DE = "pl_to_de"
    OTHER = "other"


class TurnaroundUrgency(str, Enum):
    STANDARD = "standard"  # 3-5 working days
    PRIORITY = "priority"  # 48 hours (+25%)
    EXPRESS = "express"  # 24 hours (+50%)


class DeliveryTier(str, Enum):
    QES_PDF = "qes_pdf"
    PAPER_FROM_SCAN = "paper_from_scan"
    PAPER_FROM_ORIGINAL = "paper_from_original"


@dataclass
class PricingEstimate:
    raw_characters: int
    adjusted_characters: int
    statutory_pages: int
    base_rate_per_page: float
    urgency_multiplier: float
    net_total: float
    vat_amount: float
    gross_total: float
    estimated_working_days: int
    stamp_buffer_chars: int = 0
    delivery_tier: DeliveryTier = DeliveryTier.QES_PDF
    shipping_fee: float = 0.0
    legal_warnings: list[str] = field(default_factory=list)


# Statutory / typical market rates per 1,125-char sworn page (PLN net)
BASE_RATES: dict[LanguagePair, float] = {
    LanguagePair.EN_TO_PL: 55.0,
    LanguagePair.PL_TO_EN: 60.0,
    LanguagePair.DE_TO_PL: 60.0,
    LanguagePair.PL_TO_DE: 65.0,
    LanguagePair.OTHER: 75.0,
}

# Character expansion / contraction factors
EXPANSION_FACTOR: dict[LanguagePair, float] = {
    LanguagePair.EN_TO_PL: 1.12,
    LanguagePair.PL_TO_EN: 0.98,
    LanguagePair.DE_TO_PL: 1.05,  # Check before live pricing
    LanguagePair.PL_TO_DE: 1.05,  # Check before live pricing
    LanguagePair.OTHER: 1.10,
}

URGENCY_MULTIPLIERS: dict[TurnaroundUrgency, tuple[float, int]] = {
    TurnaroundUrgency.STANDARD: (1.0, 3),
    TurnaroundUrgency.PRIORITY: (1.25, 2),
    TurnaroundUrgency.EXPRESS: (1.5, 1),
}

# Shipping cost (PLN net) per delivery tier
SHIPPING_FEES: dict[DeliveryTier, float] = {
    DeliveryTier.QES_PDF: 0.0,
    DeliveryTier.PAPER_FROM_SCAN: 25.0,
    DeliveryTier.PAPER_FROM_ORIGINAL: 25.0,
}

# Statutory / legal warnings shown to the client per delivery tier
LEGAL_WARNINGS: dict[DeliveryTier, list[str]] = {
    DeliveryTier.QES_PDF: [
        (
            "Printouts of a QES-signed PDF lose legal validity. "
            "Valid only for e-Doręczenia / ePUAP electronic delivery."
        )
    ],
    DeliveryTier.PAPER_FROM_SCAN: [
        (
            "Certification formula will state 'sporządzono ze skanu/kopii' "
            "(certified from a scan or copy, not the physical original)."
        )
    ],
    DeliveryTier.PAPER_FROM_ORIGINAL: [
        (
            "Requires presenting or shipping the physical original document "
            "to the translator for certification."
        )
    ],
}


def calculate_quote(
    raw_characters: int,
    language_pair: LanguagePair = LanguagePair.EN_TO_PL,
    urgency: TurnaroundUrgency = TurnaroundUrgency.STANDARD,
    stamp_buffer_chars: int = 0,
    delivery_tier: DeliveryTier = DeliveryTier.QES_PDF,
    vat_rate: float = 0.23,
) -> PricingEstimate:
    """Calculates the statutory sworn translation price based on Polish standard (1,125 chars/page).

    ``stamp_buffer_chars`` is the summed per-page annotation buffer (seals,
    stamps, signatures) derived from document analysis. Pass 0 when no
    annotations are detected.

    ``delivery_tier`` controls the shipping fee and statutory certification
    warnings attached to the estimate.
    """

    # 1. Apply per-page buffer for sworn annotations (seals, stamps, signatures)
    working_chars = raw_characters + stamp_buffer_chars

    # 2. Apply target language expansion/contraction factor
    expansion_ratio = EXPANSION_FACTOR.get(language_pair, 1.0)
    adjusted_chars = math.ceil(working_chars * expansion_ratio)

    # 3. Calculate statutory page count (rounded up to nearest whole page)
    statutory_pages = max(1, math.ceil(adjusted_chars / 1125))

    # 4. Base Rates and Urgency Multiplier
    base_rate = BASE_RATES.get(language_pair, 60.0)
    urgency_mult, lead_days = URGENCY_MULTIPLIERS.get(urgency, (1.0, 3))

    # 5. Translation net + shipping, then VAT on the combined net
    translation_net = round(statutory_pages * base_rate * urgency_mult, 2)
    shipping_fee = SHIPPING_FEES.get(delivery_tier, 0.0)
    net_total = round(translation_net + shipping_fee, 2)
    vat_amount = round(net_total * vat_rate, 2)
    gross_total = round(net_total + vat_amount, 2)

    return PricingEstimate(
        raw_characters=raw_characters,
        adjusted_characters=adjusted_chars,
        statutory_pages=statutory_pages,
        base_rate_per_page=base_rate,
        urgency_multiplier=urgency_mult,
        net_total=net_total,
        vat_amount=vat_amount,
        gross_total=gross_total,
        estimated_working_days=lead_days,
        stamp_buffer_chars=stamp_buffer_chars,
        delivery_tier=delivery_tier,
        shipping_fee=shipping_fee,
        legal_warnings=list(LEGAL_WARNINGS.get(delivery_tier, [])),
    )
