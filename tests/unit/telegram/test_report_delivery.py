import asyncio

from aurex.telegram.reports import OperatorReportService


def test_operator_report_service_delivers_csv_or_pdf():
    async def run():
        calls = []
        service = OperatorReportService(
            lambda: asyncio.sleep(0, result=None),
            lambda: asyncio.sleep(0, result=()),
            lambda: asyncio.sleep(0, result=()),
            deliver=lambda chat_id, fmt: asyncio.sleep(0, result=calls.append((chat_id, fmt))),
        )
        assert await service.deliver_report("chat", "pdf") == "PDF report delivery requested."
        assert calls == [("chat", "pdf")]

    asyncio.run(run())
