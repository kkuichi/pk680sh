import os
import random
import json
from models import CodeQuestion
from algorithms.pomdp import BayesianTutorPOMDP, TutorObservation, TutorAction


class POMDPQuestionSelector:
    def __init__(self, student_id, test_session, categories, excluded_ids=None, student_model=None):
        self.student_id = student_id
        self.test_session = test_session
        self.categories = categories or []
        self.excluded_ids = excluded_ids or []
        self.student_model = student_model or {}
        self.model_path = os.path.join("data/pomdp", f"pomdp_{student_id}_{test_session}.json")

        self.model = BayesianTutorPOMDP(self.categories, student_model=self.student_model)
        self.last_action = None
        self._load_state()

    def _load_state(self):
        if not os.path.exists(self.model_path):
            return
        with open(self.model_path, "r", encoding="utf-8") as f:
            saved = json.load(f)
        self.model.load_state(saved)

    def _save_state(self):
        os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
        with open(self.model_path, "w", encoding="utf-8") as f:
            json.dump(self.model.export_state(), f, indent=2)

    def select(self):
        self.model.refresh_from_student_model(self.student_model)
        if not self.categories:
            return None

        preferred_category = self.model.select_category()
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
                self.last_action = TutorAction(category)
                return random.choice(questions)

        return None

    def update_after_answer(self, question_id, category, correct):
        if self.last_action is None or self.last_action.category != category:
            self.last_action = TutorAction(category)

        observation = TutorObservation(correct)   # True / False / "idk"
        self.model.step_with_action(self.last_action, observation)
        self._save_state()

    def refresh_from_student_model(self, student_model):
        self.student_model = student_model or {}
        self.model.refresh_from_student_model(self.student_model)