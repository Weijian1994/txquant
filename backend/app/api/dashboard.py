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
logger = logging.getLogger(__name__)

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
    # 不使用缓存，确保每次请求都获取最新数据
    # 从TQSDK实时获取数据，避免缓存导致的数据过期问题
    cache_key = f"dashboard:data:{user.id}"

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
        logger.info(f"获取用户 {user.id} 的持仓数据，Redis 缓存键: data:{user.id}:positions")
        positions_data = cache.hgetall(f"data:{user.id}:positions")
        logger.info(f"从 Redis 获取到的持仓数据: {positions_data}")
        
        if positions_data:
            # 从 Redis 缓存获取持仓数据
            from app.services.trading_rules import TradingRules
            from app.services.price_service_v2 import get_price_service_v2
            from datetime import datetime
            now = datetime.now()
            
            # 获取价格服务实例
            price_service = get_price_service_v2()
            
            # 合并同品种持仓逻辑
            merged_map = {}
            
            for pos_id, pos_data in positions_data.items():
                logger.info(f"处理持仓 {pos_id}: {pos_data}")
                if isinstance(pos_data, dict):
                    symbol = pos_data.get("symbol", "").lower()
                    # 对于CZCE品种，将3位年份格式(如 ur609)转换为4位年份格式(如 ur2609)
                    import re
                    match = re.match(r'^([a-zA-Z]+)(\d{3})$', symbol.split('.')[-1])
                    if match:
                        prefix = match.group(1)
                        year_digits = match.group(2)
                        exchange = TradingRules.get_exchange_prefix(symbol)
                        if exchange == 'CZCE':
                            month = int(year_digits[-2:])
                            if 1 <= month <= 12:
                                year = '2' + year_digits[0]
                                symbol = f"{prefix}{year}{year_digits[-2:]}"
                    entry_price = pos_data.get("entry_price", 0)
                    volume = pos_data.get("volume", 0)
                    direction_raw = pos_data.get("direction", "long")
                    direction = "long" if direction_raw in ["long", 1, "1"] else "short"
                    mode = pos_data.get("mode", "sim")
                    created_at_str = pos_data.get("created_at")
                    
                    # 唯一键：品种 + 方向 + 模式
                    # 处理 symbol 格式 (SHFE.rb2605 -> rb2605)，统一转为小写以保持一致性
                    # 对于CZCE品种，将3位年份格式(如 ur609)转换为4位年份格式(如 ur2609)
                    symbol_code = (symbol.split('.')[-1] if '.' in symbol else symbol).lower()
                    import re
                    # 检测3位年份格式（如 ur609）并转换为4位年份格式（如 ur2609）
                    match = re.match(r'^([a-zA-Z]+)(\d{3})$', symbol_code)
                    if match:
                        prefix = match.group(1)
                        year_digits = match.group(2)
                        # 判断交易所，CZCE品种需要转换
                        exchange = TradingRules.get_exchange_prefix(symbol_code)
                        if exchange == 'CZCE':
                            # 将3位年份转换为4位（假设是20xx年）
                            month = int(year_digits[-2:])
                            if 1 <= month <= 12:
                                year = '2' + year_digits[0]
                                symbol_code = f"{prefix}{year}{year_digits[-2:]}"
                    key = f"{symbol_code}_{direction}_{mode}"
                    
                    # 从PriceServiceV2获取最新价格，兼容多种格式
                    price1 = price_service.get_price(symbol)
                    price2 = price_service.get_price(symbol_code)
                    price3 = pos_data.get("current_price")
                    current_price = price1 or price2 or price3
                    logger.info(f"获取价格: symbol={symbol}, symbol_code={symbol_code}, price1={price1}, price2={price2}, price3={price3}, current_price={current_price}")
                    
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
                    
                    # 计算成本价格，与WebSocket接口一致
                    actual_entry_price = pos_data.get("actual_entry_price", 0)
                    is_trading_time = not TradingRules.is_market_closed()
                    cost_price = actual_entry_price or entry_price or (pos_data.get("open") if (pos_data.get("open") and is_trading_time) else None)
                    
                    # 计算开仓手续费 (基于名义价值)，与WebSocket接口一致
                    # 使用实际成交价格或开仓价格，确保不为0
                    fee_price = actual_entry_price or entry_price or pos_data.get("open") or 1.0
                    open_fee = TradingRules.calculate_fee(symbol_code, volume, fee_price, is_open=True)
                    
                    # 计算最新盈亏
                    unrealized_pnl = 0.0
                    if current_price and cost_price:
                        if direction == "long" or direction == 1:
                            unrealized_pnl = (current_price - cost_price) * volume * multiplier
                        else:
                            unrealized_pnl = (cost_price - current_price) * volume * multiplier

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
                            "margin_sum": TradingRules.calculate_margin(symbol_code, volume, cost_price or 0.0)
                        }
                    else:
                        # 防止重复计算：如果已存在相同品种、方向、模式的持仓，检查是否是重复数据
                        # 当发现重复（volume相同且entry_price相近），使用最新数据而不是累加
                        existing_item = merged_map[key]
                        if volume == existing_item["volume"] and abs(entry_price - (existing_item["entry_price_sum"] / existing_item["volume"]) if existing_item["volume"] > 0 else 0) < 1.0:
                            # 这可能是重复数据，使用最新数据更新
                            existing_item["current_price"] = current_price
                            existing_item["unrealized_pnl"] = net_unrealized_pnl
                            existing_item["fee"] = open_fee
                            existing_item["created_at"] = created_at
                            existing_item["is_today"] = is_today_open if is_today_open else existing_item.get("is_today", False)
                            existing_item["merged_ids"].append(pos_id)
                            existing_item["margin_sum"] = TradingRules.calculate_margin(symbol_code, volume, cost_price or 0.0)
                        else:
                            # 真正的不同持仓，进行累加合并
                            existing_item["volume"] += volume
                            existing_item["entry_price_sum"] += entry_price * volume
                            existing_item["unrealized_pnl"] += net_unrealized_pnl
                            existing_item["fee"] += open_fee
                            existing_item["merged_ids"].append(pos_id)
                            existing_item["margin_sum"] += TradingRules.calculate_margin(symbol_code, volume, cost_price or 0.0)
                            if is_today_open:
                                existing_item["is_today"] = True
                            if created_at and (not existing_item["created_at"] or created_at < existing_item["created_at"]):
                                existing_item["created_at"] = created_at
            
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
            positions_res = await asyncio.to_thread(get_positions, db, user)
        
        summary_data = summary_res.data if hasattr(summary_res, 'data') else summary_res.get('data')
        future_data = future_res.data if hasattr(future_res, 'data') else future_res.get('data')
        stock_data = stock_res.data if hasattr(stock_res, 'data') else stock_res.get('data')
        strategies_data = strategies_res.data if hasattr(strategies_res, 'data') else strategies_res.get('data')
        positions_payload = positions_res.data if hasattr(positions_res, 'data') else positions_res.get('data')

        desired_mode = None
        try:
            desired_mode = (future_data or {}).get("mode") or (summary_data or {}).get("desired_mode")
        except Exception:
            desired_mode = None
        executor_connected = bool((summary_data or {}).get("executor_connected")) if isinstance(summary_data, dict) else False
        executor_is_real = bool((summary_data or {}).get("executor_is_real")) if isinstance(summary_data, dict) else False
        if desired_mode == "real" and (not executor_is_real):
            executor_connected = False

        positions_source = "db"
        try:
            positions_source = "redis" if positions_data else "db"
        except Exception:
            positions_source = "db"

        if desired_mode == "real" and not executor_connected:
            positions_payload = []
            positions_source = "unavailable"

        dashboard_data = {
            "summary": summary_data,
            "future": future_data,
            "stock": stock_data,
            "strategies": strategies_data,
            "positions": positions_payload,
            "meta": {
                "desired_mode": desired_mode,
                "executor_connected": executor_connected,
                "executor_is_real": executor_is_real,
                "tqsdk_status": (summary_data or {}).get("tqsdk_status") if isinstance(summary_data, dict) else None,
                "data_source": (summary_data or {}).get("data_source") if isinstance(summary_data, dict) else None,
                "authoritative": (summary_data or {}).get("authoritative") if isinstance(summary_data, dict) else None,
                "positions_source": positions_source,
                "note": (summary_data or {}).get("note") if isinstance(summary_data, dict) else None,
            }
        }
        
        # 写入缓存
        try:
            from app.core.cache_utils import set_cache
            set_cache("dashboard", dashboard_data, user_id=user.id)
        except Exception as e:
            logging.getLogger(__name__).debug(f"Dashboard cache set error: {e}")
            
        return ApiResponse(code=0, msg="success", data=dashboard_data)
    except Exception as e:
        import traceback
        logger.error(f"Dashboard data error: {e}")
        logger.error(traceback.format_exc())
        return ApiResponse(
            code=1005,
            msg=f"获取仪表盘数据失败: {str(e)}",
            data=None
        )
