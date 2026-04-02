import asyncio
import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict, Any

from app.db import get_db
from app.models.user import User
from app.core.deps import get_current_user
from app.core.cache import cache
from app.schemas.common import ApiResponse
from app.api.account import get_account_summary, get_future_account, get_stock_account
from app.api.strategies import get_strategies
from app.api.positions import get_positions

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

@router.get("", response_model=ApiResponse)
async def get_dashboard_data(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    聚合首页所需的所有数据：
    1. 账户概览 (summary)
    2. 期货账户配置 (future)
    3. 股票账户配置 (stock)
    4. 策略状态与配置 (strategies)
    5. 持仓明细 (positions)
    """
    # 优先从缓存获取，缓存时间设为 2 秒，既保证了实时性，又能在高并发/快速切换时显著减轻后端压力
    cache_key = f"dashboard:data:{user.id}"
    try:
        cached_data = cache.get(cache_key)
        if cached_data:
            return ApiResponse(code=0, msg="success", data=cached_data)
    except Exception as e:
        logging.getLogger(__name__).debug(f"Dashboard cache get error: {e}")

    try:
        # 使用 asyncio.gather 实现并行调用（虽然内部目前是同步 IO，但在 FastAPI/Uvicorn 环境下仍有一定调度优势）
        summary_task = get_account_summary(db, user)
        future_task = get_future_account(db, user)
        stock_task = get_stock_account(db, user)
        strategies_task = get_strategies(db, user.id)
        
        results = await asyncio.gather(
            summary_task,
            future_task,
            stock_task,
            strategies_task,
            return_exceptions=True
        )
        
        # 处理可能的异常
        for res in results:
            if isinstance(res, Exception):
                raise res
                
        summary_res, future_res, stock_res, strategies_res = results
        
        # 尝试从 Redis 缓存获取持仓数据
        from app.core.cache import cache
        positions_data = cache.hgetall(f"positions:{user.id}")
        
        if positions_data:
            # 从 Redis 缓存获取持仓数据
            from app.services.trading_rules import TradingRules
            from datetime import datetime
            now = datetime.now()
            
            # 合并同品种持仓逻辑
            merged_map = {}
            
            # 批量获取价格数据以优化性能
            symbols_to_fetch = set()
            for pos_data in positions_data.values():
                if isinstance(pos_data, dict):
                    symbol = pos_data.get("symbol", "")
                    if symbol:
                        symbols_to_fetch.add(symbol)
                        # 添加可能的变体 Key
                        if '.' in symbol:
                            symbols_to_fetch.add(symbol.split('.')[1])
                            symbols_to_fetch.add(symbol.split('.')[-1])
                        else:
                            symbols_to_fetch.add(symbol)
            
            # 批量获取价格
            price_map = {}
            for s in symbols_to_fetch:
                p_data = cache.get(f"price:{s}")
                if p_data:
                    price_map[s] = p_data
            
            for pos_id, pos_data in positions_data.items():
                if isinstance(pos_data, dict):
                    symbol = pos_data.get("symbol", "")
                    entry_price = pos_data.get("entry_price", 0)
                    volume = pos_data.get("volume", 0)
                    direction_raw = pos_data.get("direction", "long")
                    direction = "long" if direction_raw in ["long", 1, "1"] else "short"
                    mode = pos_data.get("mode", "sim")
                    created_at_str = pos_data.get("created_at")
                    
                    # 唯一键：品种 + 方向 + 模式
                    # 处理 symbol 格式 (SHFE.rb2605 -> rb2605)
                    symbol_code = symbol.split('.')[1] if '.' in symbol else symbol
                    key = f"{symbol_code}_{direction}_{mode}"
                    
                    # 从预取的 price_map 获取最新价格
                    # 兼容多种 Key 格式：全代码、简洁代码、以及各种变体
                    price_data = price_map.get(symbol) or price_map.get(symbol_code)
                    if not price_data and '.' in symbol:
                        # 尝试前缀和后缀
                        parts = symbol.split('.')
                        for p in parts:
                            if p in price_map:
                                price_data = price_map[p]
                                break
                    
                    current_price = price_data.get("price") if (price_data and isinstance(price_data, dict)) else pos_data.get("current_price")
                    
                    # 判断资产类型
                    is_stock = False
                    if len(symbol_code) == 6 and symbol_code.isdigit():
                        is_stock = True
                    
                    # 期货市场标记
                    market = pos_data.get("market", "future")
                    if is_stock:
                        market = "stock"

                    # 判断是否为今日开仓
                    is_today_open = False
                    if created_at_str:
                        try:
                            if 'Z' in created_at_str:
                                created_at = datetime.fromisoformat(created_at_str.replace('Z', '+00:00'))
                            else:
                                created_at = datetime.fromisoformat(created_at_str)
                            if created_at.date() == now.date():
                                is_today_open = True
                        except Exception:
                            created_at = None
                    else:
                        created_at = None

                    # 计算乘数
                    multiplier = TradingRules.get_multiplier(symbol_code)
                    
                    # 计算开仓手续费 (基于名义价值)
                    open_fee = TradingRules.calculate_fee(symbol_code, volume, entry_price, is_open=True)
                    
                    # 计算最新盈亏
                    unrealized_pnl = 0.0
                    if current_price and entry_price:
                        if direction == "long" or direction == 1:
                            unrealized_pnl = (current_price - entry_price) * volume * multiplier
                        else:
                            unrealized_pnl = (entry_price - current_price) * volume * multiplier

                    # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
                    net_unrealized_pnl = unrealized_pnl - open_fee
                    
                    if key not in merged_map:
                        merged_map[key] = {
                            "symbol": symbol_code,
                            "direction": direction,
                            "volume": volume,
                            "entry_price_sum": entry_price * volume,
                            "current_price": current_price,
                            "unrealized_pnl": net_unrealized_pnl,
                            "fee": open_fee,
                            "market": market,
                            "mode": mode,
                            "created_at": created_at,
                            "is_today": is_today_open,
                            "merged_ids": [pos_id],
                            "margin_sum": TradingRules.calculate_margin(symbol_code, volume, entry_price)
                        }
                    else:
                        item = merged_map[key]
                        item["volume"] += volume
                        item["entry_price_sum"] += entry_price * volume
                        item["unrealized_pnl"] += net_unrealized_pnl
                        item["fee"] += open_fee
                        item["merged_ids"].append(pos_id)
                        item["margin_sum"] += TradingRules.calculate_margin(symbol_code, volume, entry_price)
                        if is_today_open:
                            item["is_today"] = True # 如果有多个持仓且其中一个是今天开的，整体标记为包含今日仓
                        if created_at and (not item["created_at"] or created_at < item["created_at"]):
                            item["created_at"] = created_at
            
            position_list = []
            for key, item in merged_map.items():
                avg_entry_price = item["entry_price_sum"] / item["volume"] if item["volume"] > 0 else 0.0
                
                # 计算杠杆后的收益率 (盈亏 / 总保证金)
                pnl_percent = 0.0
                margin_sum = item.get("margin_sum", 0.0)
                if margin_sum > 0:
                    pnl_percent = (item["unrealized_pnl"] / margin_sum) * 100
                
                created_at_str = item["created_at"].isoformat() if item["created_at"] else None
                
                # 计算持仓时间字符串
                hold_time_str = "未知"
                if item["created_at"]:
                    delta = now - item["created_at"]
                    days, hours, minutes = delta.days, delta.seconds // 3600, (delta.seconds % 3600) // 60
                    hold_time_str = f"{days}天{hours}小时" if days > 0 else (f"{hours}小时{minutes}分" if hours > 0 else f"{minutes}分钟")
                
                position_list.append({
                    "symbol": item["symbol"],
                    "direction": item["direction"],
                    "volume": item["volume"],
                    "entry_price": float(avg_entry_price),
                    "current_price": float(item["current_price"]) if item["current_price"] is not None else None,
                    "unrealized_pnl": float(item["unrealized_pnl"]),
                    "pnl_percent": float(pnl_percent),
                    "fee": float(item["fee"]),
                    "market": item["market"],
                    "mode": item["mode"],
                    "created_at": created_at_str,
                    "is_today": item.get("is_today", False),
                    "hold_time": hold_time_str,
                    "merged_ids": item["merged_ids"]
                })
            
            positions_res = {"data": position_list}
        else:
            # 如果 Redis 缓存中没有数据，从数据库获取
            positions_res = get_positions(db, user)
        
        dashboard_data = {
            "summary": summary_res.data if hasattr(summary_res, 'data') else summary_res.get('data'),
            "future": future_res.data if hasattr(future_res, 'data') else future_res.get('data'),
            "stock": stock_res.data if hasattr(stock_res, 'data') else stock_res.get('data'),
            "strategies": strategies_res.data if hasattr(strategies_res, 'data') else strategies_res.get('data'),
            "positions": positions_res.data if hasattr(positions_res, 'data') else positions_res.get('data')
        }
        
        # 写入缓存
        try:
            cache.set(cache_key, dashboard_data, expire=2)
        except Exception as e:
            logging.getLogger(__name__).debug(f"Dashboard cache set error: {e}")
            
        return ApiResponse(code=0, msg="success", data=dashboard_data)
    except Exception as e:
        import traceback
        logger = logging.getLogger(__name__)
        logger.error(f"Dashboard data error: {e}")
        logger.error(traceback.format_exc())
        return ApiResponse(
            code=1005,
            msg=f"获取仪表盘数据失败: {str(e)}",
            data=None
        )
