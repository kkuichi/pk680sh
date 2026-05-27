import pandas as pd

MCQ_IN = "MCQ.csv"
FINAL_DATASET_IN = "final_dataset.csv"
MCQ_OUT = "MCQ_mapped.csv"

# 36 -> 13 (master kategórie presne podľa final_dataset.csv)
CATEGORY_MAP = {
    # Basics / syntax / variables / core types
    "PythonVariable": "Syntax",
    "PythonGlobalVsVariable": "Syntax",
    "PythonCoreDataTypes": "Syntax",
    "PythonDataType": "Syntax",
    "PythonNumericTypes": "Mathematics",

    # Operators / math
    "PythonOperators": "Mathematics",
    "PythonBasicOperators": "Mathematics",
    "PythonMath": "Mathematics",

    # Branching / control flow
    "PythonControlFlowAndConditionalLogic": "Branching",

    # Loops
    "PythonForLoop": "Loops",
    "PythonWhileLoop": "Loops",

    # Data structures
    "PythonList": "Data Structures",
    "PythonLists": "Data Structures",
    "PythonListComprehension": "Data Structures",
    "PythonTuples": "Data Structures",
    "PythonDictionary": "Data Structures",
    "PythonSet": "Data Structures",

    # Strings / formatting (berieme ako syntax)
    "PythonString": "Syntax",
    "PythonStrings": "Syntax",
    "PythonFormatting": "Syntax",
    "PythonAdvancedFormatting": "Syntax",

    # Functions / built-ins / modules / sys / regex
    "PythonFunctions": "Functions and Advanced Concepts",
    "PythonBuiltInFunction": "Functions and Advanced Concepts",
    "PythonBuiltInFunctions": "Functions and Advanced Concepts",
    "PythonModules": "Functions and Advanced Concepts",
    "PythonSys": "Functions and Advanced Concepts",
    "PythonRegularExpressions": "Functions and Advanced Concepts",

    # File handling
    "PythonFile": "File Handling",
    "PythonFileHandling": "File Handling",

    # Date/time + analysis-ish
    "PythonDatetime": "Data Analysis",

    # Random / scientific-ish
    "PythonRandom": "Scientific Computing",

    # Exceptions / debugging
    "PythonExceptionHandling": "Testing and Debugging",

    # OOP
    "PythonClassesAndObjects": "Object-Oriented Programming",
    "PythonInheritance": "Object-Oriented Programming",
    "PythonEncapsulation": "Object-Oriented Programming",
    "PythonPolymorphism": "Object-Oriented Programming",
}

def main():
    # master kategórie z final_dataset
    final_df = pd.read_csv(FINAL_DATASET_IN)
    master_categories = set(final_df["Category"].dropna().unique().tolist())

    # MCQ (delimiter ;)
    mcq_df = pd.read_csv(MCQ_IN, sep=";", engine="python")

    # SUBCATEGORY = pôvodná (jemná) kategória
    mcq_df["subcategory"] = mcq_df["category"].astype(str)

    # CATEGORY = master (hrubá) kategória
    mcq_df["category"] = mcq_df["subcategory"].map(CATEGORY_MAP)

    # report chýbajúcich mapovaní
    missing = mcq_df[mcq_df["category"].isna()]["subcategory"].value_counts()
    if len(missing) > 0:
        print("\n❌ CHÝBA MAPOVANIE PRE TIETO MCQ SUBKATEGÓRIE:")
        print(missing.to_string())
        print("\nDoplň ich do CATEGORY_MAP a spusti znova.\n")
        return

    # kontrola, že výsledné category sú v master sete
    out_cats = sorted(mcq_df["category"].unique().tolist())
    extra = [c for c in out_cats if c not in master_categories]
    if extra:
        print("\n⚠️ Tieto namapované kategórie nie sú vo final_dataset master sete:")
        print(extra)
        print("Skontroluj preklepy v CATEGORY_MAP.\n")
        return

    # uloženie
    mcq_df.to_csv(MCQ_OUT, sep=";", index=False)
    print(f"\n✅ Hotovo. Uložené: {MCQ_OUT}")
    print(f"Počet otázok: {len(mcq_df)}")
    print("Kategórie (master):", out_cats)

if __name__ == "__main__":
    main()
