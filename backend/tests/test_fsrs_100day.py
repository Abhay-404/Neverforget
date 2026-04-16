"""
100-day UPSC revision simulation — tests whether FSRS works
for a real student adding cards daily, missing some days, rating randomly.

Run: docker compose exec backend python tests/test_fsrs_100day.py
"""
import random
from collections import defaultdict
from fsrs import FSRSScheduler, MemoryState

random.seed(42)
s = FSRSScheduler()

TOTAL_DAYS = 100
EXAM_DAY = 100
NEW_CAP = 30
REVIEW_CAP = 200

cards = []
card_id = 0
subjects = ['History', 'Geography', 'Polity', 'Economy', 'Environment', 'Science', 'Current Affairs']
daily_stats = {}


def pick_rating(review_count):
    if review_count == 0:
        return random.choices(['again', 'hard', 'good', 'easy'], weights=[15, 30, 45, 10])[0]
    elif review_count <= 2:
        return random.choices(['again', 'hard', 'good', 'easy'], weights=[10, 20, 55, 15])[0]
    else:
        return random.choices(['again', 'hard', 'good', 'easy'], weights=[5, 10, 55, 30])[0]


# Missed days
missed_days = set()
for week in range(15):
    miss = random.sample(range(week * 7, min(week * 7 + 7, TOTAL_DAYS)), k=random.randint(0, 2))
    missed_days.update(miss)
missed_days.update([39, 40, 41])
missed_days = {d for d in missed_days if d < TOTAL_DAYS}


def cards_to_add(day):
    if day in missed_days:
        return 0
    if day % 7 == 6:
        return random.randint(5, 10)
    if day < 20:
        return random.randint(15, 25)
    elif day < 60:
        return random.randint(10, 20)
    else:
        return random.randint(3, 10)


total_reviews = 0
total_added = 0
ratings_count = {'again': 0, 'hard': 0, 'good': 0, 'easy': 0}
streak = 0
max_streak = 0
last_study_day = -2

for day in range(TOTAL_DAYS):
    new_count = cards_to_add(day)
    for _ in range(new_count):
        cards.append({
            'stability': 0.0, 'difficulty': 0.3,
            'due_day': day, 'last_review': None,
            'review_count': 0, 'subject': random.choice(subjects),
        })
        card_id += 1
    total_added += new_count

    new_cards = [c for c in cards if c['due_day'] <= day and c['last_review'] is None]
    review_cards = [c for c in cards if c['due_day'] <= day and c['last_review'] is not None]
    review_cards.sort(key=lambda c: c['due_day'])

    is_missed = day in missed_days
    reviewed = 0

    if not is_missed:
        to_review = review_cards[:REVIEW_CAP]
        to_new = new_cards[:NEW_CAP]
        batch = to_review + to_new

        for c in batch:
            ms = MemoryState()
            ms.stability = c['stability']
            ms.difficulty = c['difficulty']
            elapsed = (day - c['last_review']) if c['last_review'] is not None else 0

            rating = pick_rating(c['review_count'])
            new_ms = s.update_states(ms, elapsed, rating, 5000, 3)
            interval, _ = s.schedule_next_review(new_ms)

            c['stability'] = new_ms.stability
            c['difficulty'] = new_ms.difficulty
            c['due_day'] = day + max(1, int(interval))
            c['last_review'] = day
            c['review_count'] += 1
            ratings_count[rating] += 1
            total_reviews += 1
            reviewed += 1

        if last_study_day == day - 1:
            streak += 1
        else:
            streak = 1
        last_study_day = day
        if streak > max_streak:
            max_streak = streak

    overdue = len([c for c in cards if c['due_day'] <= day and c.get('last_review') != day])
    rets = []
    for c in cards:
        if c['last_review'] is not None and c['stability'] > 0:
            r = s.calculate_retrievability(c['stability'], day - c['last_review'])
            rets.append(r)
    avg_ret = sum(rets) / len(rets) if rets else 0

    daily_stats[day] = {
        'total': len(cards), 'due_review': len(review_cards), 'due_new': len(new_cards),
        'reviewed': reviewed, 'backlog': overdue, 'retention': avg_ret, 'missed': is_missed,
    }

# === REPORT ===
study_days = TOTAL_DAYS - len(missed_days)

print("=" * 70)
print("   NEVERFORGET — 100-DAY UPSC REVISION SIMULATION")
print("=" * 70)

print(f"""
STUDENT PROFILE
  Duration:           {TOTAL_DAYS} days
  Days studied:       {study_days} / {TOTAL_DAYS}
  Days missed:        {len(missed_days)} (weekends, busy, sick)
  Best streak:        {max_streak} days

CARD STATISTICS
  Total cards added:  {total_added}
  Total reviews done: {total_reviews}
  Avg reviews/day:    {total_reviews / study_days:.0f} (on study days)
  Reviews per card:   {total_reviews / total_added:.1f} avg
""")

print("RATING DISTRIBUTION")
for r in ['again', 'hard', 'good', 'easy']:
    pct = ratings_count[r] / total_reviews * 100
    bar = '#' * int(pct / 2)
    label = {'again': 'Forgot', 'hard': 'Struggled', 'good': 'Easy', 'easy': 'Too Easy'}[r]
    print(f"  {label:12s} {ratings_count[r]:5d} ({pct:4.1f}%) {bar}")

# Subject breakdown
subj_stats = defaultdict(lambda: {'total': 0, 'avg_stability': [], 'avg_reviews': []})
for c in cards:
    subj_stats[c['subject']]['total'] += 1
    if c['stability'] > 0:
        subj_stats[c['subject']]['avg_stability'].append(c['stability'])
    subj_stats[c['subject']]['avg_reviews'].append(c['review_count'])

print("\nSUBJECT COVERAGE (exam day)")
for subj in subjects:
    ss = subj_stats[subj]
    avg_s = sum(ss['avg_stability']) / len(ss['avg_stability']) if ss['avg_stability'] else 0
    avg_r = sum(ss['avg_reviews']) / len(ss['avg_reviews']) if ss['avg_reviews'] else 0
    print(f"  {subj:20s}  {ss['total']:3d} cards, avg stability: {avg_s:5.0f}d, avg reviews: {avg_r:.1f}")

# Retention on exam day
print(f"\nRETENTION ON EXAM DAY (Day {EXAM_DAY})")
buckets = {'>=90%': 0, '70-89%': 0, '50-69%': 0, '<50%': 0, 'never_reviewed': 0}
for c in cards:
    if c['last_review'] is None:
        buckets['never_reviewed'] += 1
        continue
    elapsed = EXAM_DAY - c['last_review']
    r = s.calculate_retrievability(c['stability'], elapsed) if c['stability'] > 0 else 0
    if r >= 0.9: buckets['>=90%'] += 1
    elif r >= 0.7: buckets['70-89%'] += 1
    elif r >= 0.5: buckets['50-69%'] += 1
    else: buckets['<50%'] += 1

for b, count in buckets.items():
    pct = count / len(cards) * 100
    bar = '#' * int(pct / 2)
    print(f"  {b:16s} {count:4d} cards ({pct:4.1f}%) {bar}")

# Workload timeline
print("\nDAILY WORKLOAD TIMELINE")
print(f"  {'Day':>5s}  {'Cards':>6s}  {'Due':>5s}  {'Done':>5s}  {'Backlog':>7s}  {'Retention':>9s}  Note")
for d in list(range(0, 100, 10)) + [99]:
    ds = daily_stats[d]
    total_due = ds['due_review'] + ds['due_new']
    note = 'MISSED' if ds['missed'] else ''
    print(f"  Day {d:3d}  {ds['total']:5d}  {total_due:5d}  {ds['reviewed']:5d}  {ds['backlog']:7d}  {ds['retention']:8.1%}  {note}")

# Card maturity
review_dist = defaultdict(int)
for c in cards:
    bucket = min(c['review_count'], 10)
    review_dist[bucket] += 1

print("\nCARD MATURITY")
for n in sorted(review_dist.keys()):
    label = f"{n}+" if n == 10 else str(n)
    bar = '#' * (review_dist[n] // 5)
    print(f"  {label:3s} reviews: {review_dist[n]:4d} cards {bar}")

# Verdict
final_ret = daily_stats[99]['retention']
if final_ret >= 0.80: verdict = "EXAM READY"
elif final_ret >= 0.70: verdict = "GOOD SHAPE"
elif final_ret >= 0.60: verdict = "NEEDS SPRINT"
else: verdict = "AT RISK"

print(f"""
{'=' * 70}
VERDICT: {verdict}
  Overall retention on exam day: {final_ret:.1%}
  Total knowledge: {total_added} concepts across {len(subjects)} subjects
{'=' * 70}
""")
