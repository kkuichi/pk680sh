from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql import func


db = SQLAlchemy()

# Študent
class Student(db.Model):
    __tablename__ = "students"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    surname = db.Column(db.String(100), nullable=False)
    login = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    answers = db.relationship("StudentAnswer", backref="student", lazy=True)
    summaries = db.relationship("TestSummary", backref="student", lazy=True)
    self_assessment = db.relationship("StudentSelfAssessment", backref="student", uselist=False)

class StudentSelfAssessment(db.Model):
    __tablename__ = "student_self_assessment"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False, unique=True)
    python_experience = db.Column(db.String(50), nullable=False)
    python_frequency = db.Column(db.String(50), nullable=False)
    python_projects = db.Column(db.String(50), nullable=False)
    theory_vs_practice = db.Column(db.String(50), nullable=False)
    ai_usage = db.Column(db.String(50), nullable=False)

# CODE otázky (final_dataset.csv)
class CodeQuestion(db.Model):
    __tablename__ = "code_questions"
    id = db.Column(db.Integer, primary_key=True)
    instruction = db.Column(db.Text, nullable=False)
    input_data = db.Column(db.Text)
    output = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(100), nullable=False)
    subcategory = db.Column(db.String(100))
    incorrect_output = db.Column(db.Text)

# MCQ otázky (final_MCQ.csv)
class MCQQuestion(db.Model):
    __tablename__ = "mcq_questions"
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(100), nullable=False)
    subcategory = db.Column(db.String(100))

    opt_a = db.Column(db.Text, nullable=False)
    opt_b = db.Column(db.Text, nullable=False)
    opt_c = db.Column(db.Text, nullable=False)
    opt_d = db.Column(db.Text, nullable=False)

    # "A, B, C, D
    correct = db.Column(db.String(1), nullable=False)

# Odpovede študenta
class StudentAnswer(db.Model):
    __tablename__ = "student_answers"
    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)

    question_type = db.Column(db.String(10), nullable=False)   # "code" | "mcq"
    question_ref_id = db.Column(db.Integer, nullable=False)    # id v code_questions alebo mcq_questions

    category = db.Column(db.String(100), nullable=False)
    subcategory = db.Column(db.String(100))

    answer_code = db.Column(db.Text, nullable=False)           # použijeme aj pre MCQ 
    is_correct = db.Column(db.Boolean, nullable=False)

    test_type = db.Column(db.String, default="main")
    test_session = db.Column(db.String, nullable=True)

"""
class StudentAnswer(db.Model):
    __tablename__ = "student_answers"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("questions.id"), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    answer_code = db.Column(db.Text, nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False)
    test_type = db.Column(db.String, default="main")
    test_session = db.Column(db.String, nullable=True)
"""

# Agregovaná metrika
class TestSummary(db.Model):
    __tablename__ = "test_summaries"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    test_type = db.Column(db.String, nullable=False)
    test_session = db.Column(db.String, nullable=True)
    category = db.Column(db.String, nullable=False)
    total_answers = db.Column(db.Integer, default=0)
    correct_answers = db.Column(db.Integer, default=0)
    incorrect_answers = db.Column(db.Integer, default=0)

    @property
    def accuracy(self):
        if self.total_answers == 0:
            return 0.0
        return round(self.correct_answers / self.total_answers, 2)
    
# Dotazník
class StudentFeedback(db.Model):
    __tablename__ = "student_feedback"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    session_id = db.Column(db.Integer, db.ForeignKey("test_runs.id"), nullable=True)
    gender = db.Column(db.String(20))
    age = db.Column(db.Integer)
    experience = db.Column(db.String(50))
    field_of_study = db.Column(db.String(100))
    understand_questions = db.Column(db.String(20))
    easy_navigation = db.Column(db.String(20))
    motivation_level = db.Column(db.String(20))
    helpful_feedback = db.Column(db.String(20))
    overall_usefulness = db.Column(db.String(20))
    difficulty_match = db.Column(db.String(20))
    improved_skills = db.Column(db.String(20))
    time_spent = db.Column(db.String(50))
    future_interest = db.Column(db.String(20))
    ui_satisfaction = db.Column(db.String(20))
    improvement_suggestion = db.Column(db.Text)
    hints_helpful = db.Column(db.String(30))
    hints_clear = db.Column(db.String(30))
    chat_understanding = db.Column(db.String(30))
    chat_relevance = db.Column(db.String(30))
    preferred_support = db.Column(db.String(30))
    combined_support_effect = db.Column(db.String(30))
    hints_best_part = db.Column(db.Text)
    chat_best_or_problematic = db.Column(db.Text)

class Session(db.Model):
    __tablename__ = "test_runs"

    id = db.Column(db.Integer, primary_key=True)

    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False, index=True)
    # tak random, q_learning, pomdp alebo bkt
    algorithm = db.Column(db.String(30), nullable=False, default="none", index=True)
    # "predtest" | "main"
    test_type = db.Column(db.String(20), nullable=False, index=True)

    # "in_progress" | "finished"
    status = db.Column(db.String(20), nullable=False, default="in_progress", index=True)

    # JSONB savegame
    state = db.Column(JSONB, nullable=False, default=dict)

    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_seen_at = db.Column(db.DateTime(timezone=True), server_default=func.now(), nullable=False)

    student = db.relationship("Student", backref=db.backref("test_runs", lazy=True))