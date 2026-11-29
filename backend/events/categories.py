import re


def match_category(direction, categories):
    """Назначает категорию по первому слову направления и порядку справочника."""
    first_word = re.split(r"[\s-]+", direction.strip(), maxsplit=1)[0].lower()
    if not first_word:
        return None
    for category in categories:
        if first_word in (word.strip() for word in category.keywords.lower().split(",")):
            return category
    return None
