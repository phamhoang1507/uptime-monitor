from logic import DOWN, UNKNOWN, UP, decide


def state(status, since=100, failures=0):
    return {"status": status, "since": since, "consecutive_failures": failures}


def test_first_ok_is_up_without_alert():
    d = decide(None, True, 1000, 2)
    assert d.new_status == UP and d.changed and not d.should_alert


def test_single_failure_does_not_flip_up():
    d = decide(state(UP), False, 1000, 2)
    assert d.new_status == UP and not d.changed and not d.should_alert and d.consecutive_failures == 1


def test_second_failure_flips_down_with_alert():
    d = decide(state(UP, failures=1), False, 1000, 2)
    assert d.new_status == DOWN and d.should_alert and d.prev_status == UP


def test_staying_down_never_alerts_again():
    d = decide(state(DOWN, since=500, failures=5), False, 1000, 2)
    assert d.new_status == DOWN and not d.changed and not d.should_alert and d.since == 500


def test_recovery_alerts():
    d = decide(state(DOWN, since=500, failures=5), True, 1000, 2)
    assert d.new_status == UP and d.should_alert and d.prev_since == 500 and d.consecutive_failures == 0


def test_first_failure_is_unknown_then_down():
    d1 = decide(None, False, 1000, 2)
    assert d1.new_status == UNKNOWN and not d1.should_alert
    d2 = decide(state(UNKNOWN, failures=1), False, 1060, 2)
    assert d2.new_status == DOWN and d2.should_alert and d2.prev_status == UNKNOWN


def test_threshold_one_flips_immediately():
    d = decide(state(UP), False, 1000, 1)
    assert d.new_status == DOWN and d.should_alert
