"""Made-up directory places in the real shape. No record here is a real business."""

from seams.directory import OPEN, PlaceRow


def place(n: int, **changed) -> PlaceRow:
    fields = {
        "source_id": f"00000000-0000-4000-8000-{n:012d}",
        "name": f"Made Up Plumbing {n}",
        "phones": (f"+1818555{n:04d}",),
        "street": f"{100 + n} Example St",
        "city": "Burbank",
        "region": "US-CA",
        "postcode": "91505",
        "category": "plumbing",
        "confidence": 0.9,
        "operating_status": OPEN,
        "brand": None,
        "source_licence": "CDLA-Permissive-2.0",
    }
    fields.update(changed)
    return PlaceRow(**fields)


def phone(n: int) -> str:
    return f"+1818555{n:04d}"
