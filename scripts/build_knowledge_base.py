import os
import json
import re
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from typing import List, Dict, Optional, Tuple
from datetime import datetime
from config.config import config
from sentence_transformers import SentenceTransformer
from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility
import jieba
import jieba.analyse
from tqdm import tqdm
import zipfile
import hashlib


# 文档处理库
import PyPDF2
import pdfplumber
from docx import Document


# ==================== ✅ 增强：文本预处理器 ====================
class TextProcessor:
    """文本处理器（增强版）"""

    # 交通领域关键词（用于相关性判断）
    TRAFFIC_KEYWORDS = {
        '交通', '道路', '车辆', '机动车', '驾驶', '行人', '安全', '事故',
        '违章', '驾照', '驾驶证', '高速', '标志', '标线', '信号灯', '红绿灯',
        '停车', '超速', '酒驾', '保险', '理赔', '出行', '公交', '地铁',
        '非机动车', '电动车', '自行车', '行车', '通行', '路口', '人行横道'
    }

    def clean_text(self, text: str, aggressive: bool = False) -> str:
        """
        清洗文本（优化版）
        Args:
            text: 原始文本
            aggressive: 是否激进清洗（False时保留更多标点）
        """
        if aggressive:
            # 激进模式：只保留基本内容
            text = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9,.!?;:()《》""、\n]', ' ', text)
        else:
            # ✅ 温和模式：保留法律文档常用标点
            # 保留：中文、英文、数字、常用标点、顿号、分号、括号等
            text = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9,.!?;:()（）《》""、\n\t\r\u3000]', ' ', text)

        # 规范化空格（保留换行符，用于条款识别）
        text = re.sub(r'[ \t]+', ' ', text)  # 只合并空格和制表符
        text = re.sub(r'\n{3,}', '\n\n', text)  # 最多保留两个换行

        # 移除页眉页脚模式
        text = re.sub(r'第\s*\d+\s*页\s*共\s*\d+\s*页', '', text)
        text = re.sub(r'第\s*\d+\s*页', '', text)

        return text.strip()

    def is_traffic_related(self, text: str, threshold: int = 2) -> bool:
        """
        判断文本是否与交通相关
        Args:
            text: 待检测文本
            threshold: 至少包含的交通关键词数量
        """
        count = sum(1 for keyword in self.TRAFFIC_KEYWORDS if keyword in text)
        return count >= threshold

    # -*- coding: utf-8 -*-

    # 在 chunk_text_smart 函数中，替换整个函数为以下代码：

    def chunk_text_smart(self, text: str, title: str = "") -> List[str]:
        """
        智能文本分块（条款识别版）
        ✅ 所有分支强制 MAX_CHUNK_LENGTH = 4500 硬限制
        """
        chunks = []
        MAX_CHUNK_LENGTH = config.CHUNK_SIZE

        # ✅ 关键修复：先对整个文本做预切割（防止任何超长块）
        if len(text) > MAX_CHUNK_LENGTH * 10:  # 文本过长，先粗切
            print(f"      ⚠️  文本过长({len(text)}字符)，先预切割")
            pre_chunks = []
            for i in range(0, len(text), MAX_CHUNK_LENGTH * 2):
                pre_chunks.append(text[i:i + MAX_CHUNK_LENGTH * 2])

            # 对每个预切块递归处理
            for pre_chunk in pre_chunks:
                chunks.extend(self.chunk_text_smart(pre_chunk, title))
            return chunks

        # 策略1：法律条文识别
        article_pattern = r'第[一二三四五六七八九十百\d]+条[\s\S]*?(?=\n第[一二三四五六七八九十百\d]+条|$)'
        articles = re.findall(article_pattern, text)

        if articles and len(articles) >= 3:
            print(f"      检测到法律条文格式，共 {len(articles)} 条")
            for article in articles:
                article = article.strip()
                if len(article) < 30:
                    continue

                # ✅ 强制长度检查
                if len(article) > MAX_CHUNK_LENGTH:
                    sub_chunks = self._split_by_sentences(article, max_length=MAX_CHUNK_LENGTH)
                    # ✅ 二次验证（防止 _split_by_sentences 失效）
                    for sub in sub_chunks:
                        if len(sub) > MAX_CHUNK_LENGTH:
                            chunks.append(sub[:MAX_CHUNK_LENGTH])
                        else:
                            chunks.append(sub)
                else:
                    chunks.append(article)

            if chunks:
                return chunks

        # 策略2：章节识别
        chapter_pattern = r'第[一二三四五六七八九十百\d]+章[\s\S]*?(?=\n第[一二三四五六七八九十百\d]+章|$)'
        chapters = re.findall(chapter_pattern, text)

        if chapters and len(chapters) >= 2:
            print(f"      检测到章节格式，共 {len(chapters)} 章")
            for chapter in chapters:
                chapter = chapter.strip()
                if len(chapter) < 50:
                    continue

                # ✅ 强制长度检查
                if len(chapter) > MAX_CHUNK_LENGTH:
                    sub_chunks = self._split_by_sentences(chapter, max_length=MAX_CHUNK_LENGTH)
                    for sub in sub_chunks:
                        if len(sub) > MAX_CHUNK_LENGTH:
                            chunks.append(sub[:MAX_CHUNK_LENGTH])
                        else:
                            chunks.append(sub)
                else:
                    chunks.append(chapter)

            if chunks:
                return chunks

        # 策略3：段落分块
        paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
        if paragraphs:
            current_chunk = ""
            for para in paragraphs:
                # ✅ 单个段落超长，强制切分
                if len(para) > MAX_CHUNK_LENGTH:
                    if current_chunk:
                        chunks.append(current_chunk)
                        current_chunk = ""
                    # 硬切
                    for i in range(0, len(para), MAX_CHUNK_LENGTH):
                        chunks.append(para[i:i + MAX_CHUNK_LENGTH])
                    continue

                # 正常拼接
                if len(current_chunk) + len(para) + 2 > MAX_CHUNK_LENGTH:
                    if current_chunk:
                        chunks.append(current_chunk)
                    current_chunk = para
                else:
                    current_chunk += "\n\n" + para if current_chunk else para

            if current_chunk:
                chunks.append(current_chunk)

            if chunks:
                return chunks

        # 策略4：兜底按句子分块
        result = self._split_by_sentences(text, max_length=MAX_CHUNK_LENGTH)

        # ✅ 最终兜底检查：确保没有超长块
        final_chunks = []
        for chunk in result:
            if len(chunk) > MAX_CHUNK_LENGTH:
                # 硬切
                for i in range(0, len(chunk), MAX_CHUNK_LENGTH):
                    final_chunks.append(chunk[i:i + MAX_CHUNK_LENGTH])
            else:
                final_chunks.append(chunk)

        return final_chunks if final_chunks else [text[:MAX_CHUNK_LENGTH]]  # 确保至少返回一个块

    def _split_by_sentences(self, text: str, max_length: int = 4500) -> List[str]:
        """按句子分块（兜底方案）"""
        sentences = re.split(r'([。!?;])', text)
        chunks = []
        current_chunk = ""

        for i in range(0, len(sentences) - 1, 2):
            sentence = sentences[i] + (sentences[i + 1] if i + 1 < len(sentences) else "")

            # ✅ 单句超长，硬切
            if len(sentence) > max_length:
                if current_chunk:
                    chunks.append(current_chunk)
                    current_chunk = ""
                # 按字符硬切
                for j in range(0, len(sentence), max_length):
                    chunks.append(sentence[j:j + max_length])
                continue

            if len(current_chunk) + len(sentence) > max_length:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = sentence
            else:
                current_chunk += sentence

        if current_chunk:
            chunks.append(current_chunk)

        # ✅ 最终兜底检查
        final_chunks = []
        for chunk in chunks:
            if len(chunk) > max_length:
                for i in range(0, len(chunk), max_length):
                    final_chunks.append(chunk[i:i + max_length])
            else:
                final_chunks.append(chunk)

        return final_chunks if final_chunks else []

    def extract_keywords(self, text: str, topK: int = 10) -> List[str]:
        """提取关键词"""
        return jieba.analyse.extract_tags(text, topK=topK)


# ==================== ✅ 增强：文档加载器 ====================

class DocumentLoader:
    """文档加载器（增强版）"""

    @staticmethod
    def is_scanned_pdf(file_path: Path) -> bool:
        """
        检测 PDF 是否为扫描件

        策略：提取前3页文本，如果平均每页<50字符，判定为扫描件
        """
        try:
            with pdfplumber.open(file_path) as pdf:
                text_lengths = []
                for page in pdf.pages[:3]:  # 只检测前3页
                    page_text = page.extract_text() or ""
                    text_lengths.append(len(page_text.strip()))

                avg_length = sum(text_lengths) / len(text_lengths) if text_lengths else 0
                return avg_length < 50
        except:
            return False

    @staticmethod
    def load_pdf(file_path: Path) -> str:
        """
        加载 PDF 文件（多重策略：pdfplumber -> PyPDF2 -> OCR）
        """
        text = ""

        # ✅ 策略1：pdfplumber（推荐，处理原生文字最强）
        try:
            with pdfplumber.open(file_path) as pdf:
                page_texts = [page.extract_text() for page in pdf.pages if page.extract_text()]
                text = "\n".join(page_texts)
                if len(text.strip()) >= 100:
                    print(f"      ✅ pdfplumber 提取成功，共 {len(pdf.pages)} 页，{len(text)} 字符")
                    return text
        except Exception as e:
            print(f"      ⚠️  pdfplumber 失败: {str(e)[:50]}")

        # ✅ 策略2：PyPDF2（备用）
        try:
            with open(file_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                page_texts = [page.extract_text() for page in reader.pages if page.extract_text()]
                text = "\n".join(page_texts)
                if len(text.strip()) >= 100:
                    print(f"      ✅ PyPDF2 提取成功，共 {len(reader.pages)} 页，{len(text)} 字符")
                    return text
        except Exception as e:
            print(f"      ⚠️  PyPDF2 失败: {str(e)[:50]}")

        # ✅ 策略3：OCR 处理（当以上方法提取内容过少时启动）
        if len(text.strip()) < 50:
            print(f"      ⚠️  检测到可能是扫描件，启动 OCR 处理...")
            try:
                import fitz  # PyMuPDF
                from PIL import Image
                import numpy as np
                import os
                from paddleocr import PaddleOCR

                # 1. 禁用 oneDNN 提高 Windows 稳定性
                os.environ['FLAGS_use_onednn'] = '0'
                os.environ['FLAGS_enable_pir_api'] = '0'

                # 2. 在循环外部初始化 OCR 引擎 (核心优化：只初始化一次)
                # 这里的参数根据你之前报错的反馈，使用了最简洁的配置
                local_ocr = PaddleOCR(lang="ch", use_gpu=False, enable_mkldnn=False, show_log=False)

                doc = fitz.open(file_path)
                ocr_texts = []

                for page in doc:
                    # 渲染页面为图片，matrix=2 代表 2倍缩放（提高识别率）
                    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    img_array = np.array(img)

                    # 执行识别
                    # 兼容不同版本的 PaddleOCR 参数
                    try:
                        result = local_ocr.ocr(img_array, cls=True)
                    except:
                        result = local_ocr.ocr(img_array)

                    if result and result[0]:
                        for line in result[0]:
                            # line[1][0] 是识别到的文本
                            ocr_texts.append(line[1][0])

                text = "\n".join(ocr_texts)
                if len(text.strip()) > 0:
                    print(f"      ✅ OCR 提取成功，共 {len(text)} 字符")
                else:
                    print(f"      ❌ OCR 未能识别到有效文本")

            except Exception as e:
                print(f"      ❌ OCR 处理失败: {e}")
                import traceback
                traceback.print_exc()

        if not text.strip():
            print(f"      ❌ PDF 文本提取彻底失败")

        return text
    @staticmethod
    def is_valid_docx(file_path: Path) -> bool:
        """
        检查文件是否为有效的 DOCX 格式

        DOCX 本质是 ZIP 压缩包，检查是否可以作为 ZIP 打开
        """
        try:
            with zipfile.ZipFile(file_path, 'r') as zip_ref:
                # 检查是否包含 DOCX 必需文件
                return 'word/document.xml' in zip_ref.namelist()
        except:
            return False

    @staticmethod
    def load_docx(file_path: Path) -> str:
        """
        加载 DOCX 文件（兼容版）

        处理：
        1. 标准 .docx 文件
        2. 伪装成 .docx 的 .doc 文件
        3. 损坏的 DOCX 文件降级处理
        """
        # ✅ 先校验是否为有效 DOCX
        if not DocumentLoader.is_valid_docx(file_path):
            print(f"      ⚠️  非标准 DOCX 格式（可能是 .doc 伪装）")
            # 尝试用 docx2txt 库（如果可用）
            try:
                import docx2txt
                text = docx2txt.process(str(file_path))
                if text and len(text.strip()) >= 100:
                    print(f"      ✅ docx2txt 提取成功，{len(text)} 字符")
                    return text
            except ImportError:
                print(f"      ⚠️  docx2txt 未安装，跳过")
            except Exception as e:
                print(f"      ⚠️  docx2txt 失败: {str(e)[:50]}")

            return ""

        # ✅ 标准 DOCX 处理
        try:
            doc = Document(file_path)
            text_parts = []

            # 提取段落
            for para in doc.paragraphs:
                if para.text.strip():
                    text_parts.append(para.text)

            # 提取表格内容
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join([cell.text.strip() for cell in row.cells])
                    if row_text.strip():
                        text_parts.append(row_text)

            text = "\n".join(text_parts)
            print(f"      ✅ DOCX 提取成功，{len(text_parts)} 段落，{len(text)} 字符")
            return text

        except Exception as e:
            print(f"      ❌ DOCX 读取失败: {str(e)[:80]}")
            return ""

    @staticmethod
    def load_text(file_path: Path) -> str:
        """加载纯文本文件（多编码尝试）"""
        encodings = ['utf-8', 'gbk', 'gb2312', 'utf-16', 'gb18030']

        for encoding in encodings:
            try:
                text = file_path.read_text(encoding=encoding)
                print(f"      ✅ 文本提取成功（{encoding}），{len(text)} 字符")
                return text
            except (UnicodeDecodeError, LookupError):
                continue

        print(f"      ❌ 所有编码尝试失败")
        return ""


# ==================== ✅ 改进：文档质量评估 ====================
def evaluate_chunk_quality(chunk: str, title: str = "") -> Tuple[bool, str]:
    """
    评估文档块质量

    Returns:
        (是否保留, 原因)
    """
    # ✅ 检查1：最小长度（放宽标准）
    if len(chunk) < 30:  # 从 MIN_CHUNK_SIZE(100) 降低到 30
        return False, f"长度不足({len(chunk)}<30)"

    # ✅ 检查2：有效字符比例
    chinese_chars = len(re.findall(r'[\u4e00-\u9fa5]', chunk))
    if chinese_chars < 10:
        return False, f"中文字符太少({chinese_chars}<10)"

    # ✅ 检查3：是否为无意义重复
    unique_chars = len(set(chunk))
    if unique_chars < 10:
        return False, f"字符多样性不足({unique_chars}<10)"

    # ✅ 检查4：交通相关性（可选）
    processor = TextProcessor()
    if not processor.is_traffic_related(chunk + title, threshold=1):
        # 如果标题和内容都不含交通关键词，警告但不丢弃
        return True, "交通相关性低（保留）"

    return True, "通过质量检查"


# ==================== ✅ 改进：文档加载主函数 ====================
def load_documents(data_dir: Path) -> List[Dict]:
    """
    加载所有文档（鲁棒版）
    """
    documents = []
    processor = TextProcessor()
    loader = DocumentLoader()

    # 支持的文件类型
    supported_loaders = {
        '.txt': loader.load_text,
        '.md': loader.load_text,
        '.pdf': loader.load_pdf,
        '.docx': loader.load_docx,
    }

    # 统计信息
    stats = {
        'total_files': 0,
        'successful_files': 0,
        'failed_files': 0,
        'skipped_files': 0,
        'total_chunks': 0,
        'filtered_chunks': 0,
        'by_category': {},
        'failure_reasons': {}
    }

    for category_dir in data_dir.iterdir():
        if not category_dir.is_dir():
            continue

        category = category_dir.name
        print(f"\n📁 处理分类: {category}")

        # 收集文件
        files = []
        for ext in supported_loaders.keys():
            files.extend(list(category_dir.glob(f"**/*{ext}")))
        files.extend(list(category_dir.glob("**/*.json")))

        print(f"   发现 {len(files)} 个文件")
        stats['by_category'][category] = {
            'files': len(files),
            'chunks': 0,
            'filtered': 0
        }

        for file_path in tqdm(files, desc=f"  处理 {category}"):
            stats['total_files'] += 1
            ext = file_path.suffix.lower()

            print(f"\n   📄 {file_path.name}")

            try:
                # ✅ 加载内容
                if ext == '.json':
                    content = file_path.read_text(encoding='utf-8')
                    data = json.loads(content)
                    if isinstance(data, list):
                        content = '\n'.join([
                            f"Q: {item.get('question', '')}\nA: {item.get('answer', '')}"
                            for item in data
                        ])
                    else:
                        content = str(data)
                elif ext in supported_loaders:
                    content = supported_loaders[ext](file_path)
                else:
                    print(f"      ⏭️  不支持的格式")
                    stats['skipped_files'] += 1
                    continue

                # ✅ 初步检查（放宽标准）
                if not content or len(content.strip()) < 30:  # 从 50 降低到 30
                    reason = f"提取内容过短({len(content.strip())} 字符)"
                    print(f"      ❌ {reason}")
                    stats['failed_files'] += 1
                    stats['failure_reasons'][reason] = stats['failure_reasons'].get(reason, 0) + 1
                    continue

                # ✅ 清洗文本（温和模式）
                cleaned_content = processor.clean_text(content, aggressive=False)

                # ✅ 智能分块
                chunks = processor.chunk_text_smart(cleaned_content, title=file_path.stem)

                print(f"      分块结果: 生成 {len(chunks)} 个候选块")

                # ✅ 质量评估 + 过滤
                valid_chunks = 0
                for idx, chunk in enumerate(chunks):
                    is_valid, reason = evaluate_chunk_quality(chunk, file_path.stem)

                    if not is_valid:
                        stats['filtered_chunks'] += 1
                        stats['by_category'][category]['filtered'] += 1
                        continue

                    raw_id = f"{category}_{file_path.stem}_{idx}"
                    doc_id = hashlib.md5(raw_id.encode("utf-8")).hexdigest()

                    documents.append({
                        'doc_id': doc_id,
                        'title': file_path.stem,
                        'category': category,
                        'text': chunk,
                        'keywords': processor.extract_keywords(chunk),
                        'source': str(file_path),
                        'file_type': ext,
                        'authority_level': determine_authority(category, file_path),
                        'quality_note': reason
                    })

                    valid_chunks += 1
                    stats['total_chunks'] += 1
                    stats['by_category'][category]['chunks'] += 1

                if valid_chunks > 0:
                    stats['successful_files'] += 1
                    print(f"      ✅ 保留 {valid_chunks} 个有效块（过滤 {len(chunks)-valid_chunks} 个）")
                else:
                    stats['failed_files'] += 1
                    reason = "所有块均被过滤"
                    print(f"      ❌ {reason}")
                    stats['failure_reasons'][reason] = stats['failure_reasons'].get(reason, 0) + 1

            except Exception as e:
                print(f"      ❌ 处理异常: {str(e)[:100]}")
                stats['failed_files'] += 1
                stats['failure_reasons']['处理异常'] = stats['failure_reasons'].get('处理异常', 0) + 1
                import traceback
                traceback.print_exc()
                continue

    # ✅ 详细统计
    print("\n" + "=" * 80)
    print("📊 处理统计报告")
    print("=" * 80)
    print(f"总文件数: {stats['total_files']}")
    print(f"  ✅ 成功: {stats['successful_files']} ({stats['successful_files']/stats['total_files']*100:.1f}%)")
    print(f"  ❌ 失败: {stats['failed_files']} ({stats['failed_files']/stats['total_files']*100:.1f}%)")
    print(f"  ⏭️  跳过: {stats['skipped_files']}")
    print(f"\n文档块统计:")
    print(f"  生成: {stats['total_chunks'] + stats['filtered_chunks']} 个")
    print(f"  ✅ 保留: {stats['total_chunks']} 个")
    print(f"  🗑️  过滤: {stats['filtered_chunks']} 个")

    print(f"\n分类详情:")
    for cat, info in stats['by_category'].items():
        print(f"  {cat}:")
        print(f"    文件: {info['files']} 个")
        print(f"    块: {info['chunks']} 个（过滤 {info['filtered']} 个）")

    if stats['failure_reasons']:
        print(f"\n失败原因分析:")
        for reason, count in sorted(stats['failure_reasons'].items(), key=lambda x: -x[1]):
            print(f"  {reason}: {count} 次")

    print("=" * 80)

    return documents


# ==================== 权威级别判断 ====================
def determine_authority(category: str, file_path: Path) -> int:
    """确定文档权威级别"""
    filename = file_path.stem.lower()

    if any(keyword in filename for keyword in ['法', '条例', '规定', '办法']):
        return 5
    elif any(keyword in filename for keyword in ['指南', '标准', '规范']):
        return 4
    elif category == '交通法规':
        return 4
    elif category == '安全知识':
        return 3
    else:
        return 2


# ==================== 向量化（保持不变）====================


import torch  # ✅ 新增导入


def embed_documents(documents: List[Dict]) -> List[Dict]:
    print("\n🔄 加载 Embedding 模型...")
    import torch
    # 强制让 PyTorch 使用你的 8 个核心
    torch.set_num_threads(8)

    model = SentenceTransformer(config.EMBEDDING_MODEL, device='cpu')

    print(f"🔄 开始向量化 (CPU 高性能模式)...")
    texts = [doc['text'] for doc in documents]

    # 直接调用 encode，内部会自动根据 num_threads 优化
    embeddings = model.encode(
        texts,
        batch_size=config.BATCH_SIZE,  # CPU 建议设为 16 或 32
        show_progress_bar=True,
        normalize_embeddings=True
    )

    for doc, embedding in zip(documents, embeddings):
        doc['embedding'] = embedding.tolist()
    return documents
# ==================== Milvus（保持不变）====================
def create_milvus_collection():
    """创建 Milvus 集合"""
    print("\n🔄 连接 Milvus...")
    print(f"   地址: {config.MILVUS_HOST}:{config.MILVUS_PORT}")

    connections.connect(host=config.MILVUS_HOST, port=config.MILVUS_PORT)
    collection_name = config.MILVUS_COLLECTION_NAME

    if utility.has_collection(collection_name):
        Collection(collection_name).drop()
        print(f"   ⚠️  删除已存在的集合")

    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="doc_id", dtype=DataType.VARCHAR, max_length=200),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=config.EMBEDDING_DIM),
        FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=5000),
        FieldSchema(name="category", dtype=DataType.VARCHAR, max_length=100),
        FieldSchema(name="title", dtype=DataType.VARCHAR, max_length=500),
        FieldSchema(name="keywords", dtype=DataType.VARCHAR, max_length=1000),
        FieldSchema(name="authority_level", dtype=DataType.INT64),
        FieldSchema(name="file_type", dtype=DataType.VARCHAR, max_length=10)
    ]

    schema = CollectionSchema(fields=fields, description="交通科普知识库")
    collection = Collection(name=collection_name, schema=schema)

    print("🔄 创建向量索引...")
    index_params = {
        "index_type": "HNSW",
        "metric_type": "COSINE",
        "params": {"M": 16, "efConstruction": 200}
    }
    collection.create_index(field_name="embedding", index_params=index_params)

    print(f"✅ 集合创建完成: {collection_name}")
    return collection


def insert_to_milvus(collection: Collection, documents: List[Dict]):
    """插入数据到 Milvus（最终强制安全版）"""
    print("\n🔄 插入向量数据库...")

    MAX_TEXT_LENGTH = 5000
    MAX_KEYWORDS_LENGTH = 1000

    safe_docs = []
    dropped = 0

    for idx, doc in enumerate(documents):
        text = doc.get("text", "")

        # 🚨 最终硬限制（绝对不能超过）
        if len(text) > MAX_TEXT_LENGTH:
            print(
                f"⚠️ 截断 text | doc_id={doc['doc_id']} | 原长度={len(text)}"
            )
            text = text[:MAX_TEXT_LENGTH - 3] + "..."

        keywords = ",".join(doc.get("keywords", []))
        if len(keywords) > MAX_KEYWORDS_LENGTH:
            keywords = keywords[:MAX_KEYWORDS_LENGTH - 3] + "..."

        # 🔒 二次保险（防御式编程）
        if len(text) > MAX_TEXT_LENGTH:
            print(f"❌ 丢弃异常文档块 doc_id={doc['doc_id']}")
            dropped += 1
            continue

        safe_docs.append({
            "doc_id": doc["doc_id"],
            "embedding": doc["embedding"],
            "text": text,
            "category": doc["category"][:100],
            "title": doc["title"][:500],
            "keywords": keywords,
            "authority_level": doc["authority_level"],
            "file_type": doc.get("file_type", ".txt")[:10],
        })

    if dropped > 0:
        print(f"⚠️ 丢弃 {dropped} 个非法文档块")

    batch_size = 100
    for i in tqdm(range(0, len(safe_docs), batch_size), desc="插入进度"):
        batch = safe_docs[i:i + batch_size]

        data = [
            [d["doc_id"] for d in batch],
            [d["embedding"] for d in batch],
            [d["text"] for d in batch],
            [d["category"] for d in batch],
            [d["title"] for d in batch],
            [d["keywords"] for d in batch],
            [d["authority_level"] for d in batch],
            [d["file_type"] for d in batch],
        ]

        collection.insert(data)

    collection.flush()
    collection.load()
    print("✅ 数据插入完成")

# ==================== 主流程 ====================
def main():
    """主流程"""
    print("=" * 80)
    print("交通科普知识库构建工具 v3.0（鲁棒版）")
    print("=" * 80)

    config.display()
    config.ensure_dirs()

    try:
        # 1. 加载文档
        print("\n" + "=" * 80)
        print("步骤 1/5: 加载文档")
        print("=" * 80)
        documents = load_documents(config.RAW_DATA_DIR)

        if len(documents) == 0:
            print("\n❌ 错误: 没有找到任何文档!")
            print(f"   请确保在 {config.RAW_DATA_DIR} 目录下放置文档")
            print("   支持格式: .txt, .md, .json, .pdf, .docx")
            return

        print(f"\n✅ 共加载 {len(documents)} 个文档块")

        # 2. 向量化
        print("\n" + "=" * 80)
        print("步骤 2/5: 向量化文档")
        print("=" * 80)
        documents = embed_documents(documents)

        # 3. 保存处理后的数据
        print("\n" + "=" * 80)
        print("步骤 3/5: 保存处理结果")
        print("=" * 80)
        config.PROCESSED_DATA_DIR.mkdir(exist_ok=True)  # ✅ 使用配置
        output_file = config.PROCESSED_DATA_DIR / "processed_documents.json"

        # ✅ 保存时移除 embedding（太大）
        documents_to_save = []
        for doc in documents:
            doc_copy = doc.copy()
            doc_copy.pop('embedding', None)  # 移除 embedding
            documents_to_save.append(doc_copy)

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(documents_to_save, f, ensure_ascii=False, indent=2)
        print(f"✅ 处理结果已保存到: {output_file}")

        # 4. 创建 Milvus 集合
        print("\n" + "=" * 80)
        print("步骤 4/5: 创建 Milvus 集合")
        print("=" * 80)
        collection = create_milvus_collection()

        # 5. 插入数据
        print("\n" + "=" * 80)
        print("步骤 5/5: 插入向量数据")
        print("=" * 80)
        insert_to_milvus(collection, documents)

        # ✅ 最终总结
        print("\n" + "=" * 80)
        print("✅ 知识库构建完成!")
        print("=" * 80)
        print(f"📊 统计信息:")
        print(f"   - 文档总数: {len(documents)}")
        print(f"   - 向量维度: {config.EMBEDDING_DIM}")
        print(f"   - Milvus 集合: {config.MILVUS_COLLECTION_NAME}")
        print(f"   - 数据文件: {output_file}")
        print("=" * 80)

        print("\n💡 下一步:")
        print("   1. 运行测试脚本: python scripts/test_retrieval.py")
        print("   2. 查看 Milvus 状态: docker-compose ps")
        print("   3. 开始准备 LoRA 训练数据")

    except KeyboardInterrupt:
        print("\n\n⚠️  用户中断操作")
    except Exception as e:
        print(f"\n\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        print("\n💡 常见问题:")
        print("   1. Milvus 是否正在运行? docker ps | grep milvus")
        print("   2. 模型下载失败? 检查网络或设置 HF_ENDPOINT")
        print("   3. 内存不足? 减少 BATCH_SIZE 配置")

if __name__ == "__main__":
    main()