"""
Unit tests for FSRS algorithm — verifies interval progression is correct.

Run: docker compose exec backend python tests/test_fsrs_algorithm.py
"""
from fsrs import FSRSScheduler, MemoryState

s = FSRSScheduler()


def test_first_review():
    """First review should give correct initial intervals."""
    print("=== First Review Intervals ===")
    expected = {'again': (0.5, 1), 'hard': (2, 3), 'good': (4, 6), 'easy': (12, 16)}

    for rating, (min_s, max_s) in expected.items():
        state = s.init_memory_state()
        new = s.update_states(state, 0, rating, 5000, 3)
        interval, _ = s.schedule_next_review(new)
        ok = min_s <= new.stability <= max_s
        status = "PASS" if ok else "FAIL"
        print(f"  [{status}] {rating:6s}: S={new.stability:.1f} (expect {min_s}-{max_s}), interval={interval:.1f}d")
        assert ok, f"{rating}: stability {new.stability} not in [{min_s}, {max_s}]"


def test_good_intervals_grow():
    """Rating 'good' repeatedly should produce growing intervals."""
    print("\n=== Good Intervals Should Grow ===")
    state = s.init_memory_state()
    prev_interval = 0

    for review in range(8):
        elapsed = max(1, s.next_interval(state.stability)) if state.stability > 0 else 0
        state = s.update_states(state, elapsed, 'good', 5000, 3)
        interval, _ = s.schedule_next_review(state)

        ok = interval > prev_interval or review == 0
        status = "PASS" if ok else "FAIL"
        print(f"  [{status}] Review {review+1}: interval={interval:.1f}d (prev={prev_interval:.1f}d)")
        assert ok, f"Review {review+1}: interval {interval} <= prev {prev_interval}"
        prev_interval = interval


def test_easy_faster_than_good():
    """Easy should always give longer intervals than good."""
    print("\n=== Easy > Good Intervals ===")
    for review in range(5):
        state_good = s.init_memory_state()
        state_easy = s.init_memory_state()

        for _ in range(review + 1):
            elapsed_g = max(1, s.next_interval(state_good.stability)) if state_good.stability > 0 else 0
            elapsed_e = max(1, s.next_interval(state_easy.stability)) if state_easy.stability > 0 else 0
            state_good = s.update_states(state_good, elapsed_g, 'good', 5000, 3)
            state_easy = s.update_states(state_easy, elapsed_e, 'easy', 5000, 3)

        int_g, _ = s.schedule_next_review(state_good)
        int_e, _ = s.schedule_next_review(state_easy)

        ok = int_e > int_g
        status = "PASS" if ok else "FAIL"
        print(f"  [{status}] After {review+1} reviews: easy={int_e:.1f}d > good={int_g:.1f}d")
        assert ok, f"Easy ({int_e}) not > Good ({int_g}) after {review+1} reviews"


def test_again_resets():
    """Rating 'again' should significantly reduce stability."""
    print("\n=== Again Resets Stability ===")
    state = s.init_memory_state()
    # Build up stability with 3 good reviews
    for _ in range(3):
        elapsed = max(1, s.next_interval(state.stability)) if state.stability > 0 else 0
        state = s.update_states(state, elapsed, 'good', 5000, 3)

    before = state.stability
    elapsed = max(1, s.next_interval(state.stability))
    state = s.update_states(state, elapsed, 'again', 5000, 3)
    after = state.stability

    ok = after < before * 0.5
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] Before again: S={before:.1f}, After: S={after:.1f} (dropped {(1-after/before)*100:.0f}%)")
    assert ok, f"Again didn't drop stability enough: {before} -> {after}"


def test_hard_grows_slowly():
    """Hard should grow stability, but slower than good."""
    print("\n=== Hard Grows Slower Than Good ===")
    state_hard = s.init_memory_state()
    state_good = s.init_memory_state()

    for _ in range(5):
        elapsed_h = max(1, s.next_interval(state_hard.stability)) if state_hard.stability > 0 else 0
        elapsed_g = max(1, s.next_interval(state_good.stability)) if state_good.stability > 0 else 0
        state_hard = s.update_states(state_hard, elapsed_h, 'hard', 5000, 3)
        state_good = s.update_states(state_good, elapsed_g, 'good', 5000, 3)

    ok = state_good.stability > state_hard.stability
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] After 5 reviews: good S={state_good.stability:.1f} > hard S={state_hard.stability:.1f}")
    assert ok


def test_difficulty_adjusts():
    """Difficulty should increase on again and decrease on success."""
    print("\n=== Difficulty Adjustment ===")
    state = s.init_memory_state()
    initial_d = state.difficulty

    # Again should increase difficulty
    new = s.update_states(state, 0, 'again', 5000, 3)
    ok1 = new.difficulty > initial_d
    print(f"  [{'PASS' if ok1 else 'FAIL'}] Again: D {initial_d:.2f} -> {new.difficulty:.2f}")

    # Good should decrease difficulty
    state2 = s.init_memory_state()
    new2 = s.update_states(state2, 0, 'good', 5000, 3)
    ok2 = new2.difficulty < initial_d
    print(f"  [{'PASS' if ok2 else 'FAIL'}] Good:  D {initial_d:.2f} -> {new2.difficulty:.2f}")

    assert ok1 and ok2


if __name__ == '__main__':
    test_first_review()
    test_good_intervals_grow()
    test_easy_faster_than_good()
    test_again_resets()
    test_hard_grows_slowly()
    test_difficulty_adjusts()
    print("\n" + "=" * 40)
    print("  ALL TESTS PASSED")
    print("=" * 40)
