def normalize_channel(value: str) -> str:
    """Map common casing and spelling variants to one display label."""
    raw = " ".join((value or "").strip().lower().replace("_", " ").split())
    compact = raw.replace("-", " ")
    aliases = {
        "in store": "In-Store",
        "instore": "In-Store",
        "online": "Online",
        "e commerce": "Online",
        "ecommerce": "Online",
        "phone order": "Phone Order",
        "phone orders": "Phone Order",
        "phone": "Phone Order",
        "telephone": "Phone Order",
    }
    return aliases.get(compact, " ".join(word.capitalize() for word in raw.split()))
