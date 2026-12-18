"""Label each activity name in the cleaned activities table.

Reads   data/Cleaned CSVs/activities_cleaned.csv   (made by clean_activities.py)
Writes  data/Cleaned CSVs/activity_labels.csv
        data/Cleaned CSVs/activity_label_lists.md   (every name in each category, for reading)

One row per activity name, with:
  entries  how many rows (person-entries) have that activity, across all years
  label    one of: 3 or fewer entries / theatrical production / honor/scholarship / sports,
           or blank for everything else

Each activity gets one label. If more than one fits, the first one in this
order wins:
  1. 3 or fewer entries    (entries <= 3, whatever the activity is)
  2. theatrical production (a play, opera or show, not a theatre group)
  3. honor/scholarship
  4. sports

Script written with Claude (Anthropic).

Run from a terminal:   python label_activities.py
"""
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'data'
IN_FILE = DATA / 'Cleaned CSVs' / 'activities_cleaned.csv'
OUT_FILE = DATA / 'Cleaned CSVs' / 'activity_labels.csv'
LISTS_FILE = DATA / 'Cleaned CSVs' / 'activity_label_lists.md'
FEW_ENTRIES = 3   # activities with this many entries or fewer get the label below
FEW_LABEL = f'{FEW_ENTRIES} or fewer entries'
PLAY_LIST = HERE / 'cleaning_review' / 'item9c_plays.csv'


def fix_apostrophes(text):
    """Same as step 1f of clean_activities.py: curly ’ and ‘ become a straight '."""
    return text.replace('’', "'").replace('‘', "'")


# ---------------------------------------------------------------------------
# Theatrical productions
# ---------------------------------------------------------------------------

# Plays found by reading the names that appear 2+ times and their context
# (the other activities the same people list). Theatre groups, such as
# Harvard Dramatic Club and Gilbert and Sullivan Players, are not productions.
PLAYS_BY_HAND = [
    "Midsummer Night's Dream", 'Bonds of Interest', 'The Island', 'Mother Courage', 'Poor Bitos',
    'Toys in the Attic', 'H.M.S. Pinafore', 'Funny Girl', 'The Empire Builders', 'Look Back in Anger',
    'Measure for Measure', 'The Mikado', 'Pirates of Penzance', 'Man of Mode', 'Princess Ida',
    'Christmas Play', 'Much Ado About Nothing', 'Patience', "Next Time I'll Sing to You", 'Trojan Women',
    'Benito Cereno', 'The Imaginary Invalid', 'Take Me Along', 'She Stoops to Conquer', 'Ruddigore',
    'The Proposition', "All the Queen's Men", 'Lysistrata', 'Women Beware Women', 'The Dumbwaiter',
    'Woyzeck', 'The Master Builder', 'Masterbuilder', 'Beyond the Fringe', 'The Bald Soprano',
    'Romeo and Juliet', 'The Plough and the Stars', 'A Flea in Her Ear', 'Volpone', 'Suddenly Last Summer',
    'The Philanderer', 'Angel Street', 'Die Fledermaus', 'Homage to Hector', 'Noon', 'Suffragette',
    'The Promise', 'Baal', 'The Lover', 'A Taste of Honey', "Man's Best Friend", 'Married Alive',
    'Dream Play', 'A Dream Play', 'Patrician Non-Entity in a Box', 'Tartuffe', 'Curlew River',
    'On The High Road', 'The Collection', 'Hippolytus', 'Canterbury Tales', 'Yeomen of the Guard',
    'Mikado (Gilbert and Sullivan)', 'A Lily in Little India', 'Fidelio', 'Until the Monkey Comes',
    'The Birthday Party', 'The Victors', 'The Critic', 'Alice in Wonderland', 'The Three Sisters',
    'Kirkland House Christmas Play', 'Prince Erie', 'Nixon', 'Confessional',
    'Burnering', 'Miss Julie', 'Purgatory', 'The Measures Taken',
]
NOT_PLAYS = ['Loeb', 'Agassiz']   # theatre buildings, not productions

HOUSE_OR_STAGE = (r'Adams|Cabot|Currier|Dudley|Dunster|Eliot|Kirkland|Leverett|Lowell|Mather|Quincy|Winthrop'
                  r'|North|South|Loeb|Agassiz|Grant[- ]in[- ]Aid')
THEATRE_GROUP = r'(?i)drama|dramatic|theat|loeb|grant-in-aid|productions|players|opera society|playwrights'
ORGANIZATION_WORDS = r'(?i)committee|club|society|association|council|house|scholar|team|band|orchestra|chorus|glee|staff|board'


def load_play_titles(activities):
    titles = set(PLAYS_BY_HAND)
    # every play title chosen in cleaning step 9c
    plays = pd.read_csv(PLAY_LIST, dtype=str, keep_default_na=False)
    titles |= {fix_apostrophes(t) for name in plays.new_name for t in name.split(' || ')}
    # names whose original text ends with a house or Loeb in at least half of their rows ("Peter Pan, Eliot")
    ends_with_house = activities.raw_item.str.contains(rf', ?(?:{HOUSE_OR_STAGE})(?: House)?\.?$', regex=True)
    share = ends_with_house.groupby(activities.activity).mean()
    titles |= {a for a, s in share.items() if s >= 0.5 and not re.search(ORGANIZATION_WORDS, a)}
    return titles - set(NOT_PLAYS)


def is_production(name, titles):
    if name in titles:
        return True
    group = re.match(r'^(.+?):', name)
    if group and re.search(THEATRE_GROUP, group.group(1)):
        return True                                                        # "Loeb Experimental Theatre: Escurial"
    if re.search(rf'\((?:{HOUSE_OR_STAGE})[^)]*\)\s*$', name):
        return True                                                        # "Andorra (Adams)"
    if re.search(rf'\s—\s.*(?:{HOUSE_OR_STAGE}|Drama)', name):
        return True                                                        # "Play — Lowell House Drama"
    return False


# ---------------------------------------------------------------------------
# Honors / scholarships and sports
# ---------------------------------------------------------------------------

HONOR = re.compile(r"(?i)scholar|prize|award|\bgrant\b|fellowship|honor society|honorary|phi beta kappa|detur"
                   r"|national merit|dean'?s list|merit|medal|finalist|rhodes|marshall|woodrow wilson|cum laude"
                   r"|westinghouse")
NOT_HONOR = re.compile(r'(?i)grant[- ]in[- ]aid|christian fellowship|fellowship of|student fellowship'
                       r'|committee of asian scholars|international honors program')

SPORT = re.compile(r'(?i)\b(foot ?ball|soccer|crew|rowing|track|cross[- ]country|hockey|squash|tennis|golf'
                   r'|swim(ming)?|diving|wrestling|fencing|lacrosse|rugby|baseball|softball|basketball|volleyball'
                   r'|water polo|sailing|ski(ing)?|riding|polo|gymnastics|rifle|pistol|boxing|judo|karate'
                   r'|tae kwon do|cycling|bowling|badminton|skating|yacht|outing club|mountaineering|whitewater'
                   r'|parachute|scuba|cricket|ping ?pong|heavyweight|lightweight|varsity|j\. v\.|athletic'
                   r'|intramural|cheerlead\w*|frisbee|weight ?lifting|handball|archery|equestrian)\b')
NOT_SPORT = re.compile(r'(?i)stage crew|light crew|athletic secretary')


# ---------------------------------------------------------------------------

def label(name, entries, play_titles):
    if entries <= FEW_ENTRIES:
        return FEW_LABEL
    if is_production(name, play_titles):
        return 'theatrical production'
    if HONOR.search(name) and not NOT_HONOR.search(name):
        return 'honor/scholarship'
    if SPORT.search(name) and not NOT_SPORT.search(name):
        return 'sports'
    return ''


def main():
    activities = pd.read_csv(IN_FILE, dtype=str, keep_default_na=False)
    counts = activities.activity.value_counts()

    labels = pd.DataFrame({'activity': counts.index, 'entries': counts.values})
    play_titles = load_play_titles(activities)
    labels['label'] = [label(a, n, play_titles) for a, n in zip(labels.activity, labels.entries)]

    labels.to_csv(OUT_FILE, index=False)
    print(f'Wrote {OUT_FILE}: {len(labels)} activities')
    print(labels.label.replace('', '(blank)').value_counts().to_string())
    write_lists(labels)


def write_lists(labels):
    """Every activity name in each category, most entries first, as a markdown file."""
    lines = ['# Activity labels: every name in each category', '',
             f'From `{OUT_FILE.name}` (made by `label_activities.py`). The number in brackets is how many '
             'entries have that activity, across all years.', '']
    sections = [('theatrical production', 'Theatrical productions'), ('honor/scholarship', 'Honors / scholarships'),
                ('sports', 'Sports'), ('', f'No label (more than {FEW_ENTRIES} entries, not in a category)'),
                (FEW_LABEL, FEW_LABEL.capitalize())]
    for lab, title in sections:
        part = labels[labels.label == lab].sort_values(['entries', 'activity'], ascending=[False, True])
        lines += [f'## {title} ({len(part)} activities, {part.entries.sum()} entries)', '']
        lines += [f'- {a} ({n})' for a, n in zip(part.activity, part.entries)] + ['']
    LISTS_FILE.write_text('\n'.join(lines))
    print(f'Wrote {LISTS_FILE}')


if __name__ == '__main__':
    main()
