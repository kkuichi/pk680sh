import random
from models import CodeQuestion


class RandomQuestionSelector:
    def __init__(self, categories, excluded_ids=None):
        self.categories = categories
        self.excluded_ids = excluded_ids or []

    def select(self):
        if not self.categories:
            return None

        shuffled_categories = self.categories[:]
        random.shuffle(shuffled_categories)

        for selected_category in shuffled_categories:
            questions = (
                CodeQuestion.query
                .filter(
                    CodeQuestion.category == selected_category,
                    ~CodeQuestion.id.in_(self.excluded_ids)
                )
                .all()
            )
            if questions:
                return random.choice(questions)

        return None