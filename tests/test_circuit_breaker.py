from weather_light.adapters.circuit_breaker import CircuitBreaker


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def broken(clock):
    breaker = CircuitBreaker(max_failures=3, break_seconds=300, clock=clock)
    for _ in range(3):
        assert breaker.allow()
        breaker.failed()
    return breaker


def test_blocks_after_three_failures_in_a_row():
    clock = Clock()
    breaker = broken(clock)
    clock.now = 299
    assert not breaker.allow()


def test_success_resets_the_count():
    breaker = CircuitBreaker(max_failures=3)
    for _ in range(3):
        breaker.failed()
        breaker.failed()
        breaker.succeeded()
    assert breaker.allow()


def test_one_caller_tries_again_after_the_break():
    clock = Clock()
    breaker = broken(clock)
    clock.now = 300
    assert breaker.allow()
    assert not breaker.allow()
    breaker.succeeded()
    assert breaker.allow() and breaker.allow()


def test_failed_retry_starts_another_break():
    clock = Clock()
    breaker = broken(clock)
    clock.now = 300
    assert breaker.allow()
    clock.now = 305
    breaker.failed()
    clock.now = 604
    assert not breaker.allow()
    clock.now = 605
    assert breaker.allow()
