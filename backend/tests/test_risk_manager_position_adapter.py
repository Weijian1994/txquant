class _Pos:
    def __init__(self, pos_long=0, pos_short=0):
        self.pos_long = pos_long
        self.pos_short = pos_short


def test_position_limit_uses_pos_long_short():
    from engine.risk_manager import RiskManager

    rm = RiskManager()
    pos = _Pos(pos_long=5, pos_short=0)
    risk_config = {"max_position_future": 10}
    assert rm.check_position_limit(pos, "SHFE.rb2401", 6, risk_config) is False

