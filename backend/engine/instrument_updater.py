"""
品种特性数据更新管理器
支持手动更新和半自动更新
"""
import logging
import csv
from typing import Dict, List, Optional
from datetime import datetime
from sqlalchemy.orm import Session
from app.models.instrument import Instrument

logger = logging.getLogger(__name__)


class InstrumentUpdater:
    """品种特性数据更新管理器"""
    
    def __init__(self, db: Session):
        """初始化更新管理器
        
        Args:
            db: 数据库会话
        """
        self.db = db
    
    def update_single_instrument(self, symbol: str, **kwargs) -> bool:
        """更新单个品种数据
        
        Args:
            symbol: 品种代码
            **kwargs: 要更新的字段
            
        Returns:
            是否更新成功
        """
        instrument = self.db.query(Instrument).filter(
            Instrument.symbol == symbol,
            Instrument.is_active == True
        ).first()
        
        if not instrument:
            logger.warning(f"品种不存在: {symbol}")
            return False
        
        # 更新字段
        for key, value in kwargs.items():
            if hasattr(instrument, key):
                setattr(instrument, key, value)
                logger.info(f"更新品种 {symbol} 的 {key}: {value}")
        
        instrument.updated_at = datetime.now()
        self.db.commit()
        logger.info(f"品种 {symbol} 更新成功")
        return True
    
    def update_multiple_instruments(self, updates: List[Dict]) -> Dict:
        """批量更新品种数据
        
        Args:
            updates: 更新列表，每个元素包含symbol和要更新的字段
            
        Returns:
            更新结果统计
        """
        results = {
            'total': len(updates),
            'success': 0,
            'failed': 0,
            'details': []
        }
        
        for update in updates:
            symbol = update.get('symbol')
            if not symbol:
                continue
            
            try:
                success = self.update_single_instrument(symbol, **{k: v for k, v in update.items() if k != 'symbol'})
                if success:
                    results['success'] += 1
                    results['details'].append({'symbol': symbol, 'status': 'success'})
                else:
                    results['failed'] += 1
                    results['details'].append({'symbol': symbol, 'status': 'not_found'})
            except Exception as e:
                logger.error(f"更新品种 {symbol} 失败: {e}")
                results['failed'] += 1
                results['details'].append({'symbol': symbol, 'status': 'error', 'error': str(e)})
        
        return results
    
    def import_from_csv(self, file_path: str) -> Dict:
        """从CSV文件导入品种数据
        
        CSV格式：
        symbol, name, exchange, multiplier, price_tick, margin_rate, limit_up_down, ...
        
        Args:
            file_path: CSV文件路径
            
        Returns:
            导入结果统计
        """
        results = {
            'total': 0,
            'created': 0,
            'updated': 0,
            'failed': 0,
            'details': []
        }
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                for row in reader:
                    results['total'] += 1
                    symbol = row.get('symbol', '').strip()
                    
                    if not symbol:
                        continue
                    
                    try:
                        # 检查品种是否存在
                        existing = self.db.query(Instrument).filter(
                            Instrument.symbol == symbol
                        ).first()
                        
                        if existing:
                            # 更新现有品种
                            for key, value in row.items():
                                if key in ['symbol', 'name', 'exchange', 'category', 'volatility_level']:
                                    setattr(existing, key, value)
                                elif key in ['multiplier', 'price_tick', 'margin_rate', 'limit_up_down',
                                            'open_fee_rate', 'close_fee_rate', 'close_today_fee_rate', 'min_fee']:
                                    if value:
                                        setattr(existing, key, float(value))
                                elif key in ['has_night_session', 'is_deliverable', 'is_active']:
                                    setattr(existing, key, value.lower() in ['true', '1', 'yes'])
                            
                            existing.updated_at = datetime.now()
                            results['updated'] += 1
                            results['details'].append({'symbol': symbol, 'status': 'updated'})
                            logger.info(f"更新品种: {symbol}")
                        else:
                            # 创建新品种
                            instrument = Instrument(
                                symbol=symbol,
                                name=row.get('name', ''),
                                exchange=row.get('exchange', ''),
                                category=row.get('category', 'commodity'),
                                volatility_level=row.get('volatility_level', 'medium')
                            )
                            
                            # 设置数值字段
                            for key in ['multiplier', 'price_tick', 'margin_rate', 'limit_up_down',
                                      'open_fee_rate', 'close_fee_rate', 'close_today_fee_rate', 'min_fee']:
                                if key in row and row[key]:
                                    setattr(instrument, key, float(row[key]))
                            
                            # 设置布尔字段
                            for key in ['has_night_session', 'is_deliverable', 'is_active']:
                                if key in row:
                                    setattr(instrument, key, row[key].lower() in ['true', '1', 'yes'])
                            
                            # 设置时间字段
                            for key in ['day_session_start', 'day_session_end', 'night_session_start', 'night_session_end', 'delivery_month']:
                                if key in row:
                                    setattr(instrument, key, row[key])
                            
                            self.db.add(instrument)
                            results['created'] += 1
                            results['details'].append({'symbol': symbol, 'status': 'created'})
                            logger.info(f"创建品种: {symbol}")
                    
                    except Exception as e:
                        logger.error(f"处理品种 {symbol} 失败: {e}")
                        results['failed'] += 1
                        results['details'].append({'symbol': symbol, 'status': 'error', 'error': str(e)})
                
                self.db.commit()
                logger.info(f"CSV导入完成: 总计 {results['total']}, 创建 {results['created']}, 更新 {results['updated']}, 失败 {results['failed']}")
        
        except FileNotFoundError:
            logger.error(f"文件不存在: {file_path}")
            results['error'] = 'File not found'
        except Exception as e:
            logger.error(f"CSV导入失败: {e}")
            results['error'] = str(e)
            self.db.rollback()
        
        return results
    
    def export_to_csv(self, file_path: str, symbols: Optional[List[str]] = None) -> bool:
        """导出品种数据到CSV文件
        
        Args:
            file_path: CSV文件路径
            symbols: 要导出的品种代码列表，None表示导出所有
            
        Returns:
            是否导出成功
        """
        try:
            query = self.db.query(Instrument).filter(Instrument.is_active == True)
            
            if symbols:
                query = query.filter(Instrument.symbol.in_(symbols))
            
            instruments = query.all()
            
            if not instruments:
                logger.warning("没有可导出的品种数据")
                return False
            
            # 获取所有字段
            field_names = [column.name for column in Instrument.__table__.columns]
            # 排除不需要的字段
            exclude_fields = ['id', 'created_at', 'updated_at']
            field_names = [f for f in field_names if f not in exclude_fields]
            
            with open(file_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=field_names)
                writer.writeheader()
                
                for instrument in instruments:
                    row = {}
                    for field in field_names:
                        value = getattr(instrument, field)
                        if isinstance(value, bool):
                            row[field] = str(value).lower()
                        elif value is not None:
                            row[field] = str(value)
                        else:
                            row[field] = ''
                    writer.writerow(row)
            
            logger.info(f"导出 {len(instruments)} 个品种到 {file_path}")
            return True
        
        except Exception as e:
            logger.error(f"导出CSV失败: {e}")
            return False
    
    def get_update_history(self, limit: int = 50) -> List[Dict]:
        """获取最近的更新历史
        
        注意：当前版本通过updated_at字段获取更新记录
        未来可以添加专门的历史记录表
        
        Args:
            limit: 最多返回多少条记录
            
        Returns:
            更新历史列表
        """
        instruments = self.db.query(Instrument).filter(
            Instrument.updated_at.isnot(None)
        ).order_by(Instrument.updated_at.desc()).limit(limit).all()
        
        return [
            {
                'symbol': inst.symbol,
                'name': inst.name,
                'updated_at': inst.updated_at.isoformat() if inst.updated_at else None,
                'margin_rate': inst.margin_rate,
                'limit_up_down': inst.limit_up_down
            }
            for inst in instruments
        ]
