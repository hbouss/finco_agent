# app/services/category_mapping.py

def map_raw_category_to_envelope(raw_category: str | None, description: str | None) -> str:
    """
    Retourne une category_key cohérente avec tes enveloppes :
      - groceries
      - food_outside
      - transport
      - leisure
      - other_unknown
      etc.
    """

    text = (raw_category or "").lower() + " " + (description or "").lower()

    if "supermarch" in text or "carrefour" in text or "lidl" in text:
        return "groceries"
    if "uber eats" in text or "deliveroo" in text or "restaurant" in text:
        return "food_outside"
    if "sncf" in text or "routier" in text or "essence" in text or "total" in text:
        return "transport"
    if "netflix" in text or "spotify" in text or "cinéma" in text:
        return "leisure"

    return "other_unknown"


def map_aggregator_category_to_internal(
    category_path: str | None,
    description: str | None,
) -> str:
    """
    Petit wrapper spécialisé Tink (ou autre agrégateur).
    Pour l'instant on réutilise la même logique que map_raw_category_to_envelope.
    """
    return map_raw_category_to_envelope(category_path, description)