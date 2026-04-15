import time


class _Order:
    def __init__(self, order_id="OID1", status="ALIVE", volume_orign=5, volume_left=5):
        self.order_id = order_id
        self.status = status
        self.volume_orign = volume_orign
        self.volume_left = volume_left


class _Quote:
    def __init__(self, upper_limit=1000, lower_limit=0):
        self.upper_limit = upper_limit
        self.lower_limit = lower_limit


class _Pos:
    def __init__(self, pos_long=0, pos_short=0, volume_long_today=0, volume_short_today=0):
        self.pos_long = pos_long
        self.pos_short = pos_short
        self.volume_long_today = volume_long_today
        self.volume_short_today = volume_short_today


def test_cancel_order_accepts_finished_with_left_volume():
    from executor.future_executor import FutureExecutor

    order = _Order(order_id="OID2", status="ALIVE", volume_orign=5, volume_left=5)

    class Api:
        def __init__(self):
            self.calls = 0

        def get_order(self):
            return {order.order_id: order}

        def cancel_order(self, o):
            assert o is order

        def wait_update(self):
            self.calls += 1
            if self.calls == 1:
                order.status = "FINISHED"
                order.volume_left = 3

    ex = FutureExecutor()
    ex.connected = True
    ex.api = Api()
    assert ex.cancel_order("OID2") is True


def test_place_order_normalizes_offset_close_today():
    from executor.future_executor import FutureExecutor

    captured = {}

    class Api:
        def __init__(self):
            self.calls = 0

        def get_quote(self, symbol):
            return _Quote(upper_limit=4000, lower_limit=1)

        def wait_update(self):
            self.calls += 1

        def insert_order(self, **kwargs):
            captured.update(kwargs)
            return _Order(order_id="OID3", status="ALIVE", volume_orign=kwargs.get("volume", 0), volume_left=kwargs.get("volume", 0))

    ex = FutureExecutor()
    ex.connected = True
    ex.api = Api()
    ex.positions = {"SHFE.rb2401": _Pos(pos_long=1, volume_long_today=1)}

    o = ex.place_order(symbol="SHFE.rb2401", direction="SELL", offset="CLOSE", volume=1, price=3500, timeout=1)
    assert o is not None
    assert captured["offset"] == "CLOSETODAY"


def test_place_order_maps_close_today_alias():
    from executor.future_executor import FutureExecutor

    captured = {}

    class Api:
        def __init__(self):
            self.calls = 0

        def get_quote(self, symbol):
            return _Quote(upper_limit=4000, lower_limit=1)

        def wait_update(self):
            self.calls += 1

        def insert_order(self, **kwargs):
            captured.update(kwargs)
            return _Order(order_id="OID4", status="ALIVE", volume_orign=kwargs.get("volume", 0), volume_left=kwargs.get("volume", 0))

    ex = FutureExecutor()
    ex.connected = True
    ex.api = Api()

    start = time.time()
    o = ex.place_order(symbol="rb2401", direction="BUY", offset="CLOSE_TODAY", volume=1, price=3500, timeout=1)
    assert o is not None
    assert captured["symbol"].startswith("SHFE.")
    assert captured["offset"] == "CLOSETODAY"
    assert (time.time() - start) < 2.5

