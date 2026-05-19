"""Performance analyst (P6 LEARN-02 + LEARN-04).

Fecha o ciclo: pull metricas reais de posts publicados >=7d apos approve,
compara com predicted_engagement gravado pelo archivist, grava delta em
`model_calibration`. Se draft passou critico mas bombou, escreve proposta
de anti_pattern pra revisao humana.

Importante (escala): predicted_engagement vem do LLM normalizado em [0,1].
engagement_rate do `post_engagement` view e nao-normalizado
(reactions + 5*comments + 10*shares) / max(impressions, 100). O delta cru
serve pra MAE comparativo entre runs, NAO como predicao absoluta. A
calibracao acontece quando o usuario ve drift sistematico entre N drafts.
"""
from app.performance_analyst.analyst import (
    CalibrationOutcome,
    PerformanceAnalystError,
    run_calibration,
)

__all__ = ["CalibrationOutcome", "PerformanceAnalystError", "run_calibration"]
