"""Project the draft embeddings already used for duplicate detection onto two axes."""

import numpy as np

import harness


class DraftMap:
    def __init__(self) -> None:
        self.points: list[dict] = []
        self.vectors: list[np.ndarray] = []
        self.axes: np.ndarray | None = None
        self.center: np.ndarray | None = None
        self.scale: float | None = None

    def add(self, draft: dict, vector: np.ndarray, **details) -> int:
        index = len(self.points)
        self.points.append({"id": index, "hook": draft["hook"], **details})
        self.vectors.append(vector)
        return index

    def attempt(self, parent: int, draft: dict, kept: bool) -> int:
        vector = harness.embed([f"{draft['hook']}. {draft['concept']}"])[0]
        return self.add(draft, vector, parent=parent, kept=kept)

    def project(self, *, freeze: bool = False) -> list[dict]:
        if not self.vectors:
            return []
        vectors = np.stack(self.vectors)
        if self.axes is None:
            center = vectors.mean(axis=0)
            _, _, axes = np.linalg.svd(vectors - center, full_matrices=False)
            axes = axes[:2]
            # Choose a consistent sign for each principal axis.
            axes *= np.sign(axes[np.arange(len(axes)), np.abs(axes).argmax(axis=1)])[:, None]
        else:
            axes, center = self.axes, self.center
        xy = (vectors - center) @ axes.T
        scale = max(self.scale or 0.0, float(np.abs(xy).max()), 0.25)
        if freeze and len(vectors) >= 3:
            self.axes, self.center, self.scale = axes, center, scale
        return [
            {**point, "x": round(float(coords[0]) / scale, 3),
             "y": round(float(coords[1]) / scale, 3) if len(coords) > 1 else 0}
            for point, coords in zip(self.points, xy)
        ]
