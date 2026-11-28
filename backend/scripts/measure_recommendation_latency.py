import time

from app.database import SessionLocal
from app.services.recommendation_engine import RecommendationEngine


USER_IDS = [2, 4, 5, 9]
WARMUP_RUNS = 1
MEASURED_RUNS = 3


def main():
    db = SessionLocal()

    try:
        engine = RecommendationEngine(db)

        # Warm-up: avoids measuring first-run initialization overhead.
        for user_id in USER_IDS:
            for _ in range(WARMUP_RUNS):
                engine.get_recommendations(user_id, limit=20)

        print("\n" + "=" * 70)
        print("CAREERAI RECOMMENDATION RESPONSE-TIME EVALUATION")
        print("=" * 70)

        all_times = []

        for user_id in USER_IDS:
            user_times = []

            for _ in range(MEASURED_RUNS):
                start = time.perf_counter()

                recommendations = engine.get_recommendations(
                    user_id,
                    limit=20,
                )

                elapsed = time.perf_counter() - start
                user_times.append(elapsed)
                all_times.append(elapsed)

            average = sum(user_times) / len(user_times)

            print(
                f"User {user_id}: "
                f"{average:.4f}s average "
                f"({len(recommendations)} recommendations)"
            )

        overall_average = sum(all_times) / len(all_times)

        print("-" * 70)
        print(f"Overall average response time: {overall_average:.4f}s")
        print(f"Measured calls: {len(all_times)}")
        print("=" * 70)

    finally:
        db.close()


if __name__ == "__main__":
    main()