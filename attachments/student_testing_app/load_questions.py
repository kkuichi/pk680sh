import os
import sys
import pandas as pd
import numpy as np  # pridaj tento import

sys.path.append(os.path.join(os.path.dirname(__file__), "backend"))
from app import app
from models import db, CodeQuestion, MCQQuestion

CODE_CSV = "final_dataset.csv"
MCQ_CSV = "final_MCQ.csv"
MCQ_SEP = ";"

with app.app_context():
    # CODE
    if not CodeQuestion.query.first():
        df = pd.read_csv(CODE_CSV)
        for _, row in df.iterrows():
            q = CodeQuestion(
                id=int(row["ID"]),
                instruction=row["Instruction"],
                input_data=str(row["Input"]),
                output=row["Output"],
                category=row["Category"],
                subcategory=row.get("Subcategory"),
                incorrect_output=row.get("IncorrectOutput"),
            )
            db.session.add(q)
        db.session.commit()
        #print("✅ CODE otázky načítané.")
    else:
        #print("📦 CODE otázky už existujú. Preskakujem.")
        pass

    # MCQ
    if not MCQQuestion.query.first():
        dfm = pd.read_csv(MCQ_CSV, sep=MCQ_SEP)
        
        # ⭐ KĽÚČOVÁ ZMENA: Nahraď NaN prázdnym stringom
        dfm = dfm.fillna("")
        
        for _, row in dfm.iterrows():
            q = MCQQuestion(
                question=row["question"],
                opt_a=str(row["opt_a"]).strip(),  # Ošetrenie
                opt_b=str(row["opt_b"]).strip(),
                opt_c=str(row["opt_c"]).strip(),  # Teraz "" namiesto NaN
                opt_d=str(row["opt_d"]).strip(),  # Teraz "" namiesto NaN
                correct=str(row["answer"]).strip().upper(),
                category=row["category"],
                subcategory=row.get("subcategory") if row.get("subcategory") else None,
            )
            db.session.add(q)
        db.session.commit()
        #print("✅ MCQ otázky načítané.")
    else:
        #print("📦 MCQ otázky už existujú. Preskakujem.")
        pass
