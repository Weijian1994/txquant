"""通知格式化服务 - 优化通知内容的品牌展示"""

import json
import logging
from datetime import datetime
from typing import Dict, Optional, Any

logger = logging.getLogger(__name__)


class NotificationFormatter:
    """通知格式化器 - 统一品牌调性的通知内容"""
    
    # 品牌色彩配置
    BRAND_COLORS = {
        "primary": "#2563eb",      # 主色调 - 蓝色
        "success": "#10b981",      # 成功 - 绿色
        "warning": "#f59e0b",      # 警告 - 橙色
        "danger": "#ef4444",       # 危险 - 红色
        "info": "#3b82f6",         # 信息 - 蓝色
    }
    
    # 通知类型图标映射
    ICONS = {
        "take_profit": "🎯",
        "stop_loss": "🛡️",
        "close_position": "✅",
        "open_position": "📊",
        "price_alert": "📈",
        "system": "🔔",
    }
    
    # 通知类型标题模板
    TITLES = {
        "take_profit": "止盈提醒",
        "stop_loss": "止损提醒",
        "close_position": "平仓成功",
        "open_position": "开仓成功",
        "price_alert": "价格预警",
        "system": "系统通知",
    }
    
    @classmethod
    def format_notification(
        cls,
        notification_type: str,
        symbol: str,
        details: Dict[str, Any],
        url: str = "/"
    ) -> Dict[str, Any]:
        """
        格式化通知内容
        
        Args:
            notification_type: 通知类型 (take_profit, stop_loss, close_position, etc.)
            symbol: 交易品种
            details: 详细信息字典
            url: 点击跳转链接
        
        Returns:
            格式化后的通知数据字典
        """
        icon = cls.ICONS.get(notification_type, "🔔")
        title_base = cls.TITLES.get(notification_type, "通知")
        
        # 构建品牌化的标题
        title = f"{icon} {title_base} · 天行量化"
        
        # 根据类型构建内容
        body = cls._build_body(notification_type, symbol, details)
        
        # 构建完整的通知数据
        notification_data = {
            "notification": {
                "title": title,
                "body": body,
                "icon": "/favicon.ico",
                "badge": "/favicon.ico",
                "tag": f"{notification_type}_{symbol}",
                "requireInteraction": False,
                "renotify": True,
                "data": {
                    "url": url,
                    "type": notification_type,
                    "symbol": symbol,
                    "timestamp": int(datetime.now().timestamp()),
                    "details": details
                }
            },
            # 同时提供扁平化格式供Service Worker使用
            "title": title,
            "body": body,
            "url": url,
            "type": notification_type,
            "symbol": symbol
        }
        
        return notification_data
    
    @classmethod
    def _is_stock(cls, symbol: str) -> bool:
        """判断是否为股票代码"""
        # 股票代码特征：6位数字，或包含.SH/.SZ/.BJ后缀
        import re
        if '.' in symbol:
            code = symbol.split('.')[0]
        else:
            code = symbol
        return bool(re.match(r'^\d{6}$', code))
    
    @classmethod
    def _format_symbol(cls, symbol: str) -> str:
        """格式化合约代码显示"""
        if '.' in symbol:
            code, exchange = symbol.split('.')
            exchange_map = {
                'SH': '上证',
                'SZ': '深证',
                'BJ': '北交',
                'SHFE': '上期所',
                'DCE': '大商所',
                'CZCE': '郑商所',
                'CFFEX': '中金所',
                'INE': '能源中心',
            }
            exchange_name = exchange_map.get(exchange, exchange)
            return f"{code} ({exchange_name})"
        return symbol
    
    @classmethod
    def _get_unit(cls, symbol: str) -> str:
        """获取交易单位"""
        if cls._is_stock(symbol):
            return "股"
        return "手"
    
    @classmethod
    def _build_body(cls, notification_type: str, symbol: str, details: Dict[str, Any]) -> str:
        """构建通知正文内容"""
        
        # 格式化合约代码
        display_symbol = cls._format_symbol(symbol)
        unit = cls._get_unit(symbol)
        is_stock = cls._is_stock(symbol)
        
        if notification_type == "take_profit":
            pnl = details.get("pnl", 0)
            pnl_percent = details.get("pnl_percent", 0)
            price = details.get("price", 0)
            # 中国市场：红涨绿跌，盈利用🔴，亏损用🟢
            pnl_emoji = "�" if pnl >= 0 else "�"
            pnl_sign = "+" if pnl >= 0 else ""
            # 股票显示收益率，期货显示盈亏额
            if is_stock:
                return (
                    f"{display_symbol}\n"
                    f"🎯 止盈目标达成\n"
                    f"{pnl_emoji} 收益: {pnl_sign}{pnl_percent:.2f}% ({pnl_sign}{pnl:,.2f}元)\n"
                    f"💰 卖出价格: {price:,.3f}元"
                )
            else:
                return (
                    f"{display_symbol}\n"
                    f"🎯 止盈目标达成\n"
                    f"{pnl_emoji} 盈亏: {pnl_sign}{pnl:,.2f}元 ({pnl_sign}{pnl_percent:.2f}%)\n"
                    f"💰 平仓价格: {price:,.2f}"
                )
        
        elif notification_type == "stop_loss":
            pnl = details.get("pnl", 0)
            pnl_percent = details.get("pnl_percent", 0)
            price = details.get("price", 0)
            pnl_sign = "+" if pnl >= 0 else ""
            # 中国市场：红涨绿跌，盈利用🔴，亏损用🟢
            pnl_emoji = "🔴" if pnl >= 0 else "🟢"
            # 股票显示止损信息
            if is_stock:
                return (
                    f"{display_symbol}\n"
                    f"🛡️ 止损已触发\n"
                    f"{pnl_emoji} 亏损: {pnl_percent:.2f}% ({pnl:,.2f}元)\n"
                    f"💰 卖出价格: {price:,.3f}元"
                )
            else:
                return (
                    f"{display_symbol}\n"
                    f"🛡️ 止损已触发\n"
                    f"{pnl_emoji} 盈亏: {pnl_sign}{pnl:,.2f}元 ({pnl_sign}{pnl_percent:.2f}%)\n"
                    f"💰 平仓价格: {price:,.2f}"
                )
        
        elif notification_type == "close_position":
            pnl = details.get("pnl", 0)
            volume = details.get("volume", 0)
            # 中国市场：红涨绿跌，盈利用🔴，亏损用🟢
            pnl_emoji = "�" if pnl >= 0 else "�"
            pnl_sign = "+" if pnl >= 0 else ""
            if is_stock:
                return (
                    f"{display_symbol}\n"
                    f"✅ 卖出成交\n"
                    f"📦 卖出数量: {volume:,}{unit}\n"
                    f"{pnl_emoji} 实现收益: {pnl_sign}{pnl:,.2f}元"
                )
            else:
                return (
                    f"{display_symbol}\n"
                    f"✅ 平仓成交\n"
                    f"📦 平仓数量: {volume}{unit}\n"
                    f"{pnl_emoji} 实现盈亏: {pnl_sign}{pnl:,.2f}元"
                )
        
        elif notification_type == "open_position":
            direction = details.get("direction", "买入")
            volume = details.get("volume", 0)
            price = details.get("price", 0)
            # 根据方向选择图标 - 中国市场红涨绿跌
            # 买入/做多用🔴（红色），卖出/做空用🟢（绿色）
            if is_stock:
                direction_icon = "�" if "买" in direction else "�"
                action = "买入" if "买" in direction else "卖出"
                return (
                    f"{display_symbol}\n"
                    f"{direction_icon} {action}成交\n"
                    f"📦 {action}数量: {volume:,}{unit}\n"
                    f"💰 成交价格: {price:,.3f}元"
                )
            else:
                direction_icon = "�" if "多" in direction or "买" in direction else "�"
                return (
                    f"{display_symbol}\n"
                    f"{direction_icon} {direction}开仓\n"
                    f"📦 开仓数量: {volume}{unit}\n"
                    f"💰 成交价格: {price:,.2f}"
                )
        
        elif notification_type == "price_alert":
            current_price = details.get("current_price", 0)
            target_price = details.get("target_price", 0)
            change_percent = details.get("change_percent", 0)
            alert_type = details.get("alert_type", "突破")
            if is_stock:
                return (
                    f"{display_symbol}\n"
                    f"📈 价格{alert_type}预警\n"
                    f"🎯 目标价格: {target_price:,.3f}元\n"
                    f"💰 当前价格: {current_price:,.3f}元\n"
                    f"📊 涨跌幅: {change_percent:+.2f}%"
                )
            else:
                return (
                    f"{display_symbol}\n"
                    f"📈 价格{alert_type}预警\n"
                    f"🎯 目标价格: {target_price:,.2f}\n"
                    f"💰 当前价格: {current_price:,.2f}\n"
                    f"📊 涨跌幅: {change_percent:+.2f}%"
                )
        
        else:
            # 默认格式
            message = details.get("message", "您有新的消息")
            return f"{symbol}\n{message}"
    
    @classmethod
    def format_take_profit(cls, symbol: str, pnl: float, pnl_percent: float, price: float, url: str = "/positions") -> Dict[str, Any]:
        """格式化止盈通知"""
        return cls.format_notification(
            "take_profit",
            symbol,
            {"pnl": pnl, "pnl_percent": pnl_percent, "price": price},
            url
        )
    
    @classmethod
    def format_stop_loss(cls, symbol: str, pnl: float, pnl_percent: float, price: float, url: str = "/positions") -> Dict[str, Any]:
        """格式化止损通知"""
        return cls.format_notification(
            "stop_loss",
            symbol,
            {"pnl": pnl, "pnl_percent": pnl_percent, "price": price},
            url
        )
    
    @classmethod
    def format_close_position(cls, symbol: str, pnl: float, volume: float, url: str = "/positions") -> Dict[str, Any]:
        """格式化平仓通知"""
        return cls.format_notification(
            "close_position",
            symbol,
            {"pnl": pnl, "volume": volume},
            url
        )
    
    @classmethod
    def format_open_position(cls, symbol: str, direction: str, volume: float, price: float, url: str = "/positions") -> Dict[str, Any]:
        """格式化开仓通知"""
        return cls.format_notification(
            "open_position",
            symbol,
            {"direction": direction, "volume": volume, "price": price},
            url
        )
    
    @classmethod
    def format_price_alert(cls, symbol: str, current_price: float, target_price: float, change_percent: float, url: str = "/") -> Dict[str, Any]:
        """格式化价格预警通知"""
        return cls.format_notification(
            "price_alert",
            symbol,
            {"current_price": current_price, "target_price": target_price, "change_percent": change_percent},
            url
        )
