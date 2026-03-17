#!/usr/bin/env python3
"""
数据恢复脚本
"""
import os
import shutil
import zipfile
import argparse
from datetime import datetime

# 项目根目录
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
# 备份目录
BACKUP_DIR = os.path.join(PROJECT_ROOT, "backups")
# 数据库文件
DB_FILE = os.path.join(PROJECT_ROOT, "txquant.db")

# 确保备份目录存在
os.makedirs(BACKUP_DIR, exist_ok=True)

def list_backups():
    """列出所有备份文件"""
    backups = []
    for file in os.listdir(BACKUP_DIR):
        if file.endswith('.db') or file.endswith('.zip'):
            file_path = os.path.join(BACKUP_DIR, file)
            mtime = os.path.getmtime(file_path)
            backups.append((file, mtime))
    
    # 按修改时间排序，最新的在前
    backups.sort(key=lambda x: x[1], reverse=True)
    
    print("可用的备份文件:")
    for i, (file, mtime) in enumerate(backups):
        date_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
        print(f"{i+1}. {file} - {date_str}")
    
    return [b[0] for b in backups]

def restore_database(backup_file):
    """恢复数据库"""
    backup_path = os.path.join(BACKUP_DIR, backup_file)
    
    if not os.path.exists(backup_path):
        print(f"备份文件不存在: {backup_file}")
        return False
    
    # 备份当前数据库
    if os.path.exists(DB_FILE):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        current_backup = os.path.join(BACKUP_DIR, f"current_db_{timestamp}.db")
        shutil.copy2(DB_FILE, current_backup)
        print(f"当前数据库已备份到: {current_backup}")
    
    try:
        # 恢复数据库
        shutil.copy2(backup_path, DB_FILE)
        print(f"数据库恢复成功: {backup_file}")
        return True
    except Exception as e:
        print(f"数据库恢复失败: {e}")
        return False

def restore_files(backup_file):
    """恢复文件"""
    backup_path = os.path.join(BACKUP_DIR, backup_file)
    
    if not os.path.exists(backup_path):
        print(f"备份文件不存在: {backup_file}")
        return False
    
    try:
        with zipfile.ZipFile(backup_path, 'r') as zipf:
            # 解压到项目根目录
            zipf.extractall(PROJECT_ROOT)
        print(f"文件恢复成功: {backup_file}")
        return True
    except Exception as e:
        print(f"文件恢复失败: {e}")
        return False

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="数据恢复脚本")
    parser.add_argument("--list", action="store_true", help="列出所有备份文件")
    parser.add_argument("--db", type=str, help="恢复数据库的备份文件")
    parser.add_argument("--files", type=str, help="恢复文件的备份文件")
    args = parser.parse_args()
    
    if args.list:
        list_backups()
    elif args.db:
        restore_database(args.db)
    elif args.files:
        restore_files(args.files)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
