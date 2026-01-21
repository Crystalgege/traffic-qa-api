import os
from pathlib import Path
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


class Config:
    """配置类"""

    # ==================== 项目路径 ====================
    BASE_DIR = Path(__file__).parent.parent
    DATA_DIR = BASE_DIR / "data"
    RAW_DATA_DIR = DATA_DIR / "raw"
    PROCESSED_DATA_DIR = DATA_DIR / "processed"
    MODELS_DIR = BASE_DIR / "models"
    LOGS_DIR = BASE_DIR / "logs"

    # ==================== Milvus 配置 ====================
    MILVUS_HOST = os.getenv("MILVUS_HOST", "localhost")
    MILVUS_PORT = os.getenv("MILVUS_PORT", "19530")
    MILVUS_COLLECTION_NAME = os.getenv("MILVUS_COLLECTION", "traffic_knowledge")

    # ==================== Embedding 配置 ====================
    EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"
    EMBEDDING_DIM = 512
    # CPU 模式下，BATCH_SIZE 不宜过大，建议 16-32
    BATCH_SIZE = int(os.getenv("BATCH_SIZE", "32"))

    # 新增：显式设置推理线程数（对应你的 CPU 核心数）
    CPU_THREADS = int(os.getenv("CPU_THREADS", "8"))

    # ==================== 文本处理配置 ====================
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))  # 从 500 调整到 1000
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))  # 重叠部分同步增加
    MIN_CHUNK_SIZE = int(os.getenv("MIN_CHUNK_SIZE", "100"))  # 保持不变

    # ==================== LoRA 配置 ====================
    BASE_MODEL_NAME = os.getenv("BASE_MODEL", "Qwen/Qwen2-7B-Instruct")
    LORA_MODEL_PATH = MODELS_DIR / "traffic-qa-lora"
    LORA_RANK = int(os.getenv("LORA_RANK", "8"))
    LORA_ALPHA = int(os.getenv("LORA_ALPHA", "32"))

    # ==================== API 配置 ====================
    API_HOST = os.getenv("API_HOST", "0.0.0.0")
    API_PORT = int(os.getenv("API_PORT", "8000"))

    @classmethod
    def ensure_dirs(cls):
        """确保所有必要的目录存在"""
        dirs = [
            cls.DATA_DIR,
            cls.RAW_DATA_DIR,
            cls.PROCESSED_DATA_DIR,
            cls.MODELS_DIR,
            cls.LOGS_DIR
        ]
        for dir_path in dirs:
            dir_path.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_milvus_uri(cls):
        """获取 Milvus 连接 URI"""
        return f"{cls.MILVUS_HOST}:{cls.MILVUS_PORT}"

    @classmethod
    def display(cls):
        """显示当前配置"""
        print("=" * 60)
        print("当前配置:")
        print("=" * 60)
        print(f"Milvus: {cls.get_milvus_uri()}")
        print(f"Embedding模型: {cls.EMBEDDING_MODEL}")
        print(f"数据目录: {cls.RAW_DATA_DIR}")
        print(f"模型目录: {cls.MODELS_DIR}")
        print("=" * 60)


# 创建全局配置实例
config = Config()