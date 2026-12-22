"""Join the tuning and test machines of part B into records_sca_lower.csv."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_records import RESULTS, write  # noqa: E402
from evaluate_sca import read           # noqa: E402

if __name__ == "__main__":
    write(RESULTS/"records_sca_lower.csv", [r for n in ("tune", "test") for r in read(RESULTS/f"records_sca_{n}_C.csv")])
