import re


CATEGORIES = ("business", "science", "tech", "education", "sport")
NEUTRAL = "neutral"

_category_by_word = {
    "бизнес": "business",
    "наука": "science",
    "технологии": "tech",
    "образование": "education",
    "спорт": "sport",
}

_category_synonyms = {
    "ит": "tech",
    "предпринимательство": "business",
    "биомедицина": "science",
}


def event_category(direction):
    """Сводит свободное направление события к одной из пяти категорий афиши по первому слову."""
    first_word = re.split(r"[\s-]+", direction.strip())[0].lower()
    return _category_synonyms.get(first_word) or _category_by_word.get(first_word) or NEUTRAL
