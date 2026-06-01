import json


def read_json(path):
    with open(path) as f:
        return json.load(f)


def parse(text):
    text = text.strip()
    if not text:
        return []
    return json.loads(text)


def flatten_dict(d, parent_key="", sep="."):
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep).items())
        else:
            items[new_key] = v
    return dict(items)


def truncate(text, max_len=100):
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."


def format_table(rows, headers):
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, val in enumerate(row):
            col_widths[i] = max(col_widths[i], len(str(val)))

    header_line = " | ".join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
    separator = "-+-".join("-" * w for w in col_widths)
    lines = [header_line, separator]
    for row in rows:
        lines.append(" | ".join(str(v).ljust(col_widths[i]) for i, v in enumerate(row)))
    return "\n".join(lines)
