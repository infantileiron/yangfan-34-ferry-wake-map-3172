import numpy as np
from sklearn.linear_model import Ridge

from .manifold import matrix
from .runsheet import ACCEPT_RATIO, FEATURES, STATES

CALIBRATION_ALPHA = 1.0


class Calibration:
    """斜拍到俯拍特征空间的仿射校准，在俯拍/斜拍同步对上拟合。"""

    def __init__(self, wake_map, model=None, coef=None, intercept=None, pair_count=0):
        self.wake_map = wake_map
        self.model = model
        self.coef = coef
        self.intercept = intercept
        self.pair_count = pair_count

    @classmethod
    def fit(cls, wake_map, fit_pairs):
        if not fit_pairs:
            return None
        oblique = matrix([pair["oblique"] for pair in fit_pairs])
        overhead = matrix([pair["top"] for pair in fit_pairs])
        model = Ridge(alpha=CALIBRATION_ALPHA)
        model.fit(oblique, overhead)
        return cls(wake_map, model=model, pair_count=len(fit_pairs))

    @classmethod
    def from_params(cls, wake_map, params):
        """用已验收版本持久化的系数重建，供后续计算单自动配片。"""
        instance = cls(
            wake_map,
            coef=np.asarray(params["coef"], dtype=float),
            intercept=np.asarray(params["intercept"], dtype=float),
            pair_count=params["pair_count"],
        )
        return instance

    def to_params(self):
        return {
            "coef": self._coef.tolist(),
            "intercept": self._intercept.tolist(),
            "pair_count": self.pair_count,
        }

    @property
    def _coef(self):
        return self.model.coef_ if self.model is not None else self.coef

    @property
    def _intercept(self):
        return self.model.intercept_ if self.model is not None else self.intercept

    def to_overhead(self, row):
        oblique = np.asarray(matrix([row]), dtype=float)
        if self.model is not None:
            restored = self.model.predict(oblique)[0]
        else:
            restored = oblique[0] @ self.coef.T + self.intercept
        restored_row = dict(row)
        for key, value in zip(FEATURES, restored, strict=True):
            restored_row[key] = float(value)
        # 校准后视为俯拍特征空间的等效观测，使用建图配置进入同一张地图。
        restored_row["setup"] = self.wake_map.setup
        return restored_row

    def evaluate(self, holdout_pairs, multiplier):
        """整趟留出航次上的分航态验收；拒配与交复核都计为错误。"""
        totals = {state: 0 for state in STATES}
        correct = {state: 0 for state in STATES}
        for pair in holdout_pairs:
            state = pair["state"]
            totals[state] += 1
            candidate = self.wake_map.lookup(self.to_overhead(pair["oblique"]), multiplier)
            if candidate["issue"] is not None or candidate["gap"] < 0.08:
                continue
            correct[state] += int(candidate["match"]["state"] == state)
        state_results = []
        all_pass = True
        for state in STATES:
            total = totals[state]
            ratio = round(correct[state] / total, 4) if total else 0.0
            passed = total > 0 and ratio >= ACCEPT_RATIO
            all_pass &= passed
            state_results.append({
                "state": state, "total": total, "correct": correct[state],
                "accuracy": ratio, "passed": passed,
            })
        return {
            "accepted": all_pass,
            "threshold_ratio": ACCEPT_RATIO,
            "holdout_voyages": sorted({pair["voyage_id"] for pair in holdout_pairs}),
            "pair_count": len(holdout_pairs),
            "states": state_results,
        }
