"""Review numeric differences against documented consolidated export precision."""
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from math import isclose
from numbers import Real

from src.ammc_weekly import normalize_release
from src.data_loader import AMOUNT, HOLDINGS, load_workbook
from src.weekly_publication import _changes

CLASSIFICATIONS = ("numerical_precision", "rounding", "genuine_revision", "mapping_error", "unresolved")


def review_overlap(path):
    status, changes = _changes(load_workbook(), normalize_release(path.name, path.read_bytes()))
    if status == "new":
        raise ValueError("The attachment has no consolidated overlap.")
    results = []
    for row in changes:
        before, after = row["before"], row["after"]
        classification = "unresolved"
        scale = None
        if isinstance(before, Real) and isinstance(after, Real):
            decimals = 0 if row["table"] == HOLDINGS and row["indicator"] == AMOUNT else 2
            quantizer = Decimal(1).scaleb(-decimals)
            if Decimal(str(before)) == Decimal(str(after)).quantize(quantizer, rounding=ROUND_HALF_UP):
                classification, scale = "rounding", decimals
            elif isclose(before, after, rel_tol=1e-14, abs_tol=1e-12):
                classification = "numerical_precision"
        results.append(row | {"classification": classification, "rounding_decimals": scale})
    counts = Counter(row["classification"] for row in results)
    return results, {key: counts[key] for key in CLASSIFICATIONS}
