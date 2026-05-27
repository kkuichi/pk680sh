import random


class BayesianKnowledgeTracing:
    def __init__(
        self,
        categories,
        student_model=None,
        learn=0.10,
        guess=0.20,
        slip=0.10
    ):
        self.categories = categories or []
        self.student_model = student_model or {}

        self.learn = learn
        self.guess = guess
        self.slip = slip

        self.mastery = {}
        self.attempts = {}
        self.category_priority = {
            category: index for index, category in enumerate(self.categories)
        }

        for category in self.categories:
            initial_knowledge = float(
                (self.student_model.get(category) or {}).get("knowledge", 0.5)
            )
            self.mastery[category] = self._clamp(initial_knowledge)
            self.attempts[category] = 0

    def _clamp(self, value):
        return max(0.0, min(1.0, float(value)))

    def get_mastery(self, category):
        return self.mastery.get(category, 0.5)

    def select_category(self):
        if not self.categories:
            return None

        # Najprv nájdi najnižšiu mastery
        min_mastery = min(self.mastery.get(cat, 0.5) for cat in self.categories)
        weakest_categories = [
            cat for cat in self.categories
            if abs(self.mastery.get(cat, 0.5) - min_mastery) < 1e-9
        ]

        # Ak je viac rovnako slabých kategórií, preferuj podľa poradia kategórií
        return min(
            weakest_categories,
            key=lambda cat: self.category_priority.get(cat, float("inf"))
        )

    def update(self, category, outcome):
        if category not in self.mastery:
            self.mastery[category] = 0.5
            self.attempts[category] = 0

        p_known = self.mastery[category]

        if outcome is True:
            numerator = p_known * (1 - self.slip)
            denominator = numerator + (1 - p_known) * self.guess
        else:
            numerator = p_known * self.slip
            denominator = numerator + (1 - p_known) * (1 - self.guess)

        posterior = p_known if denominator == 0 else numerator / denominator

        if outcome is True:
            updated_mastery = posterior + (1 - posterior) * self.learn
        elif outcome == "idk":
            updated_mastery = posterior - self.learn * 0.35
        else:
            updated_mastery = posterior

        self.mastery[category] = self._clamp(updated_mastery)
        self.attempts[category] = self.attempts.get(category, 0) + 1

    def sync_from_student_model(self, student_model=None, blend=0.35):
        if student_model is not None:
            self.student_model = student_model or {}

        for category in self.categories:
            external_knowledge = float(
                (self.student_model.get(category) or {}).get(
                    "knowledge",
                    self.mastery.get(category, 0.5)
                )
            )
            current = self.mastery.get(category, 0.5)
            self.mastery[category] = self._clamp(
                (1.0 - blend) * current + blend * external_knowledge
            )
