"""T3 數字交叉核對：同一個數字從不同文件、不同算法得到的結果必須一致。

容許誤差只來自四捨五入：新聞稿金額到 0.01 億元（1 百萬元）、比率到 0.1 個百分點、
月營收到 1 百萬元。
"""
import pytest

FR, PR = "financial_report", "press_release"
AMOUNTS = ["revenue", "gross_profit", "operating_income", "net_income_parent"]
SHARED = [(p, m) for p in ["2025FY", "2026Q1", "2026Q2", "2026H1", "2026Q3", "2026_9M"]
          for m in AMOUNTS + ["eps", "gross_margin", "operating_margin"]]


def _pairs(metrics):
    idx = {(r["period"], r["metric"], r["doc_type"]): r["value"] for r in metrics}
    return [(p, m, idx[(p, m, FR)], idx[(p, m, PR)]) for p, m in SHARED
            if (p, m, FR) in idx and (p, m, PR) in idx]


def test_enough_pairs(metrics):
    assert len(_pairs(metrics)) >= 30, "財報與新聞稿可對照的數字太少，抽取可能失敗"


@pytest.mark.parametrize("tol", [{"amount": 0.6, "eps": 0.0, "ratio": 0.06}])
def test_report_vs_press_release(metrics, tol):
    for p, m, fr, pr in _pairs(metrics):
        if m in AMOUNTS:
            assert abs(fr - pr) <= tol["amount"], f"{p} {m}: 財報 {fr} vs 新聞稿 {pr}"
        elif m == "eps":
            assert fr == pr, f"{p} EPS: 財報 {fr} vs 新聞稿 {pr}"
        else:
            assert abs(fr - pr) <= tol["ratio"], f"{p} {m}: 財報 {fr} vs 新聞稿 {pr}"


def test_quarters_add_up(M):
    for m in AMOUNTS:
        assert abs(M("2026Q1", m) + M("2026Q2", m) - M("2026H1", m)) <= 0.01, m
        assert abs(M("2026H1", m) + M("2026Q3", m) - M("2026_9M", m)) <= 0.01, m
    assert abs(M("2026Q1", "eps") + M("2026Q2", "eps") - M("2026H1", "eps")) <= 0.02
    assert abs(M("2026H1", "eps") + M("2026Q3", "eps") - M("2026_9M", "eps")) <= 0.02


def test_2025q4_from_full_year(M):
    """2025 全年 − 2025 前三季（取自 2026Q3 財報比較欄）＝ 新聞稿公布的 2025 第四季。"""
    for m in ["revenue", "gross_profit", "net_income_parent"]:
        derived = M("2025FY", m) - M("2025_9M", m)
        assert abs(derived - M("2025Q4", m, PR)) <= 0.6, m
    assert abs(M("2025FY", "eps") - M("2025_9M", "eps") - M("2025Q4", "eps", PR)) <= 0.02


def test_monthly_sums_match_quarters(metrics, M):
    monthly = {r["period"]: r["value"] for r in metrics if r["metric"] == "monthly_revenue"}
    for q, months in {"2026Q1": ["01", "02", "03"], "2026Q2": ["04", "05", "06"],
                      "2026Q3": ["07", "08", "09"]}.items():
        s = sum(monthly[f"2026-{m}"] for m in months)
        assert abs(s - M(q, "revenue")) <= 2, f"{q}: 月營收合計 {s} vs 財報 {M(q, 'revenue')}"


def test_monthly_ytd_column(metrics):
    monthly = sorted((r["period"], r["value"]) for r in metrics if r["metric"] == "monthly_revenue")
    ytd = {r["period"]: r["value"] for r in metrics if r["metric"] == "ytd_revenue"}
    run = 0
    for per, v in monthly:
        run += v
        assert abs(run - ytd[per]) <= len(ytd), f"{per}: 逐月加總 {run} vs 累計欄 {ytd[per]}"


def test_every_metric_has_source(metrics):
    for r in metrics:
        assert r["doc_id"] and int(r["page"]) >= 1 and r["published_at"], r
