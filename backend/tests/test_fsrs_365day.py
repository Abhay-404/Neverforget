"""
365-day UPSC revision simulation — full year prep cycle.
Tests FSRS with realistic student behavior: varying card intake,
missed days, random ratings, and separate new/review caps.

Run: docker compose exec backend python tests/test_fsrs_365day.py
"""
import random
from collections import defaultdict
from fsrs import FSRSScheduler, MemoryState

random.seed(7)
s = FSRSScheduler()

TOTAL_DAYS = 365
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


# Missed days: ~1-3 per week + occasional breaks
missed_days = set()
for week in range(53):
    base = week * 7
    possible = [d for d in range(base, min(base + 7, TOTAL_DAYS))]
    miss_count = random.choices([0, 1, 2, 3], weights=[20, 40, 30, 10])[0]
    if possible and miss_count > 0:
        missed_days.update(random.sample(possible, k=min(miss_count, len(possible))))
missed_days.update(range(45, 49))     # 4-day sick break month 2
missed_days.update(range(180, 185))   # 5-day break mid-year
missed_days.update(range(300, 303))   # 3-day break month 10
missed_days = {d for d in missed_days if d < TOTAL_DAYS}


def cards_to_add(day):
    if day in missed_days:
        return 0
    month = day // 30
    if month < 3:
        return random.randint(20, 40)
    elif month < 6:
        return random.randint(15, 30)
    elif month < 9:
        return random.randint(8, 20)
    elif month < 11:
        return random.randint(3, 10)
    else:
        return random.randint(0, 5)


total_reviews = 0
total_added = 0
ratings_count = {'again': 0, 'hard': 0, 'good': 0, 'easy': 0}
streak = 0
max_streak = 0
last_study_day = -2
capped_days = 0
backlog_days = 0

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

        if len(review_cards) > REVIEW_CAP or len(new_cards) > NEW_CAP:
            capped_days += 1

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
    if overdue > 0 and not is_missed:
        backlog_days += 1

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
print("   NEVERFORGET — 365-DAY UPSC REVISION SIMULATION")
print("=" * 70)

print(f"""
STUDENT PROFILE
  Duration:             {TOTAL_DAYS} days (1 year)
  Days studied:         {study_days} / {TOTAL_DAYS} ({study_days/TOTAL_DAYS*100:.0f}%)
  Days missed:          {len(missed_days)}
  Best streak:          {max_streak} days
  Days hit review cap:  {capped_days}
  Days with backlog:    {backlog_days}

CARD STATISTICS
  Total cards created:  {total_added}
  Total reviews done:   {total_reviews}
  Avg reviews/study day:{total_reviews / study_days:.0f}
  Avg new cards/study:  {total_added / study_days:.0f}
  Reviews per card:     {total_reviews / total_added:.1f} avg
""")

print("RATING DISTRIBUTION")
for r in ['again', 'hard', 'good', 'easy']:
    pct = ratings_count[r] / total_reviews * 100
    bar = '#' * int(pct / 2)
    label = {'again': 'Forgot', 'hard': 'Struggled', 'good': 'Easy', 'easy': 'Too Easy'}[r]
    print(f"  {label:12s} {ratings_count[r]:6d} ({pct:4.1f}%) {bar}")

# Monthly breakdown
print("\nMONTHLY BREAKDOWN")
print(f"  {'Month':>7s}  {'Added':>6s}  {'Reviews':>7s}  {'Avg Due':>7s}  {'Backlog':>7s}  {'Retention':>9s}")
for month in range(12):
    start = month * 30
    end = min(start + 30, TOTAL_DAYS)
    m_added = sum(daily_stats[d]['due_new'] for d in range(start, end) if not daily_stats[d]['missed'])
    m_reviewed = sum(daily_stats[d]['reviewed'] for d in range(start, end))
    m_due_avg = sum(daily_stats[d]['due_review'] + daily_stats[d]['due_new'] for d in range(start, end)) / (end - start)
    m_backlog = max(daily_stats[d]['backlog'] for d in range(start, end))
    m_ret = sum(daily_stats[d]['retention'] for d in range(start, end)) / (end - start)
    print(f"  Month {month+1:2d}  {m_added:5d}  {m_reviewed:7d}  {m_due_avg:7.0f}  {m_backlog:7d}  {m_ret:8.1%}")

# Subject coverage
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
    print(f"  {subj:20s}  {ss['total']:4d} cards, avg stability: {avg_s:6.0f}d, avg reviews: {avg_r:.1f}")

# Retention on exam day
print(f"\nRETENTION ON EXAM DAY (Day {TOTAL_DAYS})")
buckets = {'>=90%': 0, '80-89%': 0, '70-79%': 0, '60-69%': 0, '50-59%': 0, '<50%': 0, 'never_seen': 0}
for c in cards:
    if c['last_review'] is None:
        buckets['never_seen'] += 1
        continue
    elapsed = TOTAL_DAYS - c['last_review']
    r = s.calculate_retrievability(c['stability'], elapsed) if c['stability'] > 0 else 0
    if r >= 0.9: buckets['>=90%'] += 1
    elif r >= 0.8: buckets['80-89%'] += 1
    elif r >= 0.7: buckets['70-79%'] += 1
    elif r >= 0.6: buckets['60-69%'] += 1
    elif r >= 0.5: buckets['50-59%'] += 1
    else: buckets['<50%'] += 1

for b, count in buckets.items():
    pct = count / len(cards) * 100
    bar = '#' * int(pct / 2)
    print(f"  {b:12s} {count:5d} ({pct:5.1f}%) {bar}")

# Workload timeline
print("\nWORKLOAD TIMELINE")
print(f"  {'Day':>5s}  {'Total':>6s}  {'Due':>5s}  {'Done':>5s}  {'Backlog':>7s}  {'Retention':>9s}  Note")
key_days = [0, 14, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 350, 364]
for d in key_days:
    if d >= TOTAL_DAYS:
        continue
    ds = daily_stats[d]
    total_due = ds['due_review'] + ds['due_new']
    note = 'MISSED' if ds['missed'] else ('CAPPED' if total_due > 230 else '')
    print(f"  Day {d:3d}  {ds['total']:5d}  {total_due:5d}  {ds['reviewed']:5d}  {ds['backlog']:7d}  {ds['retention']:8.1%}  {note}")

# Card maturity
review_dist = defaultdict(int)
for c in cards:
    bucket = min(c['review_count'], 15)
    review_dist[bucket] += 1

print("\nCARD MATURITY")
for n in sorted(review_dist.keys()):
    label = f"{n}+" if n == 15 else f"{n}"
    bar = '#' * (review_dist[n] // 10)
    print(f"  {label:3s} reviews: {review_dist[n]:5d} cards {bar}")

# Verdict
peak_day = max(range(TOTAL_DAYS), key=lambda d: daily_stats[d]['due_review'] + daily_stats[d]['due_new'])
peak_due = daily_stats[peak_day]['due_review'] + daily_stats[peak_day]['due_new']
avg_daily = total_reviews / study_days
final_ret = daily_stats[TOTAL_DAYS - 1]['retention']

if final_ret >= 0.80: verdict = "EXAM READY"
elif final_ret >= 0.70: verdict = "GOOD SHAPE"
elif final_ret >= 0.60: verdict = "NEEDS SPRINT"
else: verdict = "AT RISK"

print(f"""
{'=' * 70}
VERDICT: {verdict}

  Exam day retention:     {final_ret:.1%}
  Total knowledge base:   {total_added} cards across {len(subjects)} subjects
  Peak daily load:        {peak_due} cards on day {peak_day}
  Avg daily workload:     {avg_daily:.0f} cards/day
  Cards reviewed 5+ times:{sum(1 for c in cards if c['review_count'] >= 5)} / {len(cards)} ({sum(1 for c in cards if c['review_count'] >= 5)/len(cards)*100:.0f}%)
  Cards never reviewed:   {sum(1 for c in cards if c['review_count'] == 0)}
{'=' * 70}
""")
