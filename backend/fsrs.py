"""
FSRS (Free Spaced Repetition Scheduler) — core algorithm.

Pure computation, no DB dependency. The service layer (fsrs_service.py)
handles persistence.

Interval targets for UPSC students:
  Again  → 1 day   (forgot completely)
  Hard   → ~3 days (struggled but got it)
  Good   → growing intervals: 1d → 5d → 15d → 40d → 90d → 180d+
  Easy   → fast-growing: 1d → 10d → 35d → 100d → 300d+
"""
import math
from datetime import datetime, timedelta
from typing import Tuple, Optional


class FSRSParameters:
    def __init__(self):
        self.request_retention = 0.9  # Target: 90% recall probability at review time

        # Initial stability values (days) — first time seeing a card
        self.initial_stability = {
            "again": 0.5,    # review tomorrow
            "hard":  2.0,    # ~2 days
            "good":  5.0,    # ~5 days
            "easy": 14.0,    # ~2 weeks
        }

        # Difficulty adjustment
        self.difficulty_increase = 0.15  # how much "again" raises difficulty
        self.difficulty_decrease = 0.05  # how much success lowers difficulty

        # Stability growth multipliers (on successful recall)
        self.growth_multiplier = {
            "hard": 1.2,   # stability grows 20% → intervals stretch slowly
            "good": 2.5,   # stability grows 150% → intervals stretch well
            "easy": 4.0,   # stability grows 300% → intervals stretch fast
        }

        # Again: how much stability drops on failure
        self.again_stability_fraction = 0.3  # new S = old S * 0.3 (big drop)


class MemoryState:
    def __init__(self):
        self.stability = 0.0       # S — how long (days) until recall drops to ~90%
        self.difficulty = 0.3      # D — 0.1 (easy) to 1.0 (very hard)
        self.retrievability = 0.0  # R — current probability of recall

    def copy(self):
        new_state = MemoryState()
        new_state.stability = self.stability
        new_state.difficulty = self.difficulty
        new_state.retrievability = self.retrievability
        return new_state


class FSRSScheduler:
    def __init__(self, params: Optional[FSRSParameters] = None):
        self.params = params or FSRSParameters()

    def init_memory_state(self) -> MemoryState:
        """Initialize memory state for a brand-new card."""
        state = MemoryState()
        state.stability = 0.0
        state.difficulty = 0.3
        return state

    def calculate_retrievability(self, stability: float, elapsed_days: float) -> float:
        """R = e^(-t/S) — exponential forgetting curve."""
        if stability <= 0:
            return 0.0
        return math.exp(-elapsed_days / stability)

    def next_interval(self, stability: float) -> float:
        """
        Calculate optimal interval from stability.
        Interval = S * -ln(target_retention)
        At 90% target: interval ≈ S * 0.1054 ≈ S (since ln(0.9) ≈ -0.1054)
        Simplified: interval ≈ stability (review when R drops to 90%).
        """
        if stability <= 0:
            return 1.0
        # Exact: S * ln(request_retention) / ln(0.9)
        # With request_retention = 0.9, this simplifies to S * 1.0
        interval = stability * math.log(self.params.request_retention) / math.log(0.9)
        return max(1.0, interval)

    def update_states(
        self,
        state: MemoryState,
        elapsed_days: float,
        rating: str,
        response_time_ms: int = 5000,
        confidence: int = 3,
    ) -> MemoryState:
        """
        Update memory state after a review.

        For first review (stability=0): use initial stability values.
        For subsequent reviews: grow or shrink stability based on rating.
        """
        p = self.params
        new_state = state.copy()

        # Calculate current retrievability
        retrievability = self.calculate_retrievability(state.stability, elapsed_days)
        new_state.retrievability = retrievability

        # Update difficulty
        if rating == "again":
            new_state.difficulty = min(1.0, state.difficulty + p.difficulty_increase * (1 - state.difficulty))
        else:
            new_state.difficulty = max(0.1, state.difficulty - p.difficulty_decrease * state.difficulty)

        # Update stability
        if state.stability == 0:
            # First review — use initial stability
            new_state.stability = p.initial_stability.get(rating, p.initial_stability["good"])
        else:
            if rating == "again":
                # Failed recall — stability drops significantly
                new_state.stability = max(0.5, state.stability * p.again_stability_fraction)
            else:
                # Successful recall — stability grows
                base_growth = p.growth_multiplier.get(rating, p.growth_multiplier["good"])

                # Harder cards grow a bit slower (difficulty dampening)
                difficulty_factor = 1.0 - 0.3 * (new_state.difficulty - 0.1)

                # Overdue bonus: if you recalled despite being overdue, memory is stronger
                scheduled_interval = self.next_interval(state.stability)
                overdue_ratio = elapsed_days / max(1.0, scheduled_interval)
                overdue_bonus = 1.0
                if overdue_ratio > 1.1:
                    # Recalled despite being overdue — boost stability
                    overdue_bonus = 1.0 + min(0.5, (overdue_ratio - 1.0) * 0.3)

                new_state.stability = state.stability * base_growth * difficulty_factor * overdue_bonus

        return new_state

    def schedule_next_review(self, state: MemoryState) -> Tuple[float, datetime]:
        """Calculate next review interval and date."""
        interval_days = self.next_interval(state.stability)
        interval_days = max(1.0, min(interval_days, 365 * 5))  # 1 day to 5 years
        next_date = datetime.utcnow() + timedelta(days=interval_days)
        return interval_days, next_date
