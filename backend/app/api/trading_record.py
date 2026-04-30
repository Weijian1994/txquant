import logging
from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.db import get_db
from app.models.user import User
from app.models.order import Order, OrderStatus
from app.models.position import Position
from app.schemas.common import ApiResponse
from app.core.deps import get_current_user_id, get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/trading-record", tags=["trading-record"])


@router.get("", response_model=ApiResponse)
async def get_trading_records(
    time_range: str = Query("all", pattern="^(all|today|week|month)$", description="时间范围"),
    symbol: Optional[str] = Query(None, description="交易品种"),
    page: int = Query(1, ge=1, description="页码"),
    limit: int = Query(20, ge=1, le=100, description="每页数量"),
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """获取交易记录
    
    - **time_range**: 时间范围，可选值：all（全部）、today（今日）、week（本周）、month（本月）
    - **symbol**: 交易品种代码，为空则查询所有品种
    - **page**: 页码，从1开始
    - **limit**: 每页数量，1-100
    
    返回分页的交易记录列表，包含交易时间、品种、方向、价格、数量、盈亏等信息
    """
    try:
        # 构建查询
        query = db.query(Order).filter(Order.user_id == user_id)
        
        # 时间范围筛选
        if time_range == "today":
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            query = query.filter(Order.created_at >= today)
            logger.debug(f"Filtering orders for today: {today}")
        elif time_range == "week":
            week_ago = datetime.now() - timedelta(days=7)
            query = query.filter(Order.created_at >= week_ago)
            logger.debug(f"Filtering orders for the past week: {week_ago}")
        elif time_range == "month":
            month_ago = datetime.now() - timedelta(days=30)
            query = query.filter(Order.created_at >= month_ago)
            logger.debug(f"Filtering orders for the past month: {month_ago}")
        else:
            logger.debug("Filtering all orders")
        
        # 品种筛选
        if symbol:
            query = query.filter(Order.symbol == symbol)
            logger.debug(f"Filtering orders for symbol: {symbol}")
        
        # 计算总数
        total = query.count()
        logger.debug(f"Total orders found: {total}")
        
        # 分页
        offset = (page - 1) * limit
        logger.debug(f"Pagination: page={page}, limit={limit}, offset={offset}")
        orders = query.order_by(Order.created_at.desc()).offset(offset).limit(limit).all()
        logger.debug(f"Fetched {len(orders)} orders")
        
        # 检查订单是否过期（超过当日的未成交订单视为过期）
        beijing_timezone = ZoneInfo("Asia/Shanghai")
        today_start = datetime.now(beijing_timezone).replace(hour=0, minute=0, second=0, microsecond=0)
        
        # 构建响应数据
        records = []
        for order in orders:
            # 计算盈亏
            profit = order.pnl or 0

            direction = order.direction.value if hasattr(order.direction, "value") else (order.direction or "buy")
            status = order.status.value if hasattr(order.status, "value") else (order.status or "pending")
            
            # 检查订单是否过期
            try:
                # 处理时区，确保 order.created_at 是带时区的
                if order.created_at.tzinfo is None:
                    # 假设数据库中的时间是北京时区的本地时间
                    order_time = order.created_at.replace(tzinfo=beijing_timezone)
                else:
                    # 如果已经带有时区，转换为北京时区
                    order_time = order.created_at.astimezone(beijing_timezone)
                
                # 检查订单是否在今天之前创建且状态为未成交
                is_expired = order_time < today_start and status in ["pending", "submitted", "partial_filled"]
            except Exception as e:
                # 异常情况下，使用更简单的判断逻辑
                # 直接比较日期部分（忽略时区）
                order_date = order.created_at.date()
                today_date = today_start.date()
                is_expired = order_date < today_date and status in ["pending", "submitted", "partial_filled"]
            
            records.append({
                "id": order.id,
                "order_id": order.order_id,
                "time": order.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                "symbol": order.symbol,
                "direction": direction,
                "price": order.price,
                "volume": order.volume,
                "profit": profit,
                "fee": order.fee or 0,
                "status": status,
                "is_expired": is_expired
            })
        
        logger.debug(f"Returning {len(records)} trading records for user {user_id}")
        
        return ApiResponse(
            code=0,
            msg="success",
            data={
                "records": records,
                "total": total,
                "page": page,
                "limit": limit
            }
        )
    except Exception as e:
        logger.error(f"获取交易记录失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return ApiResponse(code=500, msg=f"获取交易记录失败: {str(e)}", data=None)


@router.get("/statistics", response_model=ApiResponse)
async def get_trading_statistics(
    time_range: str = Query("all", pattern="^(all|today|week|month)$", description="时间范围"),
    symbol: Optional[str] = Query(None, description="交易品种"),
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """获取交易统计数据
    
    - **time_range**: 时间范围，可选值：all（全部）、today（今日）、week（本周）、month（本月）
    - **symbol**: 交易品种代码，为空则查询所有品种
    
    返回交易统计数据，包括总交易次数、胜率、平均盈亏、总盈亏等信息
    """
    try:
        # 构建查询
        query = db.query(Order).filter(Order.user_id == user_id, Order.status == OrderStatus.filled)
        
        # 时间范围筛选
        if time_range == "today":
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            query = query.filter(Order.created_at >= today)
        elif time_range == "week":
            week_ago = datetime.now() - timedelta(days=7)
            query = query.filter(Order.created_at >= week_ago)
        elif time_range == "month":
            month_ago = datetime.now() - timedelta(days=30)
            query = query.filter(Order.created_at >= month_ago)
        
        # 品种筛选
        if symbol:
            query = query.filter(Order.symbol == symbol)
        
        orders = query.all()
        
        # 计算统计数据
        total_trades = len(orders)
        profitable_trades = 0
        total_profit = 0
        total_fee = 0
        
        for order in orders:
            profit = order.pnl or 0
            fee = order.fee or 0
            total_profit += profit
            total_fee += fee
            if profit > 0:
                profitable_trades += 1
        
        win_rate = (profitable_trades / total_trades * 100) if total_trades > 0 else 0
        avg_profit = (total_profit / total_trades) if total_trades > 0 else 0
        avg_fee = (total_fee / total_trades) if total_trades > 0 else 0
        
        logger.debug(f"Trading statistics for user {user_id}: total_trades={total_trades}, profitable_trades={profitable_trades}, win_rate={win_rate}, total_profit={total_profit}, avg_profit={avg_profit}, total_fee={total_fee}, avg_fee={avg_fee}")
        
        return ApiResponse(
            code=0,
            msg="success",
            data={
                "totalTrades": total_trades,
                "winRate": round(win_rate, 2),
                "avgProfit": round(avg_profit, 2),
                "totalProfit": round(total_profit, 2),
                "totalFee": round(total_fee, 2),
                "avgFee": round(avg_fee, 2)
            }
        )
    except Exception as e:
        logger.error(f"获取交易统计数据失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return ApiResponse(code=500, msg=f"获取交易统计数据失败: {str(e)}", data=None)


@router.get("/symbols", response_model=ApiResponse)
async def get_trading_symbols(
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """获取交易品种列表
    
    返回用户所有交易过的品种列表，包含品种代码和中文名称
    """
    try:
        # 从订单表中获取所有唯一的品种
        symbols = db.query(Order.symbol).filter(Order.user_id == user_id).distinct().all()
        symbol_list = [s[0] for s in symbols]
        
        # 构建响应数据
        symbol_data = []
        from app.utils.instrument import InstrumentHelper
        for symbol in symbol_list:
            # 提取品种代码前缀（去掉合约月份）
            import re
            match = re.match(r'^([a-zA-Z]+)', symbol)
            base_symbol = match.group(1) if match else symbol
            # 使用 InstrumentHelper 获取品种名称
            symbol_name = InstrumentHelper.get_instrument_name(base_symbol)
            symbol_data.append({
                "value": symbol,
                "label": symbol_name
            })
        
        return ApiResponse(
            code=0,
            msg="success",
            data=symbol_data
        )
    except Exception as e:
        logger.error(f"获取交易品种列表失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return ApiResponse(code=500, msg=f"获取交易品种列表失败: {str(e)}", data=None)


@router.get("/export")
async def export_trading_records(
    time_range: str = Query("all", pattern="^(all|today|week|month)$", description="时间范围"),
    symbol: Optional[str] = Query(None, description="交易品种"),
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """导出交易记录
    
    - **time_range**: 时间范围，可选值：all（全部）、today（今日）、week（本周）、month（本月）
    - **symbol**: 交易品种代码，为空则导出所有品种
    
    导出交易记录为CSV格式文件，包含交易时间、品种、方向、价格、数量、盈亏、状态等信息
    """
    try:
        # 构建查询
        query = db.query(Order).filter(Order.user_id == user_id)
        
        # 时间范围筛选
        if time_range == "today":
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            query = query.filter(Order.created_at >= today)
        elif time_range == "week":
            week_ago = datetime.now() - timedelta(days=7)
            query = query.filter(Order.created_at >= week_ago)
        elif time_range == "month":
            month_ago = datetime.now() - timedelta(days=30)
            query = query.filter(Order.created_at >= month_ago)
        
        # 品种筛选
        if symbol:
            query = query.filter(Order.symbol == symbol)
        
        orders = query.order_by(Order.created_at.desc()).all()
        
        # 构建CSV内容
        import csv
        import io
        from fastapi.responses import StreamingResponse
        
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["时间", "品种", "方向", "价格", "数量", "盈亏", "状态"])
        
        for order in orders:
            profit = order.pnl or 0
            
            writer.writerow([
                order.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                order.symbol,
                "买入" if order.direction == "buy" else "卖出",
                order.price,
                order.volume,
                profit,
                "已成交" if order.status == "filled" else "未成交"
            ])
        
        output.seek(0)
        
        return StreamingResponse(
            output,
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=交易记录_{datetime.now().strftime('%Y%m%d')}.csv"
            }
        )
    except Exception as e:
        logger.error(f"导出交易记录失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return ApiResponse(code=500, msg=f"导出交易记录失败: {str(e)}", data=None)
