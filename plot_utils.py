from pathlib import Path

import matplotlib.pyplot as plt


def save_plot(fig: plt.Figure, name: str, folder: str = "figures") -> Path:
    """Save a matplotlib figure as a PDF in `folder` and return the path."""
    path = Path(folder) / f"{name}.pdf"
    path.parent.mkdir(exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    return path
