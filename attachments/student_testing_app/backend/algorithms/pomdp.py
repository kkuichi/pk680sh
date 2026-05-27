import math
import random


class TutorState:
    def __init__(self, category, knowledge_level):
        self.category = category
        self.knowledge_level = knowledge_level


class TutorAction:
    def __init__(self, category):
        self.category = category


class TutorObservation:
    def __init__(self, correctness):
        self.correctness = correctness  # True / False / "idk"


class BayesianTutorPOMDP:
    def __init__(self, categories, student_model=None, exploration_rate=0.10):
        self.categories = list(categories or [])
        self.student_model = student_model or {}
        self.exploration_rate = exploration_rate

        self.performance = {
            category: {"correct": 0, "incorrect": 0, "idk": 0}
            for category in self.categories
        }

        # belief pre každú kategóriu: level 1/2/3
        self.belief = {
            category: self._prior_from_knowledge(
                float((self.student_model.get(category) or {}).get("knowledge", 0.5))
            )
            for category in self.categories
        }

        weakest = min(self.categories, key=self.expected_mastery) if self.categories else None
        self.current_state = TutorState(
            weakest,
            self.map_category_level(weakest) if weakest else 2
        )

    def _normalize(self, dist):
        total = sum(dist.values())
        if total <= 0:
            levels = list(dist.keys())
            value = 1.0 / len(levels)
            return {level: value for level in levels}
        return {level: value / total for level, value in dist.items()}

    def _prior_from_knowledge(self, knowledge):
        knowledge = max(0.0, min(1.0, knowledge))
        if knowledge < 0.35:
            return {1: 0.70, 2: 0.20, 3: 0.10}
        if knowledge < 0.70:
            return {1: 0.20, 2: 0.60, 3: 0.20}
        return {1: 0.10, 2: 0.20, 3: 0.70}

    def _obs_prob(self, level, correctness):
        if correctness == "idk":
            probs = {1: 0.45, 2: 0.20, 3: 0.05}
            return probs[level]

        p_correct = {1: 0.25, 2: 0.60, 3: 0.85}[level]
        return p_correct if correctness else (1.0 - p_correct)

    def _transition_model(self, level, correctness):
        if correctness is True:
            if level == 1:
                return {1: 0.35, 2: 0.55, 3: 0.10}
            if level == 2:
                return {1: 0.05, 2: 0.45, 3: 0.50}
            return {1: 0.00, 2: 0.10, 3: 0.90}

        if correctness == "idk":
            if level == 1:
                return {1: 0.90, 2: 0.10, 3: 0.00}
            if level == 2:
                return {1: 0.30, 2: 0.65, 3: 0.05}
            return {1: 0.10, 2: 0.55, 3: 0.35}

        if level == 1:
            return {1: 0.80, 2: 0.20, 3: 0.00}
        if level == 2:
            return {1: 0.35, 2: 0.55, 3: 0.10}
        return {1: 0.05, 2: 0.55, 3: 0.40}

    def _apply_transition(self, posterior, correctness):
        predicted = {1: 0.0, 2: 0.0, 3: 0.0}
        for level, prob in posterior.items():
            trans = self._transition_model(level, correctness)
            for next_level, trans_prob in trans.items():
                predicted[next_level] += prob * trans_prob
        return self._normalize(predicted)

    def expected_mastery(self, category):
        belief = self.belief[category]
        level_value = {1: 0.2, 2: 0.6, 3: 0.9}
        return sum(belief[level] * level_value[level] for level in belief)

    def entropy(self, category):
        belief = self.belief[category]
        return -sum(p * math.log(p + 1e-12, 2) for p in belief.values())

    def category_score(self, category):
        weakness = 1.0 - self.expected_mastery(category)
        uncertainty = self.entropy(category) / math.log(3, 2)
        return 0.7 * weakness + 0.3 * uncertainty

    def select_category(self):
        if not self.categories:
            return None

        if random.random() < self.exploration_rate:
            return random.choice(self.categories)

        return max(self.categories, key=self.category_score)

    def map_category_level(self, category):
        belief = self.belief[category]
        return max(belief, key=belief.get)

    def step_with_action(self, action, observation):
        category = action.category
        correctness = observation.correctness

        old_mastery = self.expected_mastery(category)
        prior = self.belief[category]

        # Bayes update podľa reálnej odpovede
        posterior = {}
        for level, prob in prior.items():
            posterior[level] = prob * self._obs_prob(level, correctness)
        posterior = self._normalize(posterior)

        # potom jemný posun stavu učenia
        new_belief = self._apply_transition(posterior, correctness)
        self.belief[category] = new_belief
        new_mastery = self.expected_mastery(category)

        if correctness is True:
            self.performance[category]["correct"] += 1
            base_reward = 8.0
        elif correctness == "idk":
            self.performance[category]["idk"] += 1
            base_reward = -6.0
        else:
            self.performance[category]["incorrect"] += 1
            base_reward = -4.0

        reward = base_reward + 12.0 * (new_mastery - old_mastery)
        self.current_state = TutorState(category, self.map_category_level(category))
        return observation, reward

    def export_state(self):
        return {
            "belief": self.belief,
            "performance": self.performance,
            "current_state": {
                "category": self.current_state.category if self.current_state else None,
                "level": self.current_state.knowledge_level if self.current_state else None
            }
        }

    def load_state(self, data):
        saved_belief = data.get("belief", {})
        for category, dist in saved_belief.items():
            if category in self.belief:
                converted = {int(level): float(prob) for level, prob in dist.items()}
                self.belief[category] = self._normalize(converted)

        saved_perf = data.get("performance", {})
        for category, stats in saved_perf.items():
            if category in self.performance:
                self.performance[category]["correct"] = int(stats.get("correct", 0))
                self.performance[category]["incorrect"] = int(stats.get("incorrect", 0))
                self.performance[category]["idk"] = int(stats.get("idk", 0))

        current = data.get("current_state", {})
        if current.get("category") in self.categories:
            self.current_state = TutorState(
                current["category"],
                int(current.get("level", self.map_category_level(current["category"])))
            )

    def refresh_from_student_model(self, student_model=None, blend=0.35):
        if student_model is not None:
            self.student_model = student_model or {}

        for category in self.categories:
            external_knowledge = float(
                (self.student_model.get(category) or {}).get(
                    "knowledge",
                    self.expected_mastery(category)
                )
            )
            prior = self._prior_from_knowledge(external_knowledge)
            current = self.belief.get(category, prior)

            blended = {
                level: (1.0 - blend) * current.get(level, 0.0) + blend * prior.get(level, 0.0)
                for level in [1, 2, 3]
            }
            self.belief[category] = self._normalize(blended)