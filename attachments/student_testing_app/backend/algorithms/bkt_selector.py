import random
from models import CodeQuestion
from algorithms.bkt import BayesianKnowledgeTracing


class BKTQuestionSelector:
    def __init__(self, student_id, test_session, categories, excluded_ids=None, student_model=None):
        self.student_id = student_id
        self.test_session = test_session
        self.categories = categories or []
        self.excluded_ids = excluded_ids or []
        self.student_model = student_model or {}

        self.bkt = BayesianKnowledgeTracing(
            categories=self.categories,
            student_model=self.student_model
        )

    def select(self):
        self.bkt.sync_from_student_model(self.student_model)
        if not self.categories:
            return None

        preferred_category = self.bkt.select_category()

        categories_to_try = []
        if preferred_category in self.categories:
            categories_to_try.append(preferred_category)

        remaining_categories = [c for c in self.categories if c != preferred_category]
        random.shuffle(remaining_categories)
        categories_to_try.extend(remaining_categories)

        for category in categories_to_try:
            questions = CodeQuestion.query.filter(
                CodeQuestion.category == category,
                ~CodeQuestion.id.in_(self.excluded_ids)
            ).all()

            if questions:
                return random.choice(questions)

        return None

    def update_after_answer(self, question_id, category, correct):
        self.bkt.update(category, correct)

    def refresh_from_student_model(self, student_model):
        self.student_model = student_model or {}
        self.bkt.sync_from_student_model(self.student_model)