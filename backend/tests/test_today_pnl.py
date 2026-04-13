def test_today_pnl_uses_actual_entry_price(client, token, monkeypatch):
    from app.core import cache_utils
    from app.core.cache import cache
    from app.services import trading_rules

    monkeypatch.setattr(trading_rules.TradingRules, "is_market_closed", staticmethod(lambda: False))

    def fake_hgetall(_key):
        return {
            "1": {
                "symbol": "rb2605",
                "direction": "long",
                "volume": 1,
                "entry_price": 0,
                "actual_entry_price": 3500,
                "current_price": 3510,
            }
        }

    monkeypatch.setattr(cache, "hgetall", fake_hgetall)

    def fake_get_cache(_kind, **kwargs):
        if _kind == "price" and kwargs.get("symbol") in ["rb2605", "SHFE.rb2605"]:
            return {"price": 3510, "open": 3490}
        return None

    monkeypatch.setattr(cache_utils, "get_cache", fake_get_cache)

    r = client.get("/api/account/summary", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    j = r.json()
    assert j["code"] == 0
    assert j["data"]["today_pnl"] != 0


def test_today_pnl_falls_back_to_open_when_cost_missing(client, token, monkeypatch):
    from app.core import cache_utils
    from app.core.cache import cache
    from app.services import trading_rules

    monkeypatch.setattr(trading_rules.TradingRules, "is_market_closed", staticmethod(lambda: False))

    def fake_hgetall(_key):
        return {
            "1": {
                "symbol": "rb2605",
                "direction": "long",
                "volume": 1,
                "entry_price": 0,
                "actual_entry_price": 0,
                "current_price": 3510,
            }
        }

    monkeypatch.setattr(cache, "hgetall", fake_hgetall)

    def fake_get_cache(_kind, **kwargs):
        if _kind == "price" and kwargs.get("symbol") == "rb2605":
            return {"price": 3510, "open": 3490}
        return None

    monkeypatch.setattr(cache_utils, "get_cache", fake_get_cache)

    r = client.get("/api/account/summary", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    j = r.json()
    assert j["code"] == 0
    assert j["data"]["today_pnl"] != 0
