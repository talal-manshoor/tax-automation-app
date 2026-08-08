import re
from collections import defaultdict


def parse_number(text, zero_as_none=False):
    """Parse '1,234.50' -> 1234.5. Returns None for empty/invalid text."""
    if not text:
        return None
    cleaned = text.strip().replace(",", "").replace(" ", "")
    if not cleaned:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if zero_as_none and value == 0:
        return None
    return value


def parse_prefixed_amount(text, prefix=r"[+-]?\s*PKR\s*"):
    """Parse amounts like '+ PKR145,405.00' or 'PKR17.09'."""
    if not text:
        return None
    m = re.search(prefix + r"([\d,]+\.?\d*)", text)
    return parse_number(m.group(1)) if m else None


def find_first(pattern, text, group=1):
    """re.search + return the matched group, stripped, or None."""
    m = re.search(pattern, text)
    return m.group(group).strip() if m else None


def group_words_into_rows(words, y_tolerance=4, key="top"):
    """Cluster words into visual rows via sequential y-position comparison.
    Used by parsers where row height is fairly consistent (Alfalah, Meezan, UBL)."""
    if not words:
        return []
    sorted_words = sorted(words, key=lambda w: (w[key], w["x0"]))
    rows = []
    current_row = [sorted_words[0]]
    current_y = sorted_words[0][key]
    for w in sorted_words[1:]:
        if abs(w[key] - current_y) <= y_tolerance:
            current_row.append(w)
        else:
            rows.append(current_row)
            current_row = [w]
            current_y = w[key]
    rows.append(current_row)
    return rows


def group_words_binned(words, tol=2.0, key="top"):
    """Cluster words into rows by rounding y-position to the nearest bin.
    Used where sequential clustering is too sensitive to jitter (Askari)."""
    lines = defaultdict(list)
    for w in words:
        bin_key = round(w[key] / tol) * tol
        lines[bin_key].append(w)
    return [sorted(lines[k], key=lambda w: w["x0"]) for k in sorted(lines.keys())]


def classify_by_column(word, boundaries):
    """boundaries: ascending list of (max_x, label) tuples. The last tuple's
    label is the fallback for anything past the previous boundary."""
    x = word["x0"]
    for max_x, label in boundaries[:-1]:
        if x < max_x:
            return label
    return boundaries[-1][1]


def extract_row_columns(row_words, boundaries):
    """Group a row's words into columns by x0 and join each column's text.
    Missing columns are simply absent from the dict -- callers should use
    .get(key, "") when reading."""
    cols = defaultdict(list)
    for w in sorted(row_words, key=lambda w: w["x0"]):
        cols[classify_by_column(w, boundaries)].append(w["text"])
    return {label: " ".join(text).strip() for label, text in cols.items()}