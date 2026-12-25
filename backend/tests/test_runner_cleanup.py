import asyncio

from app.agent.runner import AnalysisRunner
from app.schemas import Domain


def test_cancelled_run_forgets_checkpoint(fake_llm):
    fake_llm()
    runner = AnalysisRunner()
    deleted = []
    runner.saver.delete_thread = lambda tid: deleted.append(tid)

    async def go():
        gen = runner.start("We store customer emails for 5 years.", Domain.GDPR)
        async for e in gen:  # stop mid-run, after the graph has started
            if e["type"] == "step" and e["node"] != "privacy":
                break
        await gen.aclose()  # client disconnect

    asyncio.run(go())
    assert len(deleted) >= 1
