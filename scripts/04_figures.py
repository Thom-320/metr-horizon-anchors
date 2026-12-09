"""Figures + compact memo tables from the results CSVs."""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import mhv_common as C  # noqa: E402

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# Presentation only: sized to stay legible when shown 375-680 px wide (phone / blog column).
# Every figure is 5 in wide at 130 dpi (650 px); multi-panel figures stack panels vertically.
plt.rcParams.update({"figure.dpi": 130, "font.size": 11, "axes.titlesize": 11, "axes.labelsize": 10.5,
                     "xtick.labelsize": 10, "ytick.labelsize": 10, "legend.fontsize": 9.5,
                     "axes.spines.top": False, "axes.spines.right": False})
W = 5.0  # figure width, inches
SHOW = ["GPT-4 0314", "Claude 3.7 Sonnet (Inspect)", "o3 (Inspect)", "GPT-5 (Inspect)",
        "Claude Opus 4.5 (Inspect)", "GPT-5.2", "Claude Opus 4.6 (Inspect)"]
# Plain-English names for the variant codes used in the results CSVs.
VARIANT_LABEL = {"all": "All tasks (measured + estimated)", "baseline_only": "Measured anchors only"}
P50_HI_CAP_MIN = 1e5  # display cap on the CI upper whisker in fig2, in minutes (about 1,667 h)
# Longest task with a measured human baseline: hard-coded here, not read from a versioned file
# (1111.887 min = 18.5 h). Left as is on purpose; see the figures note in the agent report.
LONGEST_BASELINED_MIN = 1111.887


def fig1() -> None:
    g = pd.read_csv(C.RESULTS / "replication_gate.csv")
    fig, ax = plt.subplots(figsize=(W, 4.8))
    ax.loglog(g.p50_published / 60, g.p50_reproduced / 60, "o", ms=6,
              mfc="none", label="all 20 public TH1.1 models")
    r = g[g.reference_model]
    ax.loglog(r.p50_published / 60, r.p50_reproduced / 60, "o", ms=8, color="C3", label="gate reference models")
    lim = [g.p50_published.min() / 60 / 2, g.p50_published.max() / 60 * 2]
    ax.plot(lim, lim, "k-", lw=.8)
    ax.fill_between(lim, [l * .9 for l in lim], [l * 1.1 for l in lim], color="grey", alpha=.2, label="±10 % (K1)")
    for _, x in r.iterrows():
        ax.annotate(x.agent.replace(" (Inspect)", ""), (x.p50_published / 60, x.p50_reproduced / 60),
                    fontsize=9, xytext=(5, -12), textcoords="offset points")
    ax.set_xlabel("published p50 (h)\nmetr.org benchmark_results_1_1.yaml")
    ax.set_ylabel("reproduced p50 (h)\nMETR code @52cb829")
    ax.set_title("K1 replication gate: max |rel. diff| = %.1e" % g.p50_rel_diff.abs().max())
    ax.legend(loc="upper left")
    fig.tight_layout(); fig.savefig(C.FIGURES / "fig1_replication_gate.png"); plt.close(fig)


def fig2() -> None:
    h = pd.read_csv(C.RESULTS / "horizons_by_variant.csv", parse_dates=["release_date"])
    d = pd.read_csv(C.RESULTS / "doubling_by_variant.csv")
    t = pd.read_csv(C.RESULTS / "anchor_counts_by_length.csv", index_col=0)
    fig, (a0, a1) = plt.subplots(2, 1, figsize=(W, 9.2), gridspec_kw={"height_ratios": [1, 1.5]})
    # Top: where the measured anchors are.
    t[["baseline", "estimate"]].plot.bar(stacked=True, ax=a0, color=["C0", "C1"], width=.75)
    a0.set_title("(a) TH1.1 tasks by human-time source")
    a0.set_ylabel("number of tasks"); a0.set_xlabel("human task length (m = minutes, h = hours)")
    a0.tick_params(axis="x", rotation=0, labelsize=9)
    for i, (b, e) in enumerate(zip(t.baseline, t.estimate)):
        a0.text(i, b + e + 1.5, f"{b}/{e}", ha="center", fontsize=9)
    a0.set_ylim(0, (t.baseline + t.estimate).max() * 1.18)
    a0.legend(["Measured (human baseline)", "Estimated (researcher)"], title="labels: measured/estimated",
              title_fontsize=9, loc="upper right")
    # Bottom: frontier trend with all tasks vs measured anchors only.
    for v, col, off, mk in (("all", "C0", -3, "o"), ("baseline_only", "C1", 3, "s")):
        s = h[h.variant == v].sort_values("release_date")
        x = s.release_date + pd.to_timedelta(off, "D")
        hi = np.minimum(s.p50_hi, P50_HI_CAP_MIN)
        a1.errorbar(x, s.p50 / 60, yerr=[(s.p50 - s.p50_lo) / 60, (hi - s.p50) / 60], fmt=mk, ms=5, color=col,
                    capsize=2, lw=.9, label=None)
        r = d[(d.variant == v) & (d.sota_rule == "fixed_sota_all")].iloc[0]
        ss = s[s.agent.isin(r.sota_agents.split(";")) & (s.release_date >= C.TREND_AFTER)]
        xn = matplotlib.dates.date2num(ss.release_date)
        b1, b0 = np.polyfit(xn, np.log(ss.p50), 1)
        xx = np.linspace(xn.min(), xn.max(), 50)
        a1.plot(matplotlib.dates.num2date(xx), np.exp(b0 + b1 * xx) / 60, color=col, lw=1.6,
                label=f"{VARIANT_LABEL[v]}\ndoubling {r.doubling_days:.0f} d [95 % CI {r.ci_lo:.0f}, {r.ci_hi:.0f}]")
    a1.axhline(C.LONG_MIN / 60, color="grey", ls=":", lw=1.2,
               label=f"{C.LONG_MIN / 60:.0f} h: cut-off for 'long' estimated tasks")
    a1.axhline(LONGEST_BASELINED_MIN / 60, color="C1", ls=":", lw=1.2,
               label=f"{LONGEST_BASELINED_MIN / 60:.1f} h: longest measured (baselined) task")
    a1.set_yscale("log"); a1.set_ylim(0.01, 2000)
    a1.set_ylabel("p50 time horizon (h)")
    a1.set_xlabel(f"model release date\nerror bars: 95 % task-bootstrap CI, upper end\n"
                  f"capped at {P50_HI_CAP_MIN:,.0f} min (≈{P50_HI_CAP_MIN / 60:,.0f} h) for display", fontsize=9.5)
    a1.set_title("(b) Frontier trend from 2023 (fixed SOTA set)")
    a1.xaxis.set_major_locator(matplotlib.dates.YearLocator())
    a1.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
    a1.legend(loc="upper left", fontsize=8.5, handlelength=1.6)
    fig.tight_layout(); fig.savefig(C.FIGURES / "fig2_anchor_split.png"); plt.close(fig)


def fig3() -> None:
    h = pd.read_csv(C.RESULTS / "horizons_by_variant.csv")
    d = pd.read_csv(C.RESULTS / "doubling_by_variant.csv")
    fig, axes = plt.subplots(3, 1, figsize=(W, 11.5), sharex=True)
    ks = [1.0] + C.K_VALUES
    order = np.argsort(ks); kk = np.array(ks)[order]
    fam_name = {"estall": "estall: all 66 estimated tasks × k", "estlong": "estlong: 26 estimated tasks ≥ 8 h × k"}
    agents = ((C.FRONTIER, "C3", "o"), ("GPT-5 (Inspect)", "C2", "s"), ("Claude 3.7 Sonnet (Inspect)", "C0", "^"))
    for a, fam, tag in ((axes[0], "estall", "(a)"), (axes[1], "estlong", "(b)")):
        vs = ["all"] + [f"{fam}_k{k}" for k in C.K_VALUES]
        for agent, col, mk in agents:
            s = h[h.agent == agent].set_index("variant").loc[vs]
            r = s.p50_ratio_vs_all.to_numpy()[order]
            lo = s.p50_ratio_lo.to_numpy()[order]; hi = s.p50_ratio_hi.to_numpy()[order]
            a.fill_between(kk, lo, hi, color=col, alpha=.15, lw=0)
            a.plot(kk, r, "-" + mk, color=col, ms=5, lw=1.4, label=agent.replace(" (Inspect)", ""))
        a.set_ylabel("p50 / p50(k = 1)")
        a.set_title(f"{tag} p50 horizon, {fam_name[fam]}\nshaded: 95 % paired task-bootstrap CI")
    vs_all = {fam: ["all"] + [f"{fam}_k{k}" for k in C.K_VALUES] for fam in ("estall", "estlong")}
    for fam, col, mk in (("estall", "k", "-o"), ("estlong", "C4", "--s")):
        s = d[d.sota_rule == "fixed_sota_all"].set_index("variant").loc[vs_all[fam]]
        axes[2].fill_between(kk, s.ratio_lo.to_numpy()[order], s.ratio_hi.to_numpy()[order], color=col, alpha=.15, lw=0)
        axes[2].plot(kk, s.ratio_vs_all.to_numpy()[order], mk, color=col, ms=5, lw=1.4, label=fam)
    axes[2].set_ylabel("doubling / doubling(k = 1)")
    axes[2].set_title("(c) Doubling time from 2023 (fixed SOTA set)\nshaded: 95 % CI")
    for a, thr, lab in ((axes[0], .15, "K2 tolerance ±15 %"), (axes[1], .15, "K2 tolerance ±15 %"),
                        (axes[2], .10, "K2 tolerance ±10 %")):
        for y in (1 - thr, 1 + thr):
            a.axhline(y, color="goldenrod", ls="--", lw=1.1, label=lab if y < 1 else None)
        a.axhline(1, color="k", lw=.5)
        a.axvspan(*C.K2_RANGE, color="grey", alpha=.08)
        a.set_xscale("log", base=2); a.set_xticks(ks); a.set_xticklabels([f"{k:g}" for k in ks])
        a.minorticks_off()
        a.legend(loc="lower left" if a is axes[2] else "upper left", fontsize=9)
    axes[2].set_xlabel("k (multiplier on estimated human times)\ngrey band = pre-set K2 range k ∈ [0.5, 2]")
    fig.tight_layout(); fig.savefig(C.FIGURES / "fig3_k_sensitivity.png"); plt.close(fig)


def tables() -> None:
    h = pd.read_csv(C.RESULTS / "horizons_by_variant.csv")
    t = h[h.agent.isin(SHOW)].copy()
    t["p50_h"] = (t.p50 / 60).round(2)
    t["p50_ratio [95% CI]"] = t.apply(lambda r: f"{r.p50_ratio_vs_all:.2f} [{r.p50_ratio_lo:.2f}, {r.p50_ratio_hi:.2f}]", axis=1)
    t["p80_h"] = (t.p80 / 60).round(2)
    t["p80_ratio [95% CI]"] = t.apply(lambda r: f"{r.p80_ratio_vs_all:.2f} [{r.p80_ratio_lo:.2f}, {r.p80_ratio_hi:.2f}]", axis=1)
    t[["variant", "agent", "p50_h", "p50_ratio [95% CI]", "p80_h", "p80_ratio [95% CI]"]].to_csv(
        C.RESULTS / "memo_table_horizons.csv", index=False)


if __name__ == "__main__":
    fig1(); fig2(); fig3(); tables()
    print("figures:", sorted(p.name for p in C.FIGURES.glob("*.png")))
