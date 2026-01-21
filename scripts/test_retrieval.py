# -*- coding: utf-8 -*-
"""
知识库检索测试脚本（修复版）

运行: python scripts/test_retrieval.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.config import config  # ✅ 使用配置文件
from sentence_transformers import SentenceTransformer
from pymilvus import connections, Collection


def test_retrieval():
    print("=" * 60)
    print("测试知识库检索")
    print("=" * 60)

    # 1. 加载模型（✅ 使用配置中的模型）
    print("\n1. 加载 Embedding 模型...")
    print(f"   模型: {config.EMBEDDING_MODEL}")
    print(f"   维度: {config.EMBEDDING_DIM}")

    model = SentenceTransformer(config.EMBEDDING_MODEL)  # ✅ 修复点

    # 2. 连接 Milvus
    print("\n2. 连接 Milvus...")
    connections.connect(
        host=config.MILVUS_HOST,
        port=config.MILVUS_PORT
    )
    collection = Collection(config.MILVUS_COLLECTION_NAME)
    collection.load()

    # ✅ 验证集合信息
    print(f"   集合名称: {collection.name}")
    print(f"   文档数量: {collection.num_entities}")

    # 3. 测试查询
    test_questions = [
        "什么是闯红灯?",
        "高速公路限速多少?",
        "酒驾的处罚是什么?",
        "如何安全变道?",
        "驾照过期怎么办?"
    ]

    print("\n3. 开始测试检索...\n")

    for question in test_questions:
        print(f"❓ 问题: {question}")

        # 生成查询向量（✅ 使用正确的指令前缀）
        query_embedding = model.encode(
            f"为这个句子生成表示以用于检索相关文章:{question}",
            normalize_embeddings=True
        ).tolist()

        # 搜索
        search_params = {"metric_type": "COSINE", "params": {"ef": 100}}
        results = collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=3,  # ✅ 增加到 3 个结果
            output_fields=["text", "title", "category", "authority_level"]  # ✅ 增加权威级别
        )

        # 显示结果
        for idx, hits in enumerate(results):
            if not hits:  # ✅ 检查是否有结果
                print("   ⚠️  未找到相关结果")
                continue

            for rank, hit in enumerate(hits, 1):
                print(f"\n  📄 结果 {rank} (相似度: {hit.score:.3f})")
                print(f"     标题: {hit.entity.get('title')}")
                print(f"     分类: {hit.entity.get('category')}")
                print(f"     权威: {'⭐' * hit.entity.get('authority_level', 0)}")
                print(f"     内容: {hit.entity.get('text')[:150]}...")  # ✅ 增加显示长度

        print("\n" + "-" * 60)

    connections.disconnect("default")
    print("\n✅ 测试完成!")

    # ✅ 新增：显示统计信息
    print("\n✅ 测试完成!")
    print("\n📊 统计信息:")
    print(f"   - 测试问题数: {len(test_questions)}")

    try:
        # 确保在连接未断开时获取数量
        count = collection.num_entities
        print(f"   - 知识库文档数: {count}")
    except Exception:
        print("   - 知识库文档数: (获取失败，连接已断开)")


if __name__ == "__main__":
    test_retrieval()