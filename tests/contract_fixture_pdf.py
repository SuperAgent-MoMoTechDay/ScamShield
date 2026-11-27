"""Render synthetic contract fixtures with the same Vietnamese font as investment PDFs."""
import json
from pathlib import Path
import sys
from xml.sax.saxutils import escape

# Match the existing investment generator without replacing the selected interpreter.
BUNDLED = Path('/home/nhminh/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/lib/python3.12/site-packages')
if BUNDLED.exists():
    sys.path.append(str(BUNDLED))
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, PageBreak, Spacer

WATERMARK = 'SAMPLE – HỢP ĐỒNG GIẢ LẬP – KHÔNG CÓ GIÁ TRỊ PHÁP LÝ'
FONT_ROOT = Path('/usr/share/fonts/truetype/dejavu')


def generate(root, cases):
    pdfmetrics.registerFont(TTFont('VN', str(FONT_ROOT / 'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('VN-Bold', str(FONT_ROOT / 'DejaVuSans-Bold.ttf')))
    body = ParagraphStyle('Body', fontName='VN', fontSize=10.5, leading=17, spaceAfter=12)
    heading = ParagraphStyle('Heading', parent=body, fontName='VN-Bold', spaceBefore=10, keepWithNext=True)
    title = ParagraphStyle('Title', parent=heading, fontSize=15, leading=22)
    for case in cases:
        folder = root / case['case_id']
        folder.mkdir(parents=True, exist_ok=True)
        pages = case['pages']
        number = case['number']

        def frame(canvas, doc):
            width, height = A4
            canvas.saveState()
            canvas.setFillColor(colors.HexColor('#fff2d9'))
            canvas.rect(0, height - 31, width, 31, fill=1, stroke=0)
            canvas.setFillColor(colors.HexColor('#7b2517'))
            canvas.setFont('VN-Bold', 8.1)
            canvas.drawCentredString(width / 2, height - 20, WATERMARK)
            canvas.setFont('VN', 8)
            canvas.drawString(46, height - 49, number)
            canvas.drawRightString(width - 46, height - 49, 'DỮ LIỆU HƯ CẤU / NGÀY KÝ 23/11/2026')
            canvas.line(46, 49, width - 46, 49)
            canvas.setFont('VN', 7.6)
            canvas.drawCentredString(width / 2, 34, WATERMARK)
            canvas.drawCentredString(width / 2, 18, f'Trang {doc.page} / {len(pages)} • Không có chữ ký, con dấu thật')
            canvas.restoreState()

        doc = SimpleDocTemplate(str(folder / 'contract.pdf'), pagesize=A4,
                                leftMargin=46, rightMargin=46, topMargin=70, bottomMargin=65,
                                title=case['title'] + ' - SAMPLE', author='ScamShield synthetic dataset',
                                invariant=1)
        story = []
        md = [f'# {case["title"]}', f'Số: {number} | Ngày ký: 23/11/2026']
        for index, sections in enumerate(pages):
            if index:
                story.append(PageBreak())
            else:
                story.append(Paragraph(escape(case['title']), title))
            md.extend([f'<!-- PAGE {index + 1} -->', WATERMARK])
            for name, paragraphs in sections:
                story.append(Paragraph(escape(name), heading))
                md.append('## ' + name)
                for paragraph in paragraphs:
                    story.append(Paragraph(escape(paragraph), body))
                    md.append(paragraph)
            if index == len(pages) - 1:
                text = 'ĐẠI DIỆN HAI BÊN: [Ô xác nhận để trống; tài liệu giả lập]'
                story.extend([Spacer(1, 15), Paragraph(text, body)])
                md.append(text)
            md.append(WATERMARK)
        doc.build(story, onFirstPage=frame, onLaterPages=frame)
        (folder / 'contract.md').write_text('\n\n'.join(md) + '\n', encoding='utf-8')
        (folder / 'expected.json').write_text(json.dumps(case['expected'], ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Generated {len(cases)} contract bundles in {root}')
