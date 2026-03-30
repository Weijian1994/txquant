"""
回测结果分析工具：分析回测结果，生成详细的回测报告。
"""
import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime
from typing import Dict, List, Any

class BacktestAnalyzer:
    """回测结果分析器"""
    
    def __init__(self, data_dir: str = "data"):
        """初始化回测结果分析器
        
        Args:
            data_dir: 数据目录路径
        """
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
    
    def load_backtest_data(self, csv_file: str) -> pd.DataFrame:
        """加载回测数据
        
        Args:
            csv_file: CSV文件路径
            
        Returns:
            pd.DataFrame: 回测数据
        """
        try:
            df = pd.read_csv(csv_file)
            # 转换时间列
            if 'datetime' in df.columns:
                df['datetime'] = pd.to_datetime(df['datetime'])
            return df
        except Exception as e:
            print(f"加载回测数据失败: {e}")
            return pd.DataFrame()
    
    def calculate_additional_stats(self, df: pd.DataFrame) -> Dict[str, Any]:
        """计算额外的统计指标
        
        Args:
            df: 回测数据
            
        Returns:
            Dict[str, Any]: 统计指标
        """
        if df.empty:
            return {}
        
        # 计算累计盈亏
        df['cumulative_pnl'] = df['pnl'].cumsum()
        
        # 计算最大回撤
        max_drawdown = self._calculate_max_drawdown(df['cumulative_pnl'])
        
        # 计算夏普比率（假设无风险利率为0）
        returns = df['pnl'] / df['entry_price']
        sharpe_ratio = np.sqrt(252) * returns.mean() / returns.std() if returns.std() > 0 else 0
        
        # 计算索提诺比率
        negative_returns = returns[returns < 0]
        sortino_ratio = np.sqrt(252) * returns.mean() / negative_returns.std() if negative_returns.std() > 0 else 0
        
        # 计算卡马比率
        calmar_ratio = returns.mean() * 252 / max_drawdown if max_drawdown > 0 else 0
        
        # 计算日均收益率
        daily_returns = df.groupby(df['datetime'].dt.date)['pnl'].sum() / df['entry_price'].mean()
        avg_daily_return = daily_returns.mean()
        
        # 计算交易频率
        trade_frequency = len(df) / (df['datetime'].max() - df['datetime'].min()).days
        
        return {
            'sharpe_ratio': sharpe_ratio,
            'sortino_ratio': sortino_ratio,
            'calmar_ratio': calmar_ratio,
            'avg_daily_return': avg_daily_return,
            'trade_frequency': trade_frequency,
            'max_drawdown': max_drawdown
        }
    
    def _calculate_max_drawdown(self, cumulative_pnl: pd.Series) -> float:
        """计算最大回撤
        
        Args:
            cumulative_pnl: 累计盈亏序列
            
        Returns:
            float: 最大回撤
        """
        if cumulative_pnl.empty:
            return 0
        
        peak = cumulative_pnl.iloc[0]
        max_drawdown = 0
        
        for pnl in cumulative_pnl:
            if pnl > peak:
                peak = pnl
            drawdown = (peak - pnl) / peak if peak > 0 else 0
            if drawdown > max_drawdown:
                max_drawdown = drawdown
        
        return max_drawdown
    
    def analyze_by_market_stage(self, df: pd.DataFrame) -> Dict[str, Any]:
        """按市场阶段分析回测结果
        
        Args:
            df: 回测数据
            
        Returns:
            Dict[str, Any]: 按市场阶段分析的结果
        """
        if df.empty:
            return {}
        
        stage_analysis = {}
        for stage in df['market_stage'].unique():
            if pd.isna(stage):
                continue
            stage_df = df[df['market_stage'] == stage]
            stage_analysis[stage] = {
                'total_trades': len(stage_df),
                'win_rate': (stage_df['pnl'] > 0).mean(),
                'total_pnl': stage_df['pnl'].sum(),
                'avg_pnl': stage_df['pnl'].mean()
            }
        
        return stage_analysis
    
    def analyze_by_trade_role(self, df: pd.DataFrame) -> Dict[str, Any]:
        """按交易角色分析回测结果
        
        Args:
            df: 回测数据
            
        Returns:
            Dict[str, Any]: 按交易角色分析的结果
        """
        if df.empty:
            return {}
        
        role_analysis = {}
        for role in df['trade_role'].unique():
            if pd.isna(role):
                continue
            role_df = df[df['trade_role'] == role]
            role_analysis[role] = {
                'total_trades': len(role_df),
                'win_rate': (role_df['pnl'] > 0).mean(),
                'total_pnl': role_df['pnl'].sum(),
                'avg_pnl': role_df['pnl'].mean()
            }
        
        return role_analysis
    
    def generate_report(self, csv_file: str) -> Dict[str, Any]:
        """生成回测报告
        
        Args:
            csv_file: CSV文件路径
            
        Returns:
            Dict[str, Any]: 回测报告
        """
        # 加载回测数据
        df = self.load_backtest_data(csv_file)
        if df.empty:
            return {'status': 'failed', 'message': '回测数据为空'}
        
        # 计算基本统计指标
        total_trades = len(df)
        win_rate = (df['pnl'] > 0).mean()
        total_pnl = df['pnl'].sum()
        avg_win = df[df['pnl'] > 0]['pnl'].mean()
        avg_loss = df[df['pnl'] <= 0]['pnl'].mean()
        profit_factor = df[df['pnl'] > 0]['pnl'].sum() / abs(df[df['pnl'] <= 0]['pnl'].sum()) if abs(df[df['pnl'] <= 0]['pnl'].sum()) > 0 else float('inf')
        
        # 计算额外统计指标
        additional_stats = self.calculate_additional_stats(df)
        
        # 按市场阶段分析
        stage_analysis = self.analyze_by_market_stage(df)
        
        # 按交易角色分析
        role_analysis = self.analyze_by_trade_role(df)
        
        # 生成报告
        report = {
            'status': 'completed',
            'basic_stats': {
                'total_trades': total_trades,
                'win_rate': win_rate,
                'total_pnl': total_pnl,
                'avg_win': avg_win,
                'avg_loss': avg_loss,
                'profit_factor': profit_factor
            },
            'additional_stats': additional_stats,
            'stage_analysis': stage_analysis,
            'role_analysis': role_analysis,
            'trades': df.to_dict('records')
        }
        
        # 生成可视化图表
        self._generate_visualizations(df, os.path.dirname(csv_file))
        
        return report
    
    def _generate_visualizations(self, df: pd.DataFrame, output_dir: str):
        """生成可视化图表
        
        Args:
            df: 回测数据
            output_dir: 输出目录
        """
        # 设置中文字体
        plt.rcParams['font.sans-serif'] = ['SimHei']  # 用来正常显示中文标签
        plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号
        
        # 1. 累计盈亏曲线
        plt.figure(figsize=(12, 6))
        df['cumulative_pnl'] = df['pnl'].cumsum()
        plt.plot(df['datetime'], df['cumulative_pnl'])
        plt.title('累计盈亏曲线')
        plt.xlabel('时间')
        plt.ylabel('累计盈亏')
        plt.grid(True)
        plt.savefig(os.path.join(output_dir, 'cumulative_pnl.png'))
        plt.close()
        
        # 2. 盈亏分布
        plt.figure(figsize=(12, 6))
        sns.histplot(df['pnl'], bins=50)
        plt.title('盈亏分布')
        plt.xlabel('盈亏')
        plt.ylabel('次数')
        plt.grid(True)
        plt.savefig(os.path.join(output_dir, 'pnl_distribution.png'))
        plt.close()
        
        # 3. 按市场阶段盈亏
        if 'market_stage' in df.columns:
            plt.figure(figsize=(12, 6))
            stage_pnl = df.groupby('market_stage')['pnl'].sum()
            stage_pnl.plot(kind='bar')
            plt.title('按市场阶段盈亏')
            plt.xlabel('市场阶段')
            plt.ylabel('盈亏')
            plt.grid(True)
            plt.savefig(os.path.join(output_dir, 'stage_pnl.png'))
            plt.close()
        
        # 4. 按交易角色盈亏
        if 'trade_role' in df.columns:
            plt.figure(figsize=(12, 6))
            role_pnl = df.groupby('trade_role')['pnl'].sum()
            role_pnl.plot(kind='bar')
            plt.title('按交易角色盈亏')
            plt.xlabel('交易角色')
            plt.ylabel('盈亏')
            plt.grid(True)
            plt.savefig(os.path.join(output_dir, 'role_pnl.png'))
            plt.close()

# 单例模式
_backtest_analyzer_instance = None

def get_backtest_analyzer() -> BacktestAnalyzer:
    """获取回测结果分析器实例"""
    global _backtest_analyzer_instance
    if _backtest_analyzer_instance is None:
        _backtest_analyzer_instance = BacktestAnalyzer()
    return _backtest_analyzer_instance
