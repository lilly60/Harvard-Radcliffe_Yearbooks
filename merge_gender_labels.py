"""
Build Cleaned CSVs/people.csv with the gender column filled in for every year.

Steps:
  1. Read people.csv from CSV output (the relational_database output). That file is not changed.
  2. Fill in house for the 1968 people with no house (the "name only" entries),
     using the house page ranges in Reference data/house page numbers/house_pages_1968.csv.
  3. 1968-1970: Radcliffe -> "woman", every other house -> "man". gender_method = "given".
  4. 1971-1974: gender comes from the hand labels in Reference data/gender by inspection/.
     gender_method = "by inspection".
  5. Save to Cleaned CSVs/people.csv.

Run:  /opt/miniconda3/bin/python merge_gender_labels.py
"""
from pathlib import Path   # Python standard library: https://docs.python.org/3/library/pathlib.html
import pandas as pd        # pandas: https://pandas.pydata.org/docs/

DATA = Path(__file__).resolve().parent.parent / "data"
PEOPLE_IN = DATA / "CSV output" / "people.csv"
HOUSE_PAGES = DATA / "Reference data" / "house page numbers" / "house_pages_1968.csv"
LABEL_FOLDER = DATA / "Reference data" / "gender by inspection"
PEOPLE_OUT = DATA / "Cleaned CSVs" / "people.csv"

GIVEN_YEARS = ["1968", "1969", "1970"]
INSPECTED_YEARS = ["1971", "1972", "1973", "1974"]

# Read everything as text, and keep empty cells as "" (not NaN).
# pandas.read_csv: https://pandas.pydata.org/docs/reference/api/pandas.read_csv.html
people = pd.read_csv(PEOPLE_IN, dtype=str, keep_default_na=False)


# ---- Step 2: fill 1968 houses from the page ranges ----------------------------
house_pages = pd.read_csv(HOUSE_PAGES, dtype=str, keep_default_na=False)

def page_position(image, side):
    """Turn image number + side into one number that counts up through the book:
    image 12 L -> 24, image 12 R -> 25."""
    return int(image) * 2 + (1 if side == "R" else 0)

def house_from_pages(image, side):
    """The house whose page range contains this image and side."""
    position = page_position(image.replace("image", ""), side)
    for row in house_pages.itertuples():  # DataFrame.itertuples: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.itertuples.html
        start = page_position(row.first_image, row.first_side)
        end = page_position(row.last_image, row.last_side)
        if start <= position <= end:
            return row.house
    return ""

no_house = (people["year"] == "1968") & (people["house"] == "")
for i in people.index[no_house]:
    people.loc[i, "house"] = house_from_pages(people.loc[i, "image"], people.loc[i, "side"])  # DataFrame.loc: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.loc.html
    flags = people.loc[i, "parse_flags"]
    people.loc[i, "parse_flags"] = (flags + "; " if flags else "") + "house from house page numbers"
print(f"Step 2: filled house for {no_house.sum()} people in 1968")


# ---- Step 3: 1968-1970, gender given by house -----------------------------------
given = people["year"].isin(GIVEN_YEARS)  # Series.isin: https://pandas.pydata.org/docs/reference/api/pandas.Series.isin.html
still_blank = given & (people["house"] == "")
if still_blank.any():
    raise SystemExit(f"Stopped: {still_blank.sum()} people in 1968-70 still have no house")

people.loc[given & (people["house"] == "Radcliffe"), "gender"] = "woman"
people.loc[given & (people["house"] != "Radcliffe"), "gender"] = "man"
people.loc[given, "gender_method"] = "given"


# ---- Step 4: 1971-1974, gender from the hand labels -----------------------------
# Every CSV in the "gender by inspection" folder, stacked into one table.
# pandas.concat: https://pandas.pydata.org/docs/reference/api/pandas.concat.html
label_files = sorted(LABEL_FOLDER.glob("*.csv"))
labels = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False) for f in label_files])
print(f"Step 4: read {len(labels)} labels from {[f.name for f in label_files]}")

# A lookup from id to gender (like OpenRefine's cross()).
# DataFrame.set_index: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.set_index.html
# Series.map: https://pandas.pydata.org/docs/reference/api/pandas.Series.map.html
gender_by_id = labels.set_index("id")["gender"]
inspected = people["year"].isin(INSPECTED_YEARS)

missing = inspected & ~people["id"].isin(gender_by_id.index)
if missing.any():
    raise SystemExit(f"Stopped: {missing.sum()} people in 1971-74 have no label")

people.loc[inspected, "gender"] = people.loc[inspected, "id"].map(gender_by_id)
people.loc[inspected, "gender_method"] = "by inspection"


# ---- Step 5: save -------------------------------------------------------------
# DataFrame.to_csv: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.to_csv.html
people.to_csv(PEOPLE_OUT, index=False)
print(f"Step 5: saved {len(people)} people to {PEOPLE_OUT}\n")

# pandas.crosstab: https://pandas.pydata.org/docs/reference/api/pandas.crosstab.html
print(pd.crosstab([people["year"], people["gender_method"]], people["gender"]))
