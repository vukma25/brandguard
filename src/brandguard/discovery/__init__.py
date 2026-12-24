from urllib.parse import urlsplit


def normalize_domain(value: str) -> str:
    value = value.strip().lower()
    if "://" in value:
        value = urlsplit(value).hostname or value
    value = value.rstrip(".")
    if value.startswith("www.") and "." in value[4:]:
        value = value[4:]
    if not value or any(char.isspace() for char in value):
        raise ValueError("Invalid domain")
    labels = value.split(".")
    if len(labels) < 2 or any(not label or len(label) > 63 for label in labels):
        raise ValueError("Invalid domain")
    return value
