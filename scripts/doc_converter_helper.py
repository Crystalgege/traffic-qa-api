"""
文档格式转换辅助工具

功能：
1. 批量将 .doc 转换为 .docx
2. 检测扫描件 PDF
3. 修复损坏的 DOCX 文件

运行: python scripts/doc_converter_helper.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.config import config
from tqdm import tqdm
import shutil


def find_problematic_files(data_dir: Path):
    """
    扫描并报告有问题的文件
    """
    print("=" * 60)
    print("文档问题诊断工具")
    print("=" * 60)

    issues = {
        'doc_files': [],
        'scanned_pdfs': [],
        'invalid_docx': [],
        'empty_files': []
    }

    # 扫描所有文件
    all_files = list(data_dir.glob("**/*.doc")) + \
                list(data_dir.glob("**/*.docx")) + \
                list(data_dir.glob("**/*.pdf"))

    print(f"\n扫描 {len(all_files)} 个文件...\n")

    for file_path in tqdm(all_files):
        ext = file_path.suffix.lower()

        # 检查 .doc 文件
        if ext == '.doc':
            issues['doc_files'].append(file_path)

        # 检查 .docx 文件
        elif ext == '.docx':
            import zipfile
            try:
                with zipfile.ZipFile(file_path, 'r') as zip_ref:
                    if 'word/document.xml' not in zip_ref.namelist():
                        issues['invalid_docx'].append(file_path)
            except:
                issues['invalid_docx'].append(file_path)

        # 检查 PDF 扫描件
        elif ext == '.pdf':
            try:
                import pdfplumber
                with pdfplumber.open(file_path) as pdf:
                    if len(pdf.pages) > 0:
                        first_page_text = pdf.pages[0].extract_text() or ""
                        if len(first_page_text.strip()) < 50:
                            issues['scanned_pdfs'].append(file_path)
            except:
                pass

        # 检查空文件
        if file_path.stat().st_size < 1024:  # 小于 1KB
            issues['empty_files'].append(file_path)

    # 打印报告
    print("\n" + "=" * 60)
    print("📊 问题文件统计")
    print("=" * 60)

    if issues['doc_files']:
        print(f"\n❌ .doc 格式文件（需要转换）: {len(issues['doc_files'])} 个")
        for f in issues['doc_files'][:5]:
            print(f"   - {f.name}")
        if len(issues['doc_files']) > 5:
            print(f"   ... 还有 {len(issues['doc_files']) - 5} 个")

    if issues['scanned_pdfs']:
        print(f"\n❌ 扫描件 PDF（需要 OCR）: {len(issues['scanned_pdfs'])} 个")
        for f in issues['scanned_pdfs'][:5]:
            print(f"   - {f.name}")
        if len(issues['scanned_pdfs']) > 5:
            print(f"   ... 还有 {len(issues['scanned_pdfs']) - 5} 个")

    if issues['invalid_docx']:
        print(f"\n❌ 无效 DOCX 文件: {len(issues['invalid_docx'])} 个")
        for f in issues['invalid_docx'][:5]:
            print(f"   - {f.name}")

    if issues['empty_files']:
        print(f"\n❌ 空文件: {len(issues['empty_files'])} 个")
        for f in issues['empty_files'][:5]:
            print(f"   - {f.name}")

    print("\n" + "=" * 60)

    # 生成解决方案建议
    print("\n💡 解决方案:")

    if issues['doc_files']:
        print("\n1️⃣ .doc 文件转换:")
        print("   方法 A（推荐）: 使用 Microsoft Word 批量另存为 .docx")
        print("   方法 B: 安装 LibreOffice，运行以下命令:")
        print('   for file in data/raw/**/*.doc; do')
        print('       libreoffice --headless --convert-to docx "$file"')
        print('   done')
        print("\n   方法 C（Windows）: 使用此脚本的转换功能（需要安装 Word）")

    if issues['scanned_pdfs']:
        print("\n2️⃣ 扫描件 PDF 处理:")
        print("   方法 A: 使用 ABBYY FineReader 进行 OCR")
        print("   方法 B: 使用在线工具（如 smallpdf.com）转换为可编辑文本")
        print("   方法 C: 暂时移动到 data/scanned/ 文件夹，稍后处理")

    if issues['invalid_docx']:
        print("\n3️⃣ 无效 DOCX 文件:")
        print("   这些可能是伪装成 .docx 的 .doc 文件")
        print("   建议：重命名为 .doc，然后按方法 1 转换")

    return issues


def convert_doc_to_docx_windows(doc_file: Path, output_dir: Path):
    """
    使用 Windows COM 将 .doc 转换为 .docx
    需要安装 Microsoft Word
    """
    try:
        import win32com.client

        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False

        doc = word.Documents.Open(str(doc_file.absolute()))

        output_file = output_dir / (doc_file.stem + ".docx")
        doc.SaveAs(str(output_file.absolute()), FileFormat=16)  # 16 = docx

        doc.Close()
        word.Quit()

        return True
    except ImportError:
        print("   ⚠️  需要安装 pywin32: pip install pywin32")
        return False
    except Exception as e:
        print(f"   ❌ 转换失败: {e}")
        return False


def batch_convert_doc(data_dir: Path):
    """批量转换 .doc 文件"""
    doc_files = list(data_dir.glob("**/*.doc"))

    if not doc_files:
        print("✅ 没有发现 .doc 文件")
        return

    print(f"\n发现 {len(doc_files)} 个 .doc 文件")
    confirm = input("是否开始转换？(y/n): ")

    if confirm.lower() != 'y':
        print("取消转换")
        return

    converted = 0
    for doc_file in tqdm(doc_files, desc="转换进度"):
        output_dir = doc_file.parent
        if convert_doc_to_docx_windows(doc_file, output_dir):
            converted += 1

    print(f"\n✅ 成功转换 {converted}/{len(doc_files)} 个文件")


def move_scanned_pdfs(data_dir: Path):
    """将扫描件 PDF 移动到单独文件夹"""
    scanned_dir = data_dir.parent / "scanned_pdfs"
    scanned_dir.mkdir(exist_ok=True)

    print(f"\n检测扫描件 PDF...")

    import pdfplumber
    scanned_files = []

    for pdf_file in data_dir.glob("**/*.pdf"):
        try:
            with pdfplumber.open(pdf_file) as pdf:
                if len(pdf.pages) > 0:
                    first_page_text = pdf.pages[0].extract_text() or ""
                    if len(first_page_text.strip()) < 50:
                        scanned_files.append(pdf_file)
        except:
            continue

    if not scanned_files:
        print("✅ 没有发现扫描件 PDF")
        return

    print(f"\n发现 {len(scanned_files)} 个扫描件 PDF")
    for f in scanned_files[:10]:
        print(f"  - {f.name}")

    confirm = input(f"\n是否移动到 {scanned_dir}？(y/n): ")

    if confirm.lower() != 'y':
        print("取消移动")
        return

    for pdf_file in scanned_files:
        dest = scanned_dir / pdf_file.name
        shutil.move(str(pdf_file), str(dest))

    print(f"✅ 已移动 {len(scanned_files)} 个文件到 {scanned_dir}")


def main():
    print("=" * 60)
    print("文档格式转换辅助工具")
    print("=" * 60)

    data_dir = config.RAW_DATA_DIR

    print("\n请选择操作:")
    print("1. 扫描并诊断问题文件")
    print("2. 批量转换 .doc 为 .docx（需要 Word）")
    print("3. 移动扫描件 PDF 到单独文件夹")
    print("4. 全部执行")

    choice = input("\n输入选项 (1-4): ")

    if choice == '1' or choice == '4':
        issues = find_problematic_files(data_dir)

    if choice == '2' or choice == '4':
        batch_convert_doc(data_dir)

    if choice == '3' or choice == '4':
        move_scanned_pdfs(data_dir)

    print("\n✅ 操作完成!")


if __name__ == "__main__":
    main()