import asyncio
from aurex.runtime.readiness import RuntimeReadinessReport, ReadinessCheck

def test_readiness_report_monitoring_when_pipeline_is_blocked():
    report = RuntimeReadinessReport((ReadinessCheck('profile', False, 'missing'),), True, False)
    assert 'Monitoring Mode' in report.render()
