DO $$ 
BEGIN 
   IF NOT EXISTS (SELECT FROM pg_database WHERE datname = 'student_db') THEN 
      CREATE DATABASE student_db;
   END IF;
END $$;

\c student_db

-- Študenti
CREATE TABLE students (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    surname VARCHAR(100) NOT NULL,
    login VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL
);

CREATE TABLE student_self_assessment (
    id SERIAL PRIMARY KEY,
    student_id INTEGER REFERENCES students(id) UNIQUE NOT NULL,
    python_experience VARCHAR(50) NOT NULL,
    python_frequency VARCHAR(50) NOT NULL,
    python_projects VARCHAR(50) NOT NULL,
    theory_vs_practice VARCHAR(50) NOT NULL,
    ai_usage VARCHAR(50) NOT NULL
);

-- Code question
CREATE TABLE code_questions (
    id SERIAL PRIMARY KEY,
    instruction TEXT NOT NULL,
    input_data TEXT,
    output TEXT NOT NULL,
    category VARCHAR(100) NOT NULL,
    subcategory VARCHAR(100),
    incorrect_output TEXT
);

-- MCQ otázky
CREATE TABLE mcq_questions (
    id SERIAL PRIMARY KEY,
    question TEXT NOT NULL,
    category VARCHAR(100) NOT NULL,
    subcategory VARCHAR(100),

    opt_a TEXT NOT NULL,
    opt_b TEXT NOT NULL,
    opt_c TEXT NOT NULL,
    opt_d TEXT NOT NULL,

    correct CHAR(1) NOT NULL
);

-- Otázky Old format
--CREATE TABLE questions (
--    id SERIAL PRIMARY KEY,
--    instruction TEXT NOT NULL,
--    input_data TEXT,
--    output TEXT NOT NULL,
--    category VARCHAR(100) NOT NULL,
--    subcategory VARCHAR(100),
--    incorrect_output TEXT
--);

-- Odpovede

-- Odpovede (bez FK na otázky)
CREATE TABLE student_answers (
    id SERIAL PRIMARY KEY,
    student_id INTEGER REFERENCES students(id) NOT NULL,

    question_type VARCHAR(10) NOT NULL,      -- "code" | "mcq"
    question_ref_id INTEGER NOT NULL,        -- ID v code_questions alebo mcq_questions

    category VARCHAR(100) NOT NULL,
    subcategory VARCHAR(100),

    answer_code TEXT NOT NULL,
    is_correct BOOLEAN NOT NULL,
    test_type VARCHAR NOT NULL,
    test_session VARCHAR
);

-- Zhrnutia
CREATE TABLE test_summaries (
    id SERIAL PRIMARY KEY,
    student_id INTEGER REFERENCES students(id) NOT NULL,
    test_type VARCHAR NOT NULL,
    test_session VARCHAR,
    category VARCHAR NOT NULL,
    total_answers INTEGER DEFAULT 0,
    correct_answers INTEGER DEFAULT 0,
    incorrect_answers INTEGER DEFAULT 0
);

--Dotazník
CREATE TABLE student_feedback (
    id SERIAL PRIMARY KEY,
    student_id INTEGER REFERENCES students(id) NOT NULL,
    session_id INTEGER REFERENCES test_runs(id),
    gender VARCHAR(20),
    age INTEGER,
    experience VARCHAR(50),
    field_of_study VARCHAR(100),
    understand_questions VARCHAR(20),
    easy_navigation VARCHAR(20),
    motivation_level VARCHAR(20),
    helpful_feedback VARCHAR(20),
    overall_usefulness VARCHAR(20),
    difficulty_match VARCHAR(20),
    improved_skills VARCHAR(20),
    time_spent VARCHAR(50),
    future_interest VARCHAR(20),
    ui_satisfaction VARCHAR(20),
    hints_helpful VARCHAR(30),
    hints_clear VARCHAR(30),
    chat_understanding VARCHAR(30),
    chat_relevance VARCHAR(30),
    preferred_support VARCHAR(30),
    combined_support_effect VARCHAR(30),
    hints_best_part TEXT,
    chat_best_or_problematic TEXT,
    improvement_suggestion TEXT
);


CREATE TABLE test_runs (
    id SERIAL PRIMARY KEY,
    student_id INTEGER REFERENCES students(id) NOT NULL,
    algorithm VARCHAR(30) NOT NULL DEFAULT 'none',
    test_type VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'in_progress',
    state JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_test_runs_student_id ON test_runs(student_id);
CREATE INDEX idx_test_runs_algorithm ON test_runs(algorithm);
CREATE INDEX idx_test_runs_test_type ON test_runs(test_type);
CREATE INDEX idx_test_runs_status ON test_runs(status);
