"""Display formatting for Indian rupee amounts (lakh/crore digit grouping)."""


def group_indian(whole: int) -> str:
    """1100000 -> '11,00,000' (last three digits, then pairs)."""
    digits = str(abs(whole))
    if len(digits) <= 3:
        grouped = digits
    else:
        head, tail = digits[:-3], digits[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        grouped = ",".join([head, *pairs, tail])
    return f"-{grouped}" if whole < 0 else grouped


def format_inr(value: float) -> str:
    """Full rupee amount rounded to the rupee: 1100000.4 -> '₹11,00,000'."""
    whole = round(value)
    return f"-₹{group_indian(-whole)}" if whole < 0 else f"₹{group_indian(whole)}"


def format_inr_compact(value: float) -> str:
    """Short form for tiles: 12910 -> '₹12,910'; 1100000 -> '₹11.0 L'; 23000000 -> '₹2.30 Cr'."""
    if abs(value) >= 1e7:
        return f"₹{value / 1e7:.2f} Cr"
    if abs(value) >= 1e5:
        return f"₹{value / 1e5:.1f} L"
    return format_inr(value)


def format_pct(value: float | None, decimals: int = 1) -> str:
    return "—" if value is None else f"{value:.{decimals}f}%"
