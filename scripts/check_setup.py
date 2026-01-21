import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.config import config
import subprocess


def check_docker():
    """检查 Docker"""
    try:
        result = subprocess.run(['docker', '--version'],
                                capture_output=True, text=True)
        print(f"✅ Docker: {result.stdout.strip()}")
        return True
    except:
        print("❌ Docker 未安装或未运行")
        return False


def check_milvus():
    """检查 Milvus"""
    try:
        from pymilvus import connections
        connections.connect(host=config.MILVUS_HOST, port=config.MILVUS_PORT)
        print(f"✅ Milvus 运行正常: {config.get_milvus_uri()}")
        connections.disconnect("default")
        return True
    except Exception as e:
        print(f"❌ Milvus 连接失败: {e}")
        return False


def check_directories():
    """检查目录结构"""
    all_exist = True
    for name, path in [
        ("原始数据", config.RAW_DATA_DIR),
        ("处理数据", config.PROCESSED_DATA_DIR),
        ("模型目录", config.MODELS_DIR),
        ("日志目录", config.LOGS_DIR)
    ]:
        if path.exists():
            print(f"✅ {name}: {path}")
        else:
            print(f"⚠️  {name} 不存在: {path}")
            all_exist = False
    return all_exist


def check_packages():
    """检查 Python 包"""
    required = [
        'pymilvus',
        'sentence_transformers',
        'transformers',
        'fastapi',
        'jieba',
        'PyPDF2',
        'python-docx'
    ]

    all_installed = True
    for package in required:
        try:
            __import__(package)
            print(f"✅ {package}")
        except ImportError:
            print(f"❌ {package} 未安装")
            all_installed = False

    return all_installed


def main():
    print("=" * 60)
    print("环境配置检查")
    print("=" * 60)

    print("\n📦 Python 包:")
    packages_ok = check_packages()

    print("\n📁 目录结构:")
    dirs_ok = check_directories()

    print("\n🐳 Docker:")
    docker_ok = check_docker()

    print("\n🗄️  Milvus:")
    milvus_ok = check_milvus()

    print("\n" + "=" * 60)
    if all([packages_ok, dirs_ok, docker_ok, milvus_ok]):
        print("✅ 所有检查通过！可以开始使用了")
    else:
        print("⚠️  部分检查失败，请根据上述提示修复")
    print("=" * 60)


if __name__ == "__main__":
    main()