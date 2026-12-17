"""Offline tests of request accounting. No model, server, credential or network."""
import asyncio
import time

import httpx
import pytest

import phase3_generation as campaign


@pytest.fixture
def meter(tmp_path, monkeypatch):
    monkeypatch.setattr(campaign, "LOG", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(campaign, "count", lambda tok, body: body["test_bound"])
    m = campaign.Meter(None)
    m.qid = "test"
    m.status = None
    m.headers = {}
    return m


def request(bound):
    return httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions",
                         json=dict(model=campaign.MODEL, max_tokens=1500, test_bound=bound))


def test_local_rejection_is_not_billed(meter):
    with pytest.raises(campaign.Stop):
        asyncio.run(meter.before(request(4901)))
    assert not campaign.LOG.exists()


def test_timeout_keeps_reservation_after_restart(meter):
    asyncio.run(meter.before(request(4900)))
    assert campaign.rows(campaign.LOG)[0]["cumulative_max_micro_usd"] == 1390
    meter.finish(error="Timeout")
    reloaded = campaign.Meter(None)
    assert reloaded.calls == meter.calls and len(meter.calls) == 2
    assert "total" not in meter.calls[-1]


def test_cap_prevents_31st_attempt(meter):
    meter.calls = [dict(event="reserve", n=n, time=0) for n in range(1, 31)]
    with pytest.raises(campaign.Stop, match="campaign cap"):
        asyncio.run(meter.before(request(2500)))
    assert not campaign.LOG.exists()


def test_depleted_account(meter):
    meter.calls = [dict(event="end", n=1, limits={"remaining-requests": "0"}, time=0)]
    with pytest.raises(campaign.Stop, match="account limit"):
        asyncio.run(meter.before(request(2500)))
    assert not campaign.LOG.exists()


@pytest.mark.parametrize("times,used", [(1, 2000), (8, 50)])
def test_window_before_reservation(meter, monkeypatch, times, used):
    clock = [time.time()]
    for n in range(times):
        meter.calls.extend([dict(event="reserve", n=n+1, time=clock[0]),
                            dict(event="end", n=n+1, time=clock[0], total=used)])

    async def wait(seconds):
        clock[0] += seconds

    initial = clock[0]
    monkeypatch.setattr(campaign.time, "time", lambda: clock[0])
    monkeypatch.setattr(campaign.asyncio, "sleep", wait)
    asyncio.run(meter.before(request(3000)))
    assert clock[0] - initial >= 61


def test_retry_after():
    assert campaign.retry_seconds("26") == 27
    assert campaign.retry_seconds("bad") == 65
    assert campaign.retry_seconds("Tue, 01 Jan 2097 00:00:00 GMT") > 180
