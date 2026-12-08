"""Audit existing detector outputs without reclassifying their signals."""
import pandas as pd

from src.anomalies import ANOMALY, INSUFFICIENT, MISSING, NORMAL, OBSERVED, SCORE, STATUS, UNDEFINED
from src.data_loader import AMOUNT, PROVENANCE
from src.validation import CATEGORY, DATE


def weekly_audit(scored, version, threshold):
    elapsed = scored["Days since previous report"]
    reason = pd.Series("Variation indisponible", index=scored.index).where(scored[STATUS].eq(MISSING))
    for condition, label in (
        (scored[AMOUNT].isna(), "Montant courant manquant"),
        (scored["Previous net assets"].isna(), "Montant précédent manquant"),
        (elapsed.notna() & elapsed.ne(7), "Intervalle différent de sept jours"),
        (elapsed.isna(), "Premier rapport de la catégorie"),
        (scored[STATUS].eq(INSUFFICIENT), "Historique insuffisant"),
        (scored[STATUS].eq(UNDEFINED), "Score statistique indéfini"),
    ):
        reason = reason.mask(condition & ~scored[STATUS].isin([NORMAL, ANOMALY]), label)
    return pd.DataFrame({
        "categorie": scored[CATEGORY], "date": scored[DATE], "indicateur": "Variation calculée de l’actif net (%)",
        "methode": "Médiane et MAD", "valeur": scored[OBSERVED], "score": scored[SCORE],
        "seuil": threshold, "eligible": ~scored[STATUS].isin([MISSING, INSUFFICIENT]),
        "analyse": scored[STATUS].isin([NORMAL, ANOMALY]), "signal": scored[STATUS].eq(ANOMALY),
        "motif": scored[STATUS].map({MISSING: "Variation indisponible", INSUFFICIENT: "Historique insuffisant",
                                   UNDEFINED: "Score statistique indéfini"}),
        "motif_detail": reason, "intervalle_jours": elapsed,
        "source": scored[PROVENANCE[2]], "ligne": scored[PROVENANCE[3]], "version": version,
    })


def monthly_audit(scores, evidence, sources, category, indicator, sensitivity, version):
    from src.historical_anomalies import SENSITIVITY

    threshold, tail = SENSITIVITY[sensitivity]
    month_reasons = evidence.groupby("date").robust_status.agg(lambda values: ", ".join(sorted(set(values))))
    source_rows = sources.assign(reference=sources.source_file + " / " + sources.source_sheet + " / " + sources.source_cell)
    by_month = source_rows.groupby("date").reference.agg(lambda values: " | ".join(sorted(set(values))))
    parts = []
    for label, flag, score, limit in (
        ("Médiane et MAD", "statistical", "max_robust_z", threshold),
        ("Isolation Forest", "isolation", "isolation_tail", tail),
    ):
        analyzed = scores[flag].notna()
        reason = (scores.index.to_series().map(month_reasons) if flag == "statistical"
                  else pd.Series("Score Isolation Forest indisponible", index=scores.index)).where(~analyzed)
        parts.append(pd.DataFrame({
            "categorie": category, "date": scores.index, "indicateur": indicator,
            "methode": label, "valeur": scores.amount, "score": scores[score], "seuil": limit,
            "eligible": scores.training_end.notna(), "analyse": analyzed, "signal": scores[flag].eq(True),
            "motif": reason, "motif_detail": reason.mask(scores.training_end.isna(), "Aucune fenêtre d’archive admissible"),
            "source": scores.index.to_series().map(by_month), "version": version,
        }))
    return pd.concat(parts, ignore_index=True)


def coverage(audit):
    observations = audit.groupby(["categorie", "date", "indicateur"])[["eligible", "analyse", "signal"]].any()
    scope = len(observations)
    eligible, analyzed, signals = (int(observations[key].sum()) for key in ("eligible", "analyse", "signal"))
    return {"Périmètre": scope, "Éligibles": eligible, "Analysées": analyzed,
            "Hors éligibilité": scope - eligible, "Détection indisponible": scope - analyzed,
            "Signaux candidats": signals, "Signaux retenus": signals, "Analysées sans signal": analyzed - signals,
            "Couverture d’analyse": analyzed / scope if scope else None,
            "Couverture d’éligibilité": eligible / scope if scope else None,
            "Taux de signalement": signals / analyzed if analyzed else None}
