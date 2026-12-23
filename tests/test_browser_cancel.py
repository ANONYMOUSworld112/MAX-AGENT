import concurrent.futures
import threading
import time

from actions import browser_control
from core.contracts import ActionRequest, ActionStatus, ChannelTrust, RiskLevel
from core.gateway import ExecutionGateway


def test_playwright_wait_cancels_provider_future_on_gateway_stop(monkeypatch):
    provider_started = threading.Event()
    provider_cancelled = threading.Event()

    class FakeFuture:
        def result(self, timeout=None):
            provider_started.set()
            if provider_cancelled.wait(timeout):
                raise concurrent.futures.CancelledError()
            raise concurrent.futures.TimeoutError()

        def cancel(self):
            provider_cancelled.set()
            return True

    monkeypatch.setattr(
        browser_control.asyncio,
        "run_coroutine_threadsafe",
        lambda _coro, _loop: FakeFuture(),
    )
    session = browser_control._BrowserSession.__new__(browser_control._BrowserSession)
    session._loop = object()
    session.browser_name = "fake"

    gateway = ExecutionGateway(max_workers=1)
    gateway.register_action_risk("web_search", RiskLevel.LOW)
    gateway.register_handler("web_search", lambda _n, _p: session.run(object()))
    results = []
    request = ActionRequest(action="web_search", risk_level=RiskLevel.LOW,
                            channel_trust=ChannelTrust.TRUSTED)
    worker = threading.Thread(target=lambda: results.append(gateway.execute(request)))
    worker.start()

    assert provider_started.wait(1), results[0].error_message if results else "no result"
    gateway.cancel_pending()
    worker.join(1)

    assert provider_cancelled.is_set()
    assert not worker.is_alive()
    assert results and results[0].status is ActionStatus.CANCELLED
    gateway.shutdown()
