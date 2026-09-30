import math
from dataclasses import dataclass
from enum import Enum


class LanguagePair(str, Enum):
    EN_TO_PL = "en_to_pl"
    PL_TO_EN = "pl_to_en"
    DE_TO_PL = "de_to_pl"
    PL_TO_DE = "pl_to_de"
    OTHER = "other"


class TurnaroundUrgency(str, Enum):
    STANDARD = "standard" # 3-5 working days
    PRIORITY = "priority" # 48 hours (+25%)
    EXPRESS = "express" # 24 hours (+50%)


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
    LanguagePair.DE_TO_PL: 1.05,    # Check before live pricing
    LanguagePair.PL_TO_DE: 1.05,    # Check before live pricing
    LanguagePair.OTHER: 1.10,
}

URGENCY_MULTIPLIERSL: dict[TurnaroundUrgency, tuple[float, int]] = {
    TurnaroundUrgency.STANDARD: (1.0, 3),
    TurnaroundUrgency.PRIORITY: (1.25, 2),
    TurnaroundUrgency.EXPRESS: (1.5, 1),
}

def calculate_quote(
    raw_characters: int,
    language_pair: LanguagePair = LanguagePair.EN_TO_PL,
    urgency: TurnaroundUrgency = TurnaroundUrgency.STANDARD,
    has_stamps_and_signatures: bool = False,
    stamp_clause_character_allowance: int = 250,    # Additional character consideration for stamp text
    vat_rate: float = 0.23,
) -> PricingEstimate:
    """Calculates the statutory sworn translation price based on Polish standard (1,125 chars/page)"""
    # 1. Apply optional buffer for sworn annotations (Seals, stamps, signatures)
    working_chars = raw_characters
    if has_stamps_and_signatures:
        working_chars += stamp_clause_character_allowance

    # 2. Apply target language expansion/contraction factor
    expansion_ratio = EXPANSION_FACTOR.get(language_pair, 1.0)
    adjusted_chars = int(math.ceil(working_chars * expansion_ratio))

    # 3. Calculate statutory page count (rounded up to nearest whole page)
    statutory_pages = max(1, math.ceil(adjusted_chars / 1125))

    # 4. Base Rates and Urgency Multiplier
    base_rate = BASE_RATES.get(language_pair, 60.0)
    urgency_mult, lead_days = URGENCY_MULTIPLIERSL.get(urgency, (1.0, 3))

    net_total = round(statutory_pages * base_rate * urgency_mult, 2)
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
  )