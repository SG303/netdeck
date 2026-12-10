from netdeck.modules.ping.monitor import Tracker


def test_down_after_three_misses_up_on_first_reply():
    t = Tracker("pending")
    assert t.observe(False) is None
    assert t.observe(False) is None
    assert t.observe(False) == "down"
    assert t.observe(False) is None
    assert t.observe(True) == "up"
    assert t.observe(True) is None


def test_reply_resets_the_miss_counter():
    t = Tracker("up")
    t.observe(False)
    t.observe(False)
    t.observe(True)
    t.observe(False)
    t.observe(False)
    assert t.state == "up"
    assert t.observe(False) == "down"


def test_reset_after_gap():
    t = Tracker("up")
    t.observe(False)
    t.observe(False)
    t.reset()
    assert t.observe(False) is None
    assert t.state == "up"
