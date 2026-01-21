# -*- coding: utf-8 -*-
"""
生成 LoRA 微调训练数据（自然对话版）

核心优化：
1. ✅ 真实场景化问题（模拟用户真实提问）
2. ✅ 专业但通俗的回答（科普风格）
3. ✅ 多轮对话支持
4. ✅ 使用腾讯混元生成高质量数据

运行: python scripts/generate_training_data.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import os
import json
import random
import re
from typing import List, Dict
from tqdm import tqdm
from config.config import config

# ==================== 真实场景问题模板库 ====================
QUESTION_TEMPLATES = {
    # 新手司机场景
    'novice_driver': [
        "我刚拿驾照，想问一下{topic}是什么意思？",
        "新手上路，{topic}这个不太懂，能解释一下吗？",
        "请问{topic}具体指的是什么？我是新手司机",
        "刚考完驾照，教练说的{topic}我有点记不清了",
    ],

    # 日常出行场景
    'daily_commute': [
        "我每天上下班开车，想了解一下{topic}",
        "平时开车遇到{topic}的情况应该怎么办？",
        "关于{topic}，我有点搞不清楚规定",
        "经常在路上看到{topic}，这个到底是怎么回事？",
    ],

    # 违章处罚场景
    'violation': [
        "我收到了{topic}的罚单，这个是什么意思？",
        "不小心{topic}了，会被怎么处罚？",
        "听说{topic}很严重，具体是怎么规定的？",
        "{topic}属于违章吗？罚款多少？",
    ],

    # 法规咨询场景
    'regulation': [
        "关于{topic}，法律是怎么规定的？",
        "我想了解一下{topic}的相关规定",
        "法规上对{topic}是怎么说的？",
        "{topic}在交通法里有明确规定吗？",
    ],

    # 安全知识场景
    'safety': [
        "为了安全，{topic}应该注意什么？",
        "{topic}的时候怎样开车更安全？",
        "听说{topic}很危险，有什么安全建议吗？",
        "关于{topic}，有什么安全提示？",
    ],

    # 实用技巧场景
    'practical': [
        "{topic}有什么实用技巧吗？",
        "遇到{topic}的情况，老司机都是怎么处理的？",
        "能分享一下{topic}的经验吗？",
        "{topic}这块我不太熟练，有什么建议？",
    ],
}



def clean_llm_json(content: str) -> str:
    """
    专门清洗 LLM 返回的 JSON 字符串，处理控制字符和多余文本
    """
    # 1. 提取 JSON 块：匹配最外层的 { ... }
    match = re.search(r'(\{.*\})', content, re.DOTALL)
    if match:
        content = match.group(1)

    # 2. 处理非法控制字符（最关键的一步）
    # 替换掉 JSON 字符串值中未转义的换行符和特殊控制字符
    content = content.replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')

    # 3. 修复因上一步替换可能导致的双重转义问题（比如原本合法的 \" 被换成了 \\" ）
    # 这是一个比较精细的正则，确保 JSON 结构不被破坏
    content = re.sub(r'\\n(?=(?:[^"]*"[^"]*")*[^"]*$)', ' ', content)

    return content

# ==================== 提取关键主题 ====================
def extract_topics_from_text(text: str, keywords: List[str]) -> List[str]:
    """
    从文本中智能提取可以作为提问主题的关键词

    优先级：
    1. 文档关键词
    2. 提取的交通术语
    3. 法规条款标题
    """
    topics = []

    # 策略1：使用文档关键词
    if keywords:
        topics.extend(keywords[:5])  # 取前5个关键词

    # 策略2：提取常见交通术语
    traffic_terms = [
        '闯红灯', '超速', '酒驾', '疲劳驾驶', '变道', '掉头',
        '停车', '限速', '驾驶证', '行驶证', '保险', '年检',
        '高速公路', '城市道路', '人行横道', '非机动车道',
        '交通标志', '交通标线', '交通信号灯', '让行',
    ]

    for term in traffic_terms:
        if term in text:
            topics.append(term)

    # 策略3：提取章节标题或条款主题
    chapter_matches = re.findall(r'第[一二三四五六七八九十\d]+章\s+(.{2,10})', text)
    if chapter_matches:
        topics.extend(chapter_matches[:3])

    # 去重并限制数量
    unique_topics = list(dict.fromkeys(topics))[:10]
    return unique_topics


# ==================== 生成自然对话式问题 ====================
def generate_natural_question(topic: str, context: str) -> str:
    """
    根据主题和上下文生成自然的问题
    """
    # 判断场景类型
    if any(word in context for word in ['罚款', '扣分', '处罚', '违法']):
        category = 'violation'
    elif any(word in context for word in ['安全', '危险', '事故', '注意']):
        category = 'safety'
    elif any(word in context for word in ['第', '条', '规定', '法律']):
        category = 'regulation'
    elif any(word in context for word in ['技巧', '方法', '如何', '怎样']):
        category = 'practical'
    elif any(word in context for word in ['驾照', '新手', '初学']):
        category = 'novice_driver'
    else:
        category = 'daily_commute'

    # 随机选择模板
    template = random.choice(QUESTION_TEMPLATES[category])
    question = template.format(topic=topic)

    return question


# ==================== 改进回答风格 ====================
def enhance_answer_style(raw_answer: str, question: str) -> str:
    """
    将生硬的法规文本改写为友好的科普风格

    策略：
    1. 添加友好开场白
    2. 分点列举（如果内容较多）
    3. 添加实用提示
    4. 使用通俗语言
    """
    # 开场白模板
    openings = [
        "您好！关于这个问题，我来详细解释一下：\n\n",
        "这是个很实用的问题！让我为您科普一下：\n\n",
        "我来帮您解答：\n\n",
        "这个问题问得好！具体来说：\n\n",
        "根据交通法规，我来给您详细说明：\n\n",
    ]

    # 结尾提示模板
    closings = [
        "\n\n💡 温馨提示：安全驾驶，遵守交规，祝您一路平安！",
        "\n\n💡 小贴士：如有疑问，也可以咨询当地交管部门。",
        "\n\n💡 提醒：以上信息仅供参考，具体以实际交规为准。",
        "\n\n💡 记住：文明出行，从我做起！",
    ]

    # 构建友好回答
    enhanced = random.choice(openings)

    # 处理长文本：分点列举
    if len(raw_answer) > 200:
        # 尝试按句号分段
        sentences = [s.strip() for s in raw_answer.split('。') if s.strip()]
        if len(sentences) >= 3:
            enhanced += '\n'.join([f"{i + 1}. {s}。" for i, s in enumerate(sentences[:5])])
        else:
            enhanced += raw_answer
    else:
        enhanced += raw_answer

    # 添加结尾
    if '违章' in question or '处罚' in question or '罚款' in question:
        enhanced += "\n\n💡 温馨提示：遵守交规，避免违章，安全第一！"
    else:
        enhanced += random.choice(closings)

    return enhanced


# ==================== 策略1：从知识库提取真实 QA ====================
def extract_real_qa() -> List[Dict]:
    """
    从处理后的文档中提取真实 QA（优化版）
    """
    qa_pairs = []

    json_file = config.PROCESSED_DATA_DIR / "processed_documents.json"
    with open(json_file, 'r', encoding='utf-8') as f:
        documents = json.load(f)

    print(f"📖 扫描 {len(documents)} 个文档...")

    for doc in tqdm(documents, desc="提取QA"):
        text = doc['text']
        title = doc['title']
        category = doc['category']
        keywords = doc.get('keywords', [])

        # 策略1：从 FAQ 文档提取标准 QA
        if 'FAQ' in category or 'faq' in title.lower():
            qa_matches = re.findall(
                r'[问Q][:：]\s*(.+?)\n+[答A][:：]\s*(.+?)(?=\n+[问Q][:：]|\Z)',
                text, re.DOTALL
            )

            for question, answer in qa_matches:
                qa_pairs.append({
                    'instruction': '你是一位专业的交通安全科普助手，请用通俗易懂的语言回答用户的问题。',
                    'input': question.strip(),
                    'output': enhance_answer_style(answer.strip(), question.strip()),
                    'source': title,
                    'type': 'real_faq'
                })

        # 策略2：从法规文档生成场景化问答
        elif doc['authority_level'] >= 4 and len(text) > 100:
            # 提取主题
            topics = extract_topics_from_text(text, keywords)

            if topics:
                # 每个文档最多生成2个问答
                for topic in topics[:2]:
                    question = generate_natural_question(topic, text)
                    answer = enhance_answer_style(text[:400], question)

                    qa_pairs.append({
                        'instruction': '你是一位专业的交通安全科普助手，请用通俗易懂的语言回答用户的问题。',
                        'input': question,
                        'output': answer,
                        'source': title,
                        'type': 'regulation_based'
                    })

        # 策略3：从安全知识文档生成问答
        elif category == '安全知识' and keywords:
            topic = random.choice(keywords)
            question = generate_natural_question(topic, text)
            answer = enhance_answer_style(text[:300], question)

            qa_pairs.append({
                'instruction': '你是一位专业的交通安全科普助手，请用通俗易懂的语言回答用户的问题。',
                'input': question,
                'output': answer,
                'source': title,
                'type': 'safety_knowledge'
            })

    print(f"✅ 提取到 {len(qa_pairs)} 条真实问答")
    return qa_pairs


# ==================== 策略2：使用模板生成合成 QA ====================
def generate_synthetic_qa_with_rag(num_samples: int = 300) -> List[Dict]:
    """
    使用智能模板生成合成问答对（优化版）
    """
    json_file = config.PROCESSED_DATA_DIR / "processed_documents.json"
    with open(json_file, 'r', encoding='utf-8') as f:
        documents = json.load(f)

    # 按权威级别和长度筛选
    quality_docs = [
        doc for doc in documents
        if doc['authority_level'] >= 3 and len(doc['text']) > 100
    ]

    sampled_docs = random.sample(quality_docs, min(num_samples, len(quality_docs)))

    synthetic_pairs = []

    print(f"\n🤖 生成合成问答（目标: {num_samples} 条）...")

    for doc in tqdm(sampled_docs, desc="生成合成QA"):
        text = doc['text']
        keywords = doc.get('keywords', [])

        if not keywords:
            continue

        # 提取主题
        topics = extract_topics_from_text(text, keywords)

        if not topics:
            continue

        # 随机选择主题
        topic = random.choice(topics)

        # 生成自然问题
        question = generate_natural_question(topic, text)

        # 生成友好回答
        answer = enhance_answer_style(text[:350], question)

        synthetic_pairs.append({
            'instruction': '你是一位专业的交通安全科普助手，请用通俗易懂的语言回答用户的问题。',
            'input': question,
            'output': answer,
            'source': doc['title'],
            'type': 'synthetic'
        })

    print(f"✅ 生成 {len(synthetic_pairs)} 条合成问答")
    return synthetic_pairs


# ==================== 策略3：使用腾讯混元生成高质量 QA ====================
def generate_synthetic_qa_with_llm(num_samples: int = 200) -> List[Dict]:
    """
    使用腾讯混元生成自然对话风格的训练数据
    """
    try:
        from openai import OpenAI
    except ImportError:
        print("⚠️  未安装 openai 库，跳过 LLM 生成")
        return []

    api_key = os.environ.get("HUNYUAN_API_KEY")
    if not api_key:
        print("⚠️  未设置 HUNYUAN_API_KEY 环境变量，跳过 LLM 生成")
        return []

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.hunyuan.cloud.tencent.com/v1",
    )

    # 读取文档
    json_file = config.PROCESSED_DATA_DIR / "processed_documents.json"
    with open(json_file, 'r', encoding='utf-8') as f:
        documents = json.load(f)

    # # 筛选高质量文档
    # quality_docs = [
    #     doc for doc in documents
    #     if doc['authority_level'] >= 3 and len(doc['text']) > 150
    # ]


    qa_pairs = []
    sampled_docs = random.sample(documents, min(num_samples, len(documents)))

    print(f"🤖 调用混元 API 生成数据 (目标: {len(sampled_docs)} 条)...")

    for doc in tqdm(sampled_docs):
        context = doc['text'][:1200]

        # 优化 Prompt，显式要求不带控制字符
        prompt = f"""
        你是一个交通法律助理。请基于提供的【背景知识】，生成 1 组对话训练数据。

        【要求】：
        1. 提问要像真实用户，口语化。
        2. 回答要严谨，完整复述相关条文，严禁省略。
        3. 请直接返回 JSON 对象，不要包含任何换行符或特殊转义字符。

        格式示例：
        {{"question": "你好，想问下关于XX的问题", "answer": "根据法律规定...内容..."}}

        【背景知识】：
        {context}
        """

        try:
            completion = client.chat.completions.create(
                model="hunyuan-turbo",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                extra_body={"enable_enhancement": True}
            )

            raw_content = completion.choices[0].message.content.strip()

            # --- 🛠️ 增强版解析逻辑 ---
            # 1. 先尝试直接解析
            try:
                # 尝试使用更宽松的解析（处理简单的控制字符）
                data = json.loads(raw_content, strict=False)
            except json.JSONDecodeError:
                # 2. 如果失败，尝试清洗后解析
                cleaned_content = clean_llm_json(raw_content)
                # 处理一些常见的 LLM 转义错误
                cleaned_content = re.sub(r'\\(?!"|\\|/|b|f|n|r|t|u)', r'\\\\', cleaned_content)
                data = json.loads(cleaned_content, strict=False)

            # 转换为 Alpaca 格式
            qa_pairs.append({
                "instruction": data['question'],
                "input": "",
                "output": data['answer'],
                "history": [],
                "source": doc.get('title', '交通法规')
            })

        except Exception as e:
            # 记录详细错误信息，方便排查
            # print(f"⚠️  生成失败: {e} | 原始输出: {raw_content[:50]}...")
            print(f"⚠️  生成失败: {e}")
            continue

    return qa_pairs

# ==================== 数据质量检查 ====================
def validate_qa_quality(qa_pairs: List[Dict]) -> List[Dict]:
    """
    过滤低质量数据
    """
    filtered = []

    for qa in qa_pairs:
        question = qa['input']
        answer = qa['output']

        # 检查1：长度合理
        if len(question) < 5 or len(answer) < 20:
            continue

        # 检查2：避免重复
        if question == answer:
            continue

        # 检查3：避免过度省略
        if answer.count('...') > 2:
            continue

        # 检查4：确保有中文
        chinese_chars = len(re.findall(r'[\u4e00-\u9fa5]', question + answer))
        if chinese_chars < 10:
            continue

        filtered.append(qa)

    return filtered


# ==================== 格式化输出 ====================
def format_alpaca_dataset(qa_pairs: List[Dict], output_file: str):
    """格式化为 Alpaca 训练格式"""
    formatted_data = []

    for qa in qa_pairs:
        formatted_data.append({
            'instruction': qa['instruction'],
            'input': qa['input'],
            'output': qa['output']
        })

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(formatted_data, f, ensure_ascii=False, indent=2)

    print(f"✅ 已保存到: {output_file}")


# ==================== 主流程 ====================
def main():
    print("=" * 60)
    print("生成 LoRA 训练数据（自然对话版）")
    print("=" * 60)

    # 1. 提取真实 QA
    real_qa = extract_real_qa()

    # 2. 生成合成 QA
    synthetic_qa = generate_synthetic_qa_with_rag(num_samples=300)

    # 3. 使用 LLM 生成高质量 QA
    llm_qa = generate_synthetic_qa_with_llm(num_samples=200)

    # 4. 合并并过滤
    all_qa = real_qa + synthetic_qa + llm_qa
    all_qa = validate_qa_quality(all_qa)
    random.shuffle(all_qa)

    print(f"\n📊 数据统计:")
    print(f"   - 真实问答: {len(real_qa)}")
    print(f"   - 合成问答: {len(synthetic_qa)}")
    print(f"   - LLM 生成: {len(llm_qa)}")
    print(f"   - 质量过滤后: {len(all_qa)}")

    # 5. 划分数据集
    split_idx = int(len(all_qa) * 0.9)
    train_data = all_qa[:split_idx]
    val_data = all_qa[split_idx:]

    # 6. 保存
    output_dir = config.DATA_DIR / "training"
    output_dir.mkdir(exist_ok=True)

    format_alpaca_dataset(train_data, str(output_dir / "train.json"))
    format_alpaca_dataset(val_data, str(output_dir / "val.json"))

    # 7. 保存完整数据（带元信息）
    with open(output_dir / "train_full.json", 'w', encoding='utf-8') as f:
        json.dump(train_data, f, ensure_ascii=False, indent=2)

    with open(output_dir / "val_full.json", 'w', encoding='utf-8') as f:
        json.dump(val_data, f, ensure_ascii=False, indent=2)

    print("\n✅ 训练数据生成完成!")
    print(f"   - 训练集: {len(train_data)} 条")
    print(f"   - 验证集: {len(val_data)} 条")

    # 8. 显示优质示例
    print("\n📝 训练数据示例（自然对话风格）:")
    print("=" * 60)

    for i, example in enumerate(train_data[:3], 1):
        print(f"\n【示例 {i}】")
        print(f"❓ 用户: {example['input']}")
        print(f"💬 助手: {example['output'][:150]}...")
        if i < 3:
            print("-" * 60)

    # 9. 统计数据来源
    type_counts = {}
    for qa in all_qa:
        qa_type = qa.get('type', 'unknown')
        type_counts[qa_type] = type_counts.get(qa_type, 0) + 1

    print("\n📊 数据来源分布:")
    for qa_type, count in sorted(type_counts.items(), key=lambda x: -x[1]):
        print(f"   - {qa_type}: {count} 条 ({count / len(all_qa) * 100:.1f}%)")


if __name__ == "__main__":
    main()