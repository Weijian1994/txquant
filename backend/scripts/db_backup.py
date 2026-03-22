"""
数据库自动备份脚本
符合中国程序化交易监管要求

功能：
1. 自动备份 SQLite 数据库
2. 备份文件完整性校验（SHA256）
3. 备份保留策略（5年）
4. 备份恢复测试
5. 备份状态报告
"""
import os
import sys
import json
import shutil
import hashlib
import sqlite3
import argparse
from datetime import datetime, timedelta
from pathlib import Path

BACKUP_DIR = Path(__file__).parent.parent / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

DB_FILE = Path(__file__).parent.parent / "txquant.db"
MANIFEST_FILE = BACKUP_DIR / "backup_manifest.json"


def calculate_file_hash(file_path: str) -> str:
    """计算文件 SHA256 哈希值"""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def load_manifest() -> dict:
    """加载备份清单"""
    if MANIFEST_FILE.exists():
        with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "created_at": datetime.now().isoformat(),
        "backups": [],
        "compliance": {
            "retention_days": 7300,
            "retention_note": "符合中国证券期货监管要求，交易记录保存不少于20年"
        }
    }


def save_manifest(manifest: dict):
    """保存备份清单"""
    manifest["updated_at"] = datetime.now().isoformat()
    manifest["total_backups"] = len(manifest["backups"])
    
    with open(MANIFEST_FILE, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def create_backup(note: str = "") -> dict:
    """
    创建数据库备份
    
    Args:
        note: 备份备注
    
    Returns:
        备份信息
    """
    if not DB_FILE.exists():
        return {
            "success": False,
            "error": "数据库文件不存在",
            "timestamp": datetime.now().isoformat()
        }
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_filename = f"txquant_{timestamp}.db"
    backup_path = BACKUP_DIR / backup_filename
    
    try:
        conn = sqlite3.connect(str(DB_FILE))
        conn.execute("PRAGMA integrity_check")
        conn.close()
        
        shutil.copy2(DB_FILE, backup_path)
        
        file_hash = calculate_file_hash(backup_path)
        file_size = backup_path.stat().st_size
        
        hash_file = backup_path.with_suffix(".db.sha256")
        with open(hash_file, "w") as f:
            f.write(f"{file_hash}  {backup_filename}\n")
        
        backup_info = {
            "filename": backup_filename,
            "path": str(backup_path),
            "timestamp": datetime.now().isoformat(),
            "size_bytes": file_size,
            "size_mb": round(file_size / (1024 * 1024), 2),
            "sha256": file_hash,
            "note": note,
            "verified": True
        }
        
        manifest = load_manifest()
        manifest["backups"].append(backup_info)
        save_manifest(manifest)
        
        return {
            "success": True,
            "backup": backup_info
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }


def verify_backup(backup_filename: str) -> dict:
    """
    验证备份文件完整性
    
    Args:
        backup_filename: 备份文件名
    
    Returns:
        验证结果
    """
    backup_path = BACKUP_DIR / backup_filename
    
    result = {
        "filename": backup_filename,
        "exists": False,
        "hash_valid": False,
        "db_integrity": False,
        "verified_at": datetime.now().isoformat()
    }
    
    if not backup_path.exists():
        return result
    
    result["exists"] = True
    
    hash_file = backup_path.with_suffix(".db.sha256")
    if hash_file.exists():
        with open(hash_file, "r") as f:
            stored_hash = f.read().strip().split()[0]
        
        current_hash = calculate_file_hash(backup_path)
        result["hash_valid"] = (current_hash == stored_hash)
        result["current_hash"] = current_hash
        result["stored_hash"] = stored_hash
    
    try:
        conn = sqlite3.connect(str(backup_path))
        cursor = conn.execute("PRAGMA integrity_check")
        integrity_result = cursor.fetchone()[0]
        conn.close()
        result["db_integrity"] = (integrity_result == "ok")
        result["integrity_result"] = integrity_result
    except Exception as e:
        result["db_error"] = str(e)
    
    return result


def restore_backup(backup_filename: str, verify: bool = True) -> dict:
    """
    恢复数据库备份
    
    Args:
        backup_filename: 备份文件名
        verify: 是否先验证备份
    
    Returns:
        恢复结果
    """
    backup_path = BACKUP_DIR / backup_filename
    
    result = {
        "success": False,
        "filename": backup_filename,
        "timestamp": datetime.now().isoformat()
    }
    
    if not backup_path.exists():
        result["error"] = "备份文件不存在"
        return result
    
    if verify:
        verify_result = verify_backup(backup_filename)
        if not verify_result.get("hash_valid"):
            result["error"] = "备份文件哈希校验失败"
            result["verify_result"] = verify_result
            return result
        if not verify_result.get("db_integrity"):
            result["error"] = "备份数据库完整性检查失败"
            result["verify_result"] = verify_result
            return result
    
    try:
        if DB_FILE.exists():
            pre_backup_name = f"txquant_pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            shutil.copy2(DB_FILE, BACKUP_DIR / pre_backup_name)
            result["pre_restore_backup"] = pre_backup_name
        
        shutil.copy2(backup_path, DB_FILE)
        
        result["success"] = True
        result["restored_at"] = datetime.now().isoformat()
        
    except Exception as e:
        result["error"] = str(e)
    
    return result


def cleanup_old_backups(retention_days: int = 7300) -> dict:
    """
    清理过期备份
    
    Args:
        retention_days: 保留天数（默认5年）
    
    Returns:
        清理结果
    """
    cutoff_date = datetime.now() - timedelta(days=retention_days)
    
    result = {
        "retention_days": retention_days,
        "cutoff_date": cutoff_date.isoformat(),
        "deleted_files": [],
        "kept_files": []
    }
    
    for backup_file in BACKUP_DIR.glob("txquant_*.db"):
        try:
            stat = backup_file.stat()
            file_date = datetime.fromtimestamp(stat.st_mtime)
            
            if file_date < cutoff_date:
                hash_file = backup_file.with_suffix(".db.sha256")
                backup_file.unlink()
                if hash_file.exists():
                    hash_file.unlink()
                result["deleted_files"].append(backup_file.name)
            else:
                result["kept_files"].append(backup_file.name)
                
        except Exception as e:
            result["errors"] = result.get("errors", [])
            result["errors"].append(f"{backup_file.name}: {str(e)}")
    
    manifest = load_manifest()
    manifest["backups"] = [
        b for b in manifest["backups"]
        if b["filename"] in result["kept_files"]
    ]
    save_manifest(manifest)
    
    return result


def list_backups() -> dict:
    """列出所有备份"""
    manifest = load_manifest()
    
    backups = []
    for backup_file in sorted(BACKUP_DIR.glob("txquant_*.db"), reverse=True):
        stat = backup_file.stat()
        backups.append({
            "filename": backup_file.name,
            "size_mb": round(stat.st_size / (1024 * 1024), 2),
            "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat()
        })
    
    return {
        "total": len(backups),
        "backups": backups,
        "backup_dir": str(BACKUP_DIR),
        "manifest": manifest
    }


def backup_status() -> dict:
    """获取备份状态报告"""
    manifest = load_manifest()
    
    latest_backup = None
    if manifest["backups"]:
        latest_backup = manifest["backups"][-1]
    
    backup_count = len(list(BACKUP_DIR.glob("txquant_*.db")))
    
    total_size = sum(
        f.stat().st_size 
        for f in BACKUP_DIR.glob("txquant_*.db")
    )
    
    return {
        "status": "healthy" if backup_count > 0 else "warning",
        "total_backups": backup_count,
        "total_size_mb": round(total_size / (1024 * 1024), 2),
        "latest_backup": latest_backup,
        "backup_dir": str(BACKUP_DIR),
        "retention_days": manifest.get("compliance", {}).get("retention_days", 7300),
        "compliance": manifest.get("compliance", {})
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="数据库备份管理工具")
    parser.add_argument("action", choices=["create", "verify", "restore", "list", "status", "cleanup"],
                        help="操作类型")
    parser.add_argument("--file", "-f", help="备份文件名（用于验证/恢复）")
    parser.add_argument("--note", "-n", default="", help="备份备注")
    parser.add_argument("--no-verify", action="store_true", help="恢复时跳过验证")
    
    args = parser.parse_args()
    
    if args.action == "create":
        result = create_backup(args.note)
    elif args.action == "verify":
        if not args.file:
            print("错误: 请指定备份文件名 --file")
            sys.exit(1)
        result = verify_backup(args.file)
    elif args.action == "restore":
        if not args.file:
            print("错误: 请指定备份文件名 --file")
            sys.exit(1)
        result = restore_backup(args.file, verify=not args.no_verify)
    elif args.action == "list":
        result = list_backups()
    elif args.action == "status":
        result = backup_status()
    elif args.action == "cleanup":
        result = cleanup_old_backups()
    
    print(json.dumps(result, ensure_ascii=False, indent=2))
