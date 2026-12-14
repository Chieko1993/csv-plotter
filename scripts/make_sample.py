"""クイックスタート用の架空の時系列データ (samples/sample_timeseries.csv) を作る。

2台の装置 (A, B) を 10 秒ごとに 2 時間測った、という想定の疑似データ。
欠測（空欄）と、1か所だけ飛び値を入れてある。
"""
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(2026)
t = pd.date_range("2026-12-01 09:00:00", periods=720, freq="10s")
rows = []
for dev, base, phase in (("A", 25.0, 0.0), ("B", 23.0, 1.3)):
    k = np.arange(len(t))
    temp = base + 3 * np.sin(k / 120 + phase) + 0.02 * k / 6 + rng.normal(0, 0.25, len(t))
    pres = 101.3 + 0.4 * (temp - base) + rng.normal(0, 0.08, len(t))
    flow = 5 + 0.15 * (temp - base) + rng.normal(0, 0.1, len(t))
    state = np.where((k > 300) & (k < 340), "停止", "運転")
    flow = np.where(state == "停止", 0.0, flow)
    d = pd.DataFrame({"日時": t.strftime("%Y/%m/%d %H:%M:%S"), "装置": dev,
                      "温度_C": temp.round(2), "圧力_kPa": pres.round(3),
                      "流量_L_min": flow.round(2), "状態": state})
    gaps = rng.choice(len(t), 12, replace=False)
    d.loc[gaps, "温度_C"] = np.nan
    if dev == "A":
        d.loc[500, "温度_C"] = 60.0   # 飛び値
    rows.append(d)
out = pd.concat(rows).sort_values(["日時", "装置"]).reset_index(drop=True)
path = Path(__file__).resolve().parents[1] / "samples" / "sample_timeseries.csv"
out.to_csv(path, index=False, encoding="utf-8-sig")
print(path, len(out))
