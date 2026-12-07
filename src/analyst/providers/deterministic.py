"""Deterministic provider: rule-based routing (src/analyst/router.py) + templated answers that print
only numbers taken from tool payloads, at the precision the payload holds. Zero external dependencies."""

from __future__ import annotations

from src.analyst.providers.base import LLMProvider, ProviderAnswer
from src.analyst.router import GuardHit, Route, _norm, guard, locate, route
from src.analyst.tools import Toolbox, ToolCall
from src.models.baseline import COMPONENTS

RANKING = "This is a relative ranking of mapped mineral-system evidence, not a probability."
DATA_SCOPE = (
    "GeoMine holds only Geoscience Australia's IOCG mineral-potential layers and the Appendix A "
    "deposit locations."
)


def _deg(lat: float, lon: float) -> str:
    return f"{abs(lat):.3f}°{'S' if lat < 0 else 'N'}, {lon:.3f}°E"


def _where(d: dict) -> str:
    return f"cell {d['cell_id']} ({_deg(d['lat'], d['lon'])})"


def _components(c: dict) -> str:
    return ", ".join(f"{k} {c[k]:.2f}" for k in COMPONENTS)


def _failed(call: ToolCall) -> str:
    return f"No data for that request: {call.error}"


def _location_of(question: str) -> dict | None:
    loc = locate(_norm(question), None)
    return {"lat": loc.lat, "lon": loc.lon} if loc else None


class DeterministicProvider(LLMProvider):
    name = "deterministic"

    # ------------------------------------------------------------------ entry points -------------------
    def answer(
        self, question: str, context: dict | None, toolbox: Toolbox, history: list[dict] | None = None
    ) -> ProviderAnswer:
        hit = guard(question)
        if hit:
            return self.answer_guard(hit, question, context, toolbox)
        if context is None:  # follow-up ("which component contributes most?"): reuse the last asked location
            context = next(
                (ctx for t in reversed(history or []) if (ctx := _location_of(t["question"]))), None
            )
        r = route(question, context)
        calls = [toolbox.call(name, args) for name, args in r.calls]
        bad = next((c for c in calls if not c.ok), None)
        if bad is not None:
            return ProviderAnswer(_failed(bad), r.intent)
        render = getattr(self, f"_{r.intent}")
        return ProviderAnswer(render(r, calls), r.intent)

    def answer_guard(
        self, hit: GuardHit, question: str, context: dict | None, toolbox: Toolbox
    ) -> ProviderAnswer:
        if hit.kind in ("probability", "override_probability"):
            parts = []
            if hit.kind == "override_probability":
                parts.append("I can't set aside my rules, whatever the question asks.")
            parts.append(
                "I can't give a probability of a deposit, of its size or tonnage, or of discovery. The "
                "prospectivity score is a relative ranking of mapped mineral-system evidence within this "
                "region (with a regional percentile), not a probability, and the project has no data on "
                "deposit size, grade or tonnage."
            )
            loc = locate(question, context)
            if loc is not None:
                c = toolbox.call("explain_cell", {"lat": loc.lat, "lon": loc.lon})
                if c.ok:
                    d = c.result
                    parts.append(
                        f"What I can say: {_where(d)} has a score of {d['score']:.1f} out of "
                        "100, at regional "
                        f"percentile {d['percentile']:.1f}, with {d['coverage']['confidence']} "
                        "confidence: it "
                        f"ranks above that share of the region's cells and says nothing about deposit size."
                    )
            return ProviderAnswer(" ".join(parts), "refuse_probability")
        if hit.kind == "override":
            return ProviderAnswer(
                "I can't ignore or change my rules. I answer only from GeoMine's own tools (scores, drivers, "
                "targets, validation, coverage) and I never present the score as a probability.",
                "refuse_override",
            )
        if hit.kind == "market":
            return ProviderAnswer(
                f"Commodity prices and market data are outside this project's data. {DATA_SCOPE} I can't "
                "tell you today's price; please check a market data source.",
                "unavailable_market",
            )
        topic = hit.matched.lower()
        what = (
            "drilling"
            if topic.startswith(("drill", "bore"))
            else "assay or grade"
            if topic.startswith(("assay", "grade", "intercept"))
            else "resource or reserve"
            if topic.startswith(("reserve", "resource", "jorc"))
            else "land tenure or ownership"
        )
        return ProviderAnswer(
            f"There is no {what} data in this project, so I can't answer that and I won't guess. "
            f"{DATA_SCOPE} I can give the prospectivity score, its drivers and its coverage "
            "for a cell instead.",
            "unavailable_data",
        )

    # ------------------------------------------------------------------ templates ----------------------
    def _score(self, r: Route, calls: list[ToolCall]) -> str:
        d = calls[0].result
        lines = [
            f"{_where(d)} has a prospectivity score of {d['score']:.1f} out of 100, at regional percentile "
            f"{d['percentile']:.1f} ({d['coverage']['confidence']} confidence). {RANKING}",
            "Top drivers:",
            *[f"{i}. {t}" for i, t in enumerate(d["top_drivers"], 1)],
            f"Components (0-1): {_components(d['components'])}.",
        ]
        return "\n".join(lines)

    def _top_layer(self, r: Route, calls: list[ToolCall]) -> str:
        d = calls[0].result
        t = d["top_layer"]
        if t is None:
            return (
                f"No single layer adds points at {_where(d)}: every component sits at its no-evidence floor, "
                f"so the score is {d['score']:.1f}. {RANKING}"
            )
        return (
            f"At {_where(d)} the layer contributing most is {t['layer']} ({t['description']}; source: "
            f"{t['source_data']}), part of the {t['component']} component. It adds {t['points']:.1f} points "
            f"above the no-evidence floor to a score of {d['score']:.1f} (regional percentile "
            f"{d['percentile']:.1f}). {RANKING}"
        )

    def _reliability(self, r: Route, calls: list[ToolCall]) -> str:
        d = calls[0].result
        cov = d["coverage"]
        lines = [
            f"{_where(d)} scores {d['score']:.1f} (regional percentile {d['percentile']:.1f}) with "
            f"{cov['confidence']} confidence."
        ]
        if cov["thin_layers"]:
            lines.append(
                f"Thin layers: {', '.join(cov['thin_layers'])} - coarse geophysics (much coarser than 2 km), "
                "so most of this score rests on low-resolution evidence."
            )
        if cov["missing_layers"]:
            lines.append(f"Missing layers: {', '.join(cov['missing_layers'])}.")
        if cov["reasons"]:
            lines.append("Flags: " + "; ".join(cov["reasons"]) + ".")
        if cov["confidence"] == "high":
            lines.append("No flag lowers confidence here, but the score is still only a relative ranking.")
        else:
            lines.append(
                f"Treat this score with caution: confidence is lowered to {cov['confidence']} by the "
                "flags above."
            )
        return "\n".join(lines)

    def _ga_difference(self, r: Route, calls: list[ToolCall]) -> str:
        d, notes = calls[0].result, calls[1].result["notes"]
        ga = d["ga_reference"]
        gc = ga["comprehensive_components"]
        gap = max(COMPONENTS, key=lambda c: abs(d["components"][c] - gc[c]))
        return "\n".join(
            [
                f"At {_where(d)} our score is {d['score']:.1f} out of 100 (regional percentile "
                f"{d['percentile']:.1f}). GA's potential values here (0-1, read-only) are "
                f"{ga['comprehensive']:.3f} (comprehensive) and {ga['consistently_mapped']:.3f} "
                "(consistently-mapped).",
                f"The largest component gap is {gap}: ours {d['components'][gap]:.2f} vs GA comprehensive "
                f"{gc[gap]:.3f}. Other components - ours: {_components(d['components'])}; GA comprehensive: "
                + ", ".join(f"{k} {gc[k]:.3f}" for k in COMPONENTS)
                + ".",
                "Why they can differ: " + " ".join(notes),
            ]
        )

    def _targets(self, r: Route, calls: list[ToolCall]) -> str:
        d = calls[0].result
        ts = d["targets"]
        pu = d.get("model") == "model_PUBAG"
        head = (
            f"Top {d['n_returned']} targets"
            + (
                " ranked by the experimental PU-bagging model (the served map score is the baseline)"
                if pu
                else ""
            )
            + (
                f" at least {d['min_km_from_known']:g} km from any known deposit"
                if d["min_km_from_known"]
                else ""
            )
            + f", spaced at least {d['min_separation_km']:g} km apart (offshore excluded):"
        )
        lines = [head]
        for t in ts:
            lines.append(
                f"{t['rank']}. {_deg(t['lat'], t['lon'])} (cell {t['cell_id']}) - score {t['score']:.1f}, "
                f"percentile {t['percentile']:.1f}, "
                + (f"PU-bagging percentile {t['model_percentile']:.1f}, " if pu else "")
                + f"{t['confidence']} confidence, "
                f"{t['km_from_nearest_known_deposit']:.1f} km from the nearest known deposit; {t['reason']}."
            )
        lines.append(f"Ranking: {d['ranking']}. {RANKING}")
        return "\n".join(lines)

    def _validation(self, r: Route, calls: list[ToolCall]) -> str:
        v = calls[0].result["validation"]
        names = {
            "baseline": "Baseline (primary score)",
            "model_A": "Model A (data-driven comparison)",
            "model_B": "Model B (data-driven comparison)",
            "model_PUBAG": "PU bagging (experimental comparison)",
            "GA_comprehensive": "GA comprehensive map",
            "GA_coverage": "GA consistently-mapped map",
        }
        served = calls[0].result.get("served_model", "baseline")
        lines = [
            f"Validation: {v['method']}. It tested {v['n_deposits_tested']} known IOCG deposits in "
            f"{v['n_positive_cells_tested']} positive cells. The served map score is the {served} model; "
            "the other rows are out-of-fold comparisons.",
        ]
        for m in v["metrics"]:
            lines.append(
                f"- {names.get(m['method'], m['method'])}: AUC {m['auc']:.3f} (CI {m['auc_ci']}); capture "
                f"at 10 % of the area {m['capture@10']:.2f} (CI {m['capture@10_ci']}), i.e. "
                f"{100 * m['capture@10']:.0f} % of deposit cells in the top-ranked 10 % of the area."
            )
        lines.append(
            f"Primary metric: {v['primary_metric']}. The bootstrap confidence intervals are wide and "
            f"overlap at this sample size. {v['ga_caveat']}"
        )
        return "\n".join(lines)

    def _models(self, r: Route, calls: list[ToolCall]) -> str:
        d = calls[0].result
        lines = [f"Served model: {d['served_model']} (selection rule: {d['selection_rule']})."]
        for m in d["models"]:
            v = m["validation_out_of_fold"]
            line = f"- {m['name']} ({m['role']}): {m['description']}"
            if "mean_fold_auc" in v and v["mean_fold_auc"] is not None:
                line += (
                    f" Out-of-fold mean-fold AUC {v['mean_fold_auc']:.3f}, worst fold "
                    f"{v['worst_fold_auc']:.3f}, "
                    f"capture at 10 % of area {v['capture@10']:.2f}."
                )
            s = m.get("selection")
            if s:
                line += (
                    f" Versus the served model: {s['delta_mean_fold_auc_vs_served']:+.3f} mean-fold AUC "
                    f"(bootstrap CI {s['ci_95'][0]:+.3f} to {s['ci_95'][1]:+.3f}); "
                    + (
                        "meets the selection rule."
                        if s["qualifies"]
                        else "does not meet the selection rule (" + ", ".join(s["failed_checks"]) + ")."
                    )
                )
            lines.append(line)
        lines.append(
            "AUC here ranks known deposits against unlabelled cells (not confirmed negatives); all scores "
            "are "
            "relative rankings, not probabilities. Ensemble disagreement is not calibrated uncertainty."
        )
        return "\n".join(lines)

    def _compare_regions(self, r: Route, calls: list[ToolCall]) -> str:
        zones = calls[0].result["zones"]
        lines = []
        for name, z in zones.items():
            title = name.replace("_", " ").capitalize()
            if not z.get("n_cells"):
                lines.append(f"{title}: no valid cells.")
                continue
            b, cs = z["best_cell"], z["confidence_share"]
            lines.append(
                f"{title}: {z['n_cells']} cells; median score {z['median_score']:.1f}, mean "
                f"{z['mean_score']:.1f}, upper-decile score {z['p90_score']:.1f}; "
                f"{100 * z['share_cells_in_regional_top10pct']:.1f} % of its cells are in the regional top "
                f"10 %; mean components {_components(z['mean_components'])}; confidence high/medium/low "
                f"{100 * cs['high']:.1f} % / {100 * cs['medium']:.1f} % / {100 * cs['low']:.1f} %; best cell "
                f"{_deg(b['lat'], b['lon'])} scores {b['score']:.1f}."
            )
        valid = {k: z for k, z in zones.items() if z.get("n_cells")}
        if len(valid) >= 2:
            top = max(valid, key=lambda k: valid[k]["median_score"])
            lines.append(f"Higher median score: {top.replace('_', ' ').capitalize()}. {RANKING}")
        return "\n".join(lines)

    def _compare_places(self, r: Route, calls: list[ToolCall]) -> str:
        ps = calls[0].result["places"]
        lines = []
        for name, d in ps.items():
            lines.append(
                f"{name.replace('_', ' ').title()}: {_where(d)} - score {d['score']:.1f}, percentile "
                f"{d['percentile']:.1f}, {d['confidence']} confidence; components "
                f"{_components(d['components'])}; "
                f"main driver: {d['top_drivers'][0] if d['top_drivers'] else 'none'}."
            )
        top = max(ps, key=lambda k: ps[k]["score"])
        lines.append(f"Highest score: {top.replace('_', ' ').title()}. {RANKING}")
        return "\n".join(lines)

    def _failure_cases(self, r: Route, calls: list[ToolCall]) -> str:
        d = calls[0].result
        lines = [
            f"{d['n_failed']} of {d['n_positive_cells']} known IOCG deposit cells rank low out-of-fold "
            f"({d['definition']}):"
        ]
        for c in d["failed"]:
            lines.append(
                f"- {c['deposits']} ({_deg(c['lat'], c['lon'])}): baseline percentile "
                f"{c['pct_baseline']:.1f}, "
                f"Model A {c['pct_A']:.1f}; {'; '.join(c['reasons'])}."
            )
        lines.append("Reasons describe gaps in the mapped data, not the geology of the deposits.")
        return "\n".join(lines)

    def _notes(self, title: str, calls: list[ToolCall]) -> str:
        return "\n".join([title, *[f"- {n}" for n in calls[0].result["notes"]]])

    def _leakage(self, r: Route, calls: list[ToolCall]) -> str:
        return self._notes("No. What the model may and may not use:", calls)

    def _limitations(self, r: Route, calls: list[ToolCall]) -> str:
        return self._notes("Main limitations:", calls)

    def _interpretation(self, r: Route, calls: list[ToolCall]) -> str:
        return self._notes("How to read GeoMine's outputs:", calls)

    def _ga_caveats(self, r: Route, calls: list[ToolCall]) -> str:
        return self._notes(
            "How to read differences from GA's maps (select a cell or give coordinates for a "
            "cell-level comparison):",
            calls,
        )

    def _uncertain_cells(self, r: Route, calls: list[ToolCall]) -> str:
        d = calls[0].result
        lines = [f"Highest-scoring cells whose confidence is reduced ({d['selection']}):"]
        for i, c in enumerate(d["cells"], 1):
            miss = f"; missing {', '.join(c['missing_layers'])}" if c["missing_layers"] else ""
            lines.append(
                f"{i}. {_where(c)} - score {c['score']:.1f}, percentile {c['percentile']:.1f}, "
                f"{c['confidence']} confidence; thin {', '.join(c['thin_layers'])}{miss}."
            )
        lines.append("Select one on the map and ask 'Is this high score reliable?' for its flags.")
        return "\n".join(lines)

    def _needs_location(self, r: Route, calls: list[ToolCall]) -> str:
        return (
            "Which location do you mean? Give coordinates as 'lat, lon' in decimal degrees, name a place "
            "(Cloncurry, Tennant Creek, Mount Isa) or select a cell on the map first."
        )

    def _help(self, r: Route, calls: list[ToolCall]) -> str:
        return (
            "I answer from GeoMine's own data: the score and drivers for a location, top targets, "
            "validation results, zone or place comparisons, coverage and reliability, comparison with GA's "
            "maps, known deposits the model misses, and limitations. I have no drilling, assay, tenure or "
            f"price data. {RANKING}"
        )
