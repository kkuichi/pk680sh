import csv
import json
import os
import random
import sys
import tempfile
import types
import importlib.util
from pathlib import Path

BASE = Path(__file__).resolve().parent

def ensure_fake_pomdp_py():
    try:
        import pomdp  # noqa: F401
        return
    except ModuleNotFoundError:
        fake = types.ModuleType('pomdp_py')

        class State:
            pass

        class Action:
            pass

        class Observation:
            pass

        class TransitionModel:
            pass

        class ObservationModel:
            pass

        class RewardModel:
            pass

        class PolicyModel:
            pass

        class Histogram:
            def __init__(self, hist=None):
                self._hist = hist or {}

            def __iter__(self):
                return iter(self._hist)

            def __getitem__(self, key):
                return self._hist[key]

            def items(self):
                return self._hist.items()

            def values(self):
                return self._hist.values()

            def __len__(self):
                return len(self._hist)

        class Agent:
            def __init__(self, belief, policy_model, transition_model, observation_model, reward_model):
                self.belief = belief
                self.policy_model = policy_model
                self.transition_model = transition_model
                self.observation_model = observation_model
                self.reward_model = reward_model

        class Environment:
            def __init__(self, init_state, transition_model, reward_model):
                self._state = init_state
                self.transition_model = transition_model
                self.reward_model = reward_model

            @property
            def state(self):
                return self._state

        class POMDP:
            def __init__(self, agent, env):
                self.agent = agent
                self.env = env

        fake.State = State
        fake.Action = Action
        fake.Observation = Observation
        fake.TransitionModel = TransitionModel
        fake.ObservationModel = ObservationModel
        fake.RewardModel = RewardModel
        fake.PolicyModel = PolicyModel
        fake.Histogram = Histogram
        fake.Agent = Agent
        fake.Environment = Environment
        fake.POMDP = POMDP
        sys.modules['pomdp_py'] = fake


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ResultBook:
    def __init__(self):
        self.rows = []

    def add(self, level, name, detail):
        self.rows.append((level, name, detail))

    def write(self, path):
        with open(path, 'w', encoding='utf-8') as f:
            f.write('TEST CHECKER ALGORITMOV\n')
            f.write('=' * 70 + '\n')
            for level, name, detail in self.rows:
                f.write(f'[{level}] {name}\n')
                f.write(f'  {detail}\n')
            f.write('=' * 70 + '\n')
            counts = {k: 0 for k in ['PASS', 'FAIL', 'WARN']}
            for level, _, _ in self.rows:
                counts[level] = counts.get(level, 0) + 1
            f.write(f"PASS={counts['PASS']} FAIL={counts['FAIL']} WARN={counts['WARN']}\n")

    def print(self):
        print('TEST CHECKER ALGORITMOV')
        print('=' * 70)
        counts = {k: 0 for k in ['PASS', 'FAIL', 'WARN']}
        for level, name, detail in self.rows:
            counts[level] = counts.get(level, 0) + 1
            print(f'[{level}] {name}')
            print(f'  {detail}')
        print('=' * 70)
        print(f"PASS={counts['PASS']} FAIL={counts['FAIL']} WARN={counts['WARN']}")
        return counts


def main():
    ensure_fake_pomdp_py()
    bkt_mod = load_module('bkt_mod', BASE / 'bkt.py')
    q_mod = load_module('q_mod', BASE / 'q_learning.py')
    pomdp_mod = load_module('pomdp_mod', BASE / 'pomdp.py')

    BKT = bkt_mod.BayesianKnowledgeTracing
    QL = q_mod.QLearning
    POMDP = pomdp_mod.BayesianTutorPOMDP
    TutorAction = pomdp_mod.TutorAction
    TutorObservation = pomdp_mod.TutorObservation

    categories = ['Syntax', 'Functions', 'OOP']
    student_model = {
        'Syntax': {'knowledge': 0.20},
        'Functions': {'knowledge': 0.55},
        'OOP': {'knowledge': 0.85},
    }

    out = ResultBook()

    # BKT
    bkt = BKT(categories=categories, student_model=student_model)
    selected = bkt.select_category()
    if selected == 'Syntax':
        out.add('PASS', 'BKT vyber slabej kategorie', f'Vybral {selected}, co zodpoveda najnizsej knowledge 0.20.')
    else:
        out.add('FAIL', 'BKT vyber slabej kategorie', f'Ocakavane Syntax, dostal som {selected}.')

    before = bkt.get_mastery('Syntax')
    bkt.update('Syntax', True)
    after = bkt.get_mastery('Syntax')
    if after > before:
        out.add('PASS', 'BKT update po spravnej odpovedi', f'Syntax mastery rastie {before:.4f} -> {after:.4f}.')
    else:
        out.add('FAIL', 'BKT update po spravnej odpovedi', f'Syntax mastery nerastie {before:.4f} -> {after:.4f}.')

    # Q-learning
    with tempfile.TemporaryDirectory() as tmpdir:
        q = QL(
            categories=categories,
            q_table_file=os.path.join(tmpdir, 'q_table.json'),
            log_file=os.path.join(tmpdir, 'q_log.csv'),
            student_model=student_model,
            epsilon=0.0,
        )
        selected = q.select_category()
        if selected == 'Syntax':
            out.add('PASS', 'Q-learning startovny vyber', f'Greedy vybral {selected} ako najslabsiu kategoriu.')
        else:
            out.add('FAIL', 'Q-learning startovny vyber', f'Ocakavane Syntax, dostal som {selected}.')

        old_state = q.get_state_key()
        q.ensure_state_exists(old_state)
        old_q = q.get_q_table()[old_state]['Syntax']

        old_k = q.get_knowledge_estimate().get('Syntax', 0.5)
        predicted_new_k = q._estimate_next_knowledge('Syntax', True)
        r_true = q.calculate_reward(True, old_k, predicted_new_k)
        predicted_wrong_k = q._estimate_next_knowledge('Syntax', False)
        r_false = q.calculate_reward(False, old_k, predicted_wrong_k)

        if r_true > r_false:
            out.add('PASS', 'Q-learning reward logika', f'Correct reward je lepsi: correct={r_true:.4f}, incorrect={r_false:.4f}.')
        else:
            out.add('FAIL', 'Q-learning reward logika', f'Reward nevychadza rozumne: correct={r_true:.4f}, incorrect={r_false:.4f}.')

        q.update_after_answer(question_id=1, category='Syntax', correct=True, question_order=1)
        new_q = q.get_q_table()[old_state]['Syntax']
        if new_q != old_q:
            out.add('PASS', 'Q-learning update q hodnoty', f'Q({old_state}, Syntax) sa zmenilo {old_q:.4f} -> {new_q:.4f}.')
        else:
            out.add('FAIL', 'Q-learning update q hodnoty', f'Q({old_state}, Syntax) sa nezmenilo {old_q:.4f} -> {new_q:.4f}.')
        

    # POMDP
    random.seed(123)
    p1 = POMDP(categories=categories, student_model=student_model)
    random.seed(123)
    p2 = POMDP(categories=categories, student_model=student_model)

    action1 = TutorAction('Syntax')
    action2 = TutorAction('Syntax')

    before_true = dict(p1.belief['Syntax'])
    before_false = dict(p2.belief['Syntax'])

    _, reward_true = p1.step_with_action(action1, TutorObservation(True))
    _, reward_false = p2.step_with_action(action2, TutorObservation(False))

    state_true = (p1.current_state.category, p1.current_state.knowledge_level)
    state_false = (p2.current_state.category, p2.current_state.knowledge_level)

    if state_true != state_false or p1.belief['Syntax'] != p2.belief['Syntax']:
        out.add(
            'PASS',
            'POMDP transition vs observation',
            f'Correct a incorrect viedli k odlisnemu belief/state: {state_true} vs {state_false}.'
        )
    else:
        out.add(
            'FAIL',
            'POMDP transition vs observation',
            f'Po correct aj incorrect ostal rovnaky belief/state: {state_true}.'
        )

    belief_size = len(p1.belief['Syntax'])
    if belief_size == 3:
        out.add('PASS', 'POMDP belief priestor', f'Belief pre Syntax obsahuje 3 levely: {p1.belief["Syntax"]}.')
    else:
        out.add('FAIL', 'POMDP belief priestor', f'Belief pre Syntax nema 3 levely: {p1.belief["Syntax"]}.')

    if p1.expected_mastery('Syntax') > p2.expected_mastery('Syntax'):
        out.add(
            'PASS',
            'POMDP mastery po odpovedi',
            f'Po correct je mastery vyssie ({p1.expected_mastery("Syntax"):.4f}) ako po incorrect ({p2.expected_mastery("Syntax"):.4f}).'
        )
    else:
        out.add(
            'FAIL',
            'POMDP mastery po odpovedi',
            f'Mastery po correct nie je vyssie: correct={p1.expected_mastery("Syntax"):.4f}, incorrect={p2.expected_mastery("Syntax"):.4f}.'
        )

    if reward_true > reward_false:
        out.add(
            'PASS',
            'POMDP reward logika',
            f'Reward po correct je lepsi: {reward_true:.4f} > {reward_false:.4f}.'
        )
    else:
        out.add(
            'FAIL',
            'POMDP reward logika',
            f'Reward po correct nie je lepsi: {reward_true:.4f} <= {reward_false:.4f}.'
        )
        
    report_path = BASE / 'test_checker_algorithms_report.txt'
    out.write(report_path)
    counts = out.print()
    return 1 if counts['FAIL'] > 0 else 0

if __name__ == '__main__':
    sys.exit(main())
