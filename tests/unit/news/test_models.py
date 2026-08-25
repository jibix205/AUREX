from datetime import UTC, datetime

from aurex.news import EventStatus, Impact, NewsEvent


def test_immutable_normalized_event():
 e=NewsEvent(event_id='x',timestamp=datetime.now(UTC),country='GB',currency='GBP',title='GDP',impact=Impact.CRITICAL,source='f')
 assert e.status is EventStatus.SCHEDULED and e.impact is Impact.CRITICAL
