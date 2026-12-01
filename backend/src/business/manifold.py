import numpy as np
from scipy.sparse.csgraph import connected_components
from sklearn.manifold import Isomap, trustworthiness
from sklearn.metrics.pairwise import euclidean_distances
from sklearn.neighbors import kneighbors_graph
from sklearn.preprocessing import StandardScaler

from .runsheet import FEATURES

NEIGHBORS = 7


def matrix(rows):
    return [[row[key] for key in FEATURES] for row in rows]


class WakeMap:
    def __init__(self, reference):
        self.reference = sorted(reference, key=lambda row: row["sample_id"])
        self.setup = self.reference[0]["setup"]
        self.scaler = StandardScaler()
        self.raw = self.scaler.fit_transform(matrix(self.reference))
        self.graph = kneighbors_graph(self.raw, n_neighbors=NEIGHBORS, mode="distance", include_self=False)
        if connected_components(self.graph, directed=False, return_labels=False) != 1:
            raise ValueError("标样近邻图不连通，请补采航态过渡带后重新建图。")
        self.model = Isomap(n_neighbors=NEIGHBORS, n_components=2, eigen_solver="dense")
        self.embedding = self.model.fit_transform(self.raw)
        distances = euclidean_distances(self.raw)
        np.fill_diagonal(distances, np.inf)
        self.raw_gate = float(np.quantile(distances.min(axis=1), 0.95, method="higher"))
        self.embedding_quality = trustworthiness(self.raw, self.embedding, n_neighbors=NEIGHBORS)

    def lookup(self, row, threshold):
        if row["setup"] != self.setup:
            return {"issue": "水槽镜头配置未建图"}
        scaled = self.scaler.transform(matrix([row]))
        raw_distance = float(euclidean_distances(scaled, self.raw).min())
        if raw_distance > self.raw_gate * threshold:
            return {"raw_distance": raw_distance, "issue": "原始尾波空间超出标样覆盖"}
        point = self.model.transform(scaled)
        embedding_distances = np.linalg.norm(self.embedding - point[0], axis=1)
        orders = sorted(range(len(self.reference)), key=lambda i: (embedding_distances[i], self.reference[i]["sample_id"]))
        best = self.reference[orders[0]]
        alternative = next(i for i in orders if self.reference[i]["state"] != best["state"])
        separation = float(embedding_distances[alternative] - embedding_distances[orders[0]])
        return {
            "match": best, "raw_distance": raw_distance, "distance": float(embedding_distances[orders[0]]),
            "gap": separation, "alternative": self.reference[alternative], "issue": None,
        }

    def metrics(self, holdout, multiplier):
        matched, correct, passed = 0, 0, 0
        for row in holdout:
            candidate = self.lookup(row, multiplier)
            if candidate["issue"]:
                continue
            matched += 1
            if candidate["gap"] < 0.08:
                continue
            passed += 1
            correct += int(candidate["match"]["state"] == row["state"])
        return [
            {"label": "近邻保持度 trustworthiness", "value": round(float(self.embedding_quality), 4)},
            {"label": "标样留一原始距离 P95", "value": round(self.raw_gate, 4)},
            {"label": "实际配置外工况门线", "value": round(self.raw_gate * multiplier, 4)},
            {"label": "留出通过原始覆盖门线", "value": matched},
            {"label": "留出通过全部确认门线", "value": passed},
            {"label": "通过留出的航态命中率（%）", "value": round(100 * correct / passed, 2) if passed else 0.0},
        ]
