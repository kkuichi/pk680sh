import random
import json
import csv
import os


class QLearning:
    def __init__(
        self,
        categories,
        alpha=0.15,
        gamma=0.85,
        epsilon=0.25,
        epsilon_decay=0.995,
        min_epsilon=0.05,
        q_table_file="q_table.json",
        log_file="question_log.csv",
        student_model=None
    ):
        self.categories = list(categories or [])
        self.student_model = student_model or {}

        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = epsilon
        self.epsilon_decay = epsilon_decay
        self.min_epsilon = min_epsilon

        self.q_table_file = q_table_file
        self.log_file = log_file

        self.q_table = {}
        self.knowledge_estimate = {
            category: self._initial_knowledge(category)
            for category in self.categories
        }

        self.stats = {
            category: {"correct": 0, "incorrect": 0, "selected": 0}
            for category in self.categories
        }

        self.exploration_count = 0
        self.exploitation_count = 0

        self.load_state()

        if not os.path.exists(self.log_file):
            self.init_log_file()

    def _initial_knowledge(self, category):
        cat = self.student_model.get(category, {})
        return self._clamp(float(cat.get("knowledge", 0.5)))

    def _clamp(self, value):
        return max(0.0, min(1.0, float(value)))

    def _bucket(self, knowledge):
        if knowledge < 0.35:
            return "L"
        elif knowledge < 0.70:
            return "M"
        return "H"

    def get_state_key(self, knowledge_map=None):
        knowledge_map = knowledge_map or self.knowledge_estimate
        return "|".join(
            f"{category}:{self._bucket(knowledge_map.get(category, 0.5))}"
            for category in self.categories
        )

    def ensure_state_exists(self, state_key):
        if state_key not in self.q_table:
            self.q_table[state_key] = {
                category: 0.0 for category in self.categories
            }

    def init_log_file(self):
        os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
        with open(self.log_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "QuestionOrder",
                "QuestionID",
                "Category",
                "OldState",
                "NewState",
                "Correct",
                "Reward",
                "OldKnowledge",
                "NewKnowledge",
                "OldQValue",
                "NewQValue",
                "Epsilon"
            ])

    def save_state(self):
        os.makedirs(os.path.dirname(self.q_table_file), exist_ok=True)
        data = {
            "q_table": self.q_table,
            "knowledge_estimate": self.knowledge_estimate,
            "stats": self.stats,
            "epsilon": self.epsilon,
            "exploration_count": self.exploration_count,
            "exploitation_count": self.exploitation_count
        }
        with open(self.q_table_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def load_state(self):
        try:
            with open(self.q_table_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.q_table = data.get("q_table", {})
            self.knowledge_estimate.update(data.get("knowledge_estimate", {}))
            self.stats.update(data.get("stats", {}))
            self.epsilon = float(data.get("epsilon", self.epsilon))
            self.exploration_count = int(data.get("exploration_count", 0))
            self.exploitation_count = int(data.get("exploitation_count", 0))
        except FileNotFoundError:
            self.q_table = {}
            self.save_state()

    def reset_state(self):
        self.q_table = {}
        self.knowledge_estimate = {
            category: self._initial_knowledge(category)
            for category in self.categories
        }
        self.stats = {
            category: {"correct": 0, "incorrect": 0, "selected": 0}
            for category in self.categories
        }
        self.epsilon = max(self.epsilon, self.min_epsilon)
        self.exploration_count = 0
        self.exploitation_count = 0
        self.save_state()

    def select_category(self):
        self.refresh_from_student_model(self.student_model)
        if not self.categories:
            return None

        state_key = self.get_state_key()
        self.ensure_state_exists(state_key)

        # epsilon-greedy
        if random.random() < self.epsilon:
            selected_category = random.choice(self.categories)
            self.exploration_count += 1
            print(
                f"[Q-SELECT] Exploration (ε={self.epsilon:.3f}) -> {selected_category} | state={state_key}",
                flush=True
            )
        else:
            state_actions = self.q_table[state_key]
            max_q = max(state_actions.values())

            best_categories = [
                category for category, value in state_actions.items()
                if abs(value - max_q) < 1e-9
            ]

            # Ak je viac rovnakých Q hodnôt, preferuj slabšiu kategóriu
            selected_category = min(
                best_categories,
                key=lambda category: self.knowledge_estimate.get(category, 0.5)
            )

            self.exploitation_count += 1
            print(
                f"[Q-SELECT] Exploitation (ε={self.epsilon:.3f}) -> {selected_category} | state={state_key}",
                flush=True
            )

        self.stats[selected_category]["selected"] += 1
        return selected_category

    #Update knowledge a reward
    def _estimate_next_knowledge(self, category, outcome):
        old_knowledge = self.knowledge_estimate.get(category, 0.5)

        if outcome is True:
            new_knowledge = old_knowledge + 0.10 * (1.0 - old_knowledge)
        elif outcome == "idk":
            new_knowledge = old_knowledge - 0.12 * old_knowledge - 0.03
        else:
            new_knowledge = old_knowledge - 0.07 * old_knowledge

        return self._clamp(new_knowledge)

    def calculate_reward(self, outcome, old_knowledge, new_knowledge):
        delta = new_knowledge - old_knowledge

        if outcome is True:
            base_reward = 1.0
        elif outcome == "idk":
            base_reward = -1.2
        else:
            base_reward = -0.8

        progress_component = 4.0 * delta
        return base_reward + progress_component

    def update_after_answer(self, question_id, category, outcome, question_order=None):
        if category not in self.categories:
            return

        old_state = self.get_state_key()
        self.ensure_state_exists(old_state)

        old_q_value = self.q_table[old_state][category]
        old_knowledge = self.knowledge_estimate.get(category, 0.5)

        new_knowledge = self._estimate_next_knowledge(category, outcome)
        self.knowledge_estimate[category] = new_knowledge

        new_state = self.get_state_key()
        self.ensure_state_exists(new_state)

        reward = self.calculate_reward(outcome, old_knowledge, new_knowledge)
        max_future_q = max(self.q_table[new_state].values()) if self.categories else 0.0

        new_q_value = old_q_value + self.alpha * (
            reward + self.gamma * max_future_q - old_q_value
        )
        self.q_table[old_state][category] = new_q_value

        if outcome is True:
            self.stats[category]["correct"] += 1
        else:
            self.stats[category]["incorrect"] += 1

        self.log_interaction(
            question_order=question_order if question_order is not None else question_id,
            question_id=question_id,
            category=category,
            old_state=old_state,
            new_state=new_state,
            correct=(outcome is True),
            reward=reward,
            old_knowledge=old_knowledge,
            new_knowledge=new_knowledge,
            old_q_value=old_q_value,
            new_q_value=new_q_value
        )

        self.decay_epsilon()
        self.save_state()

    def log_interaction(
        self,
        question_order,
        question_id,
        category,
        old_state,
        new_state,
        correct,
        reward,
        old_knowledge,
        new_knowledge,
        old_q_value,
        new_q_value
    ):
        with open(self.log_file, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                question_order,
                question_id,
                category,
                old_state,
                new_state,
                int(bool(correct)),
                round(reward, 6),
                round(old_knowledge, 6),
                round(new_knowledge, 6),
                round(old_q_value, 6),
                round(new_q_value, 6),
                round(self.epsilon, 6)
            ])

    def refresh_from_student_model(self, student_model=None):
        if student_model is not None:
            self.student_model = student_model or {}

        for category in self.categories:
            external_knowledge = float(
                (self.student_model.get(category) or {}).get(
                    "knowledge",
                    self.knowledge_estimate.get(category, 0.5)
                )
            )
            self.knowledge_estimate[category] = self._clamp(external_knowledge)

    def decay_epsilon(self):
        self.epsilon = max(self.min_epsilon, self.epsilon * self.epsilon_decay)

    def get_q_table(self):
        return self.q_table

    def get_knowledge_estimate(self):
        return self.knowledge_estimate

    def get_stats(self):
        return self.stats