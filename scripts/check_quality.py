# -*- coding: utf-8 -*-
"""
检查知识库质量

运行: python scripts/check_quality.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import json
from config.config import config
from pymilvus import connections, Collection


def check_quality():
    print("=" * 60)
    print("知识库质量检查")
    print("=" * 60)

    # 1. 检查 JSON 文件
    json_file = config.PROCESSED_DATA_DIR / "processed_documents.json"

    if not json_file.exists():
        print("❌ JSON 文件不存在")
        return

    with open(json_file, 'r', encoding='utf-8') as f:
        documents = json.load(f)

    print(f"\n📄 JSON 文件检查:")
    print(f"   - 总文档数: {len(documents)}")

    # 统计分类
    categories = {}
    for doc in documents:
        cat = doc['category']
        categories[cat] = categories.get(cat, 0) + 1

    print(f"\n   - 分类统计:")
    for cat, count in categories.items():
        print(f"     {cat}: {count} 个")

    # 检查文本长度
    text_lengths = [len(doc['text']) for doc in documents]
    print(f"\n   - 文本长度:")
    print(f"     最短: {min(text_lengths)} 字符")
    print(f"     最长: {max(text_lengths)} 字符")
    print(f"     平均: {sum(text_lengths) // len(text_lengths)} 字符")

    # 找出包含"闯红灯"的文档
    print(f"\n   - 搜索关键词 '闯红灯':")
    red_light_docs = [doc for doc in documents if '闯红灯' in doc['text']]
    print(f"     找到 {len(red_light_docs)} 个相关文档")

    if red_light_docs:
        print(f"\n     示例文档:")
        for i, doc in enumerate(red_light_docs[:3], 1):
            print(f"       {i}. {doc['title']}")
            print(f"          内容: {doc['text'][:100]}...")

    # 2. 检查 Milvus
    print(f"\n📊 Milvus 检查:")
    connections.connect(host=config.MILVUS_HOST, port=config.MILVUS_PORT)
    collection = Collection(config.MILVUS_COLLECTION_NAME)
    collection.load()

    print(f"   - 集合名称: {collection.name}")
    print(f"   - 向量维度: {config.EMBEDDING_DIM}")
    print(f"   - 文档数量: {collection.num_entities}")

    # 3. 抽样检查
    print(f"\n🔍 抽样检查（前 3 条）:")
    results = collection.query(
        expr="id >= 0",
        output_fields=["doc_id", "title", "category", "text"],
        limit=3
    )

    for i, result in enumerate(results, 1):
        print(f"\n   {i}. {result['title']}")
        print(f"      分类: {result['category']}")
        print(f"      内容: {result['text'][:100]}...")

    connections.disconnect("default")
    print("\n✅ 检查完成!")


if __name__ == "__main__":
    check_quality()