"""Extract text from docx files in parent directory."""
import zipfile
import xml.etree.ElementTree as ET
import sys
from pathlib import Path

ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

def extract_text(filepath):
    with zipfile.ZipFile(filepath) as z:
        xml_content = z.read('word/document.xml')
        tree = ET.fromstring(xml_content)
        paragraphs = []
        for p in tree.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'):
            texts = []
            for t in p.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t'):
                if t.text:
                    texts.append(t.text)
            if texts:
                paragraphs.append(''.join(texts))
        return '\n'.join(paragraphs)

if __name__ == '__main__':
    parent = Path(r'D:\WYB资料\大三作业\小学期课设')
    for name in ['课程安排.docx', '专业方向课程设计报告（模板）.docx', 'note.docx']:
        path = parent / name
        print(f"\n{'='*60}")
        print(f"FILE: {name}")
        print(f"{'='*60}")
        print(extract_text(str(path)))
        print()
