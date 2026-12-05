import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tree_lib import GRID, VAL_START, tree_model, BASE_COLS, U_COLS_FULL
import pandas as pd

assert GRID == [(7,50),(7,150),(15,50),(15,150)]
assert VAL_START["june15"] == pd.Timestamp("2026-05-25", tz="UTC")
m = tree_model(7, 50)
assert m.max_leaf_nodes == 7 and m.min_samples_leaf == 50
assert m.learning_rate == 0.05 and m.max_iter == 100
assert m.early_stopping == False
assert "peer_f1" in BASE_COLS and len(U_COLS_FULL) > len(BASE_COLS)
# purge arithmetic: last tune bin + 20m == val_start
edge = VAL_START["june15"] - pd.Timedelta(minutes=20)
assert edge == pd.Timestamp("2026-05-24 23:40", tz="UTC")
print("ALL TESTS PASS")
