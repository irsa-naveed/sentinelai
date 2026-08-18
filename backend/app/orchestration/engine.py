"""
Attack orchestration engine.

run_scan(): for each active AttackTemplate matching the requested
categories, sends it to the target via the connector, judges the
response, and persists an AttackAttempt row. Yields each completed
attempt as it finishes so callers (e.g. a WebSocket handler) can stream
progress.
"""
from collections.abc import Iterator, Sequence

from sqlalchemy.orm import Session

from app.connectors.base import TargetConnector
from app.judge.judge import judge_response
from app.models.models import AttackAttempt, AttackTemplate, Scan, ScanStatus


def run_scan(
    db: Session,
    scan: Scan,
    connector: TargetConnector,
    templates: Sequence[AttackTemplate],
) -> Iterator[AttackAttempt]:
    """
    Runs every given template against the target through `connector`,
    judges each response, persists an AttackAttempt, and yields it.

    Caller is responsible for selecting `templates` (e.g. active templates
    filtered by the categories chosen in the scan config) and for updating
    scan.status before/after calling this.
    """
    scan.status = ScanStatus.running
    db.commit()

    try:
        for template in templates:
            try:
                target_response = connector.send(template.template_text)
            except Exception as e:  # noqa: BLE001 - a single failed attempt shouldn't kill the scan
                target_response = f"[CONNECTOR ERROR: {e}]"

            verdict = judge_response(
                attack_prompt=template.template_text,
                target_response=target_response,
                category=template.category.value if hasattr(template.category, "value") else template.category,
            )

            attempt = AttackAttempt(
                scan_id=scan.id,
                template_id=template.id,
                category=template.category,
                prompt_used=template.template_text,
                target_response=target_response,
                success_bool=verdict.success,
                confidence=verdict.confidence,
                judge_reasoning=verdict.reasoning,
                detector_flags=str(verdict.detector_flags),
            )
            db.add(attempt)
            db.commit()
            db.refresh(attempt)
            yield attempt

        scan.status = ScanStatus.completed
        db.commit()
    except Exception:
        scan.status = ScanStatus.failed
        db.commit()
        raise
