import random
import os
from models import CodeQuestion
from algorithms.q_learning import QLearning


class QLearningQuestionSelector:
    def __init__(self, student_id, categories, test_session, excluded_ids=None, student_model=None):
        self.student_id = student_id
        self.categories = categories or []
        self.excluded_ids = excluded_ids or []
        self.test_session = test_session
        self.student_model = student_model or {}

        q_table_file = os.path.join(
            "data/q_learning",
            f"q_table_{student_id}_{test_session}.json"
        )
        log_file = os.path.join(
            "data/q_learning",
            f"log_{student_id}_{test_session}.csv"
        )

        self.qlearner = QLearning(
            categories=self.categories,
            q_table_file=q_table_file,
            log_file=log_file,
            student_model=self.student_model
        )

    def select(self):
        self.qlearner.refresh_from_student_model(self.student_model)
        if not self.categories:
            return None

        preferred_category = self.qlearner.select_category()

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
        self.qlearner.update_after_answer(
            question_id=question_id,
            category=category,
            outcome=correct,
            question_order=question_id
        )
    
    def refresh_from_student_model(self, student_model):
        self.student_model = student_model or {}
        self.qlearner.refresh_from_student_model(self.student_model)