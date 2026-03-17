#!/usr/bin/env python3
"""
数据备份脚本
"""
import os
import time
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
# 重要文件和目录
IMPORTANT_FILES = [
    os.path.join(PROJECT_ROOT, "app", "config.py"),
    os.path.join(PROJECT_ROOT, "alembic.ini"),
    os.path.join(PROJECT_ROOT, "logs"),
    os.path.join(PROJECT_ROOT, "uploads")
]

# 确保备份目录存在
os.makedirs(BACKUP_DIR, exist_ok=True)

def backup_database():
    """备份数据库"""
    if not os.path.exists(DB_FILE):
        print(f"数据库文件不存在: {DB_FILE}")
        return None
    
    # 备份文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = os.path.join(BACKUP_DIR, f"db_backup_{timestamp}.db")
    
    try:
        # 复制数据库文件
        shutil.copy2(DB_FILE, backup_file)
        print(f"数据库备份成功: {backup_file}")
        return backup_file
    except Exception as e:
        print(f"数据库备份失败: {e}")
        return None

def backup_files():
    """备份重要文件"""
    # 备份文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = os.path.join(BACKUP_DIR, f"files_backup_{timestamp}.zip")
    
    try:
        with zipfile.ZipFile(backup_file, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for item in IMPORTANT_FILES:
                if os.path.exists(item):
                    if os.path.isdir(item):
                        # 递归添加目录
                        for root, dirs, files in os.walk(item):
                            for file in files:
                                file_path = os.path.join(root, file)
                                arcname = os.path.relpath(file_path, PROJECT_ROOT)
                                zipf.write(file_path, arcname)
                    else:
                        # 添加文件
                        arcname = os.path.relpath(item, PROJECT_ROOT)
                        zipf.write(item, arcname)
        print(f"文件备份成功: {backup_file}")
        return backup_file
    except Exception as e:
        print(f"文件备份失败: {e}")
        return None

def clean_old_backups(days=7):
    """清理旧备份文件"""
    cutoff_time = time.time() - (days * 24 * 60 * 60)
    
    for file in os.listdir(BACKUP_DIR):
        file_path = os.path.join(BACKUP_DIR, file)
        if os.path.isfile(file_path):
            if os.path.getmtime(file_path) < cutoff_time:
                try:
                    os.remove(file_path)
                    print(f"删除旧备份: {file}")
                except Exception as e:
                    print(f"删除旧备份失败: {e}")

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="数据备份脚本")
    parser.add_argument("--clean", action="store_true", help="清理旧备份")
    parser.add_argument("--days", type=int, default=7, help="保留备份的天数")
    args = parser.parse_args()
    
    # 备份数据库
    backup_database()
    # 备份文件
    backup_files()
    # 清理旧备份
    if args.clean:
        clean_old_backups(args.days)

if __name__ == "__main__":
    main()
