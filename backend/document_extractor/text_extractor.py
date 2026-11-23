from io import BytesIO
from pathlib import Path
import re
import unicodedata

import pymupdf
import pymupdf4llm
from docx import Document
from docx.document import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

_LIST_ITEM_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_HR_RE = re.compile(r"^(?:[-*_]\s*){3,}$")
_TABLE_SEP_CELL_RE = re.compile(r"^:?-{2,}:?$")


class TextExtractor:
    SUPPORTED_EXTENSIONS = {".pdf", ".docx"}

    def extract(self, file_path: str | Path) -> str:
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        ext = path.suffix.lower()
        if ext == ".pdf":
            with pymupdf.open(path) as doc:
                return self._extract_pdf(doc)
        if ext == ".docx":
            return self._extract_docx(Document(str(path)))

        raise ValueError(
            f"Unsupported file format: {ext}. Supported: {', '.join(sorted(self.SUPPORTED_EXTENSIONS))}"
        )

    def extract_bytes(self, data: bytes, filename: str) -> str:
        ext = Path(filename).suffix.lower()
        if ext == ".pdf":
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                return self._extract_pdf(doc)
        if ext == ".docx":
            return self._extract_docx(Document(BytesIO(data)))

        raise ValueError(
            f"Unsupported file format: {ext}. Supported: {', '.join(sorted(self.SUPPORTED_EXTENSIONS))}"
        )

    def _extract_pdf(self, doc: pymupdf.Document) -> str:
        raw_md = pymupdf4llm.to_markdown(
            doc,
            write_images=False,
            embed_images=False,
        )
        return self._clean_markdown(raw_md)

    def _extract_docx(self, doc: DocxDocument) -> str:
        blocks: list[str] = []

        for child in doc.element.body.iterchildren():
            if child.tag.endswith("}p"):
                formatted = self._format_paragraph(Paragraph(child, doc))
                if formatted:
                    blocks.append(formatted)
            elif child.tag.endswith("}tbl"):
                formatted = self._format_table(Table(child, doc))
                if formatted:
                    blocks.append(formatted)

        return self._clean_markdown("\n\n".join(blocks))

    @classmethod
    def _clean_markdown(cls, text: str) -> str:
        text = unicodedata.normalize("NFC", text)
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
        text = re.sub(r"[\u200b\u200c\u200d\ufeff\u00ad]", "", text)
        text = re.sub(r"<!--\s*(?:Start|End) of picture text\s*-->", "", text, flags=re.IGNORECASE)
        text = re.sub(r"</?(?:sup|sub)>", "", text, flags=re.IGNORECASE)
        text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"(?<=[^\W\d_])-\n(?=[^\W\d_])", "", text)

        out: list[str] = []
        buffer: list[str] = []
        in_code_block = False

        def flush() -> None:
            if not buffer:
                return
            joined = cls._strip_inline_formatting(" ".join(buffer))
            if joined:
                out.append(joined)
            buffer.clear()

        for raw_line in text.splitlines():
            line = raw_line.strip()

            if line.startswith("```"):
                flush()
                in_code_block = not in_code_block
                out.append(line)
                continue

            if in_code_block:
                out.append(raw_line.rstrip())
                continue

            if not line:
                flush()
                if out and out[-1] != "":
                    out.append("")
                continue

            if _HR_RE.match(line):
                flush()
                continue

            if line.startswith("|") and line.endswith("|"):
                flush()
                compact_row = cls._compact_table_row(line)
                if compact_row:
                    out.append(compact_row)
                continue

            if line.startswith("#") or line.startswith(">"):
                flush()
                cleaned_line = cls._strip_inline_formatting(line)
                if cleaned_line:
                    out.append(cleaned_line)
                continue

            if _LIST_ITEM_RE.match(line):
                flush()
                buffer.append(line)
                continue

            buffer.append(line)

        flush()

        cleaned = "\n".join(out)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    @staticmethod
    def _strip_inline_formatting(text: str) -> str:
        text = re.sub(r"\*\*([^*\n]+?)\*\*", r"\1", text)
        text = re.sub(r"(?<!\w)__([^_\n]+?)__(?!\w)", r"\1", text)
        text = re.sub(r"(?<!\*)\*(?!\s)([^*\n]+?)(?<!\s)\*(?!\*)", r"\1", text)
        text = re.sub(r"(?<!\w)_([^_\n]+?)_(?!\w)", r"\1", text)
        text = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", text)
        text = re.sub(r"\s+([,.;:!?])", r"\1", text)
        text = re.sub(r"([,;:])([^\W\d_])", r"\1 \2", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        return text.strip()

    @classmethod
    def _compact_table_row(cls, line: str) -> str:
        raw_cells = re.split(r"(?<!\\)\|", line.strip("|"))
        cells = [cls._strip_inline_formatting(" ".join(cell.split())) for cell in raw_cells]
        if not any(cells):
            return ""
        if all(not c or _TABLE_SEP_CELL_RE.match(c) for c in cells):
            return "|" + "|".join("---" for _ in cells) + "|"
        return "| " + " | ".join(cells) + " |"

    @staticmethod
    def _format_paragraph(paragraph: Paragraph) -> str:
        text = " ".join(paragraph.text.split())
        if not text:
            return ""

        style_name = paragraph.style.name if paragraph.style else ""
        if style_name == "Title":
            return f"# {text}"
        if style_name.startswith("Heading "):
            level_str = style_name.removeprefix("Heading ").strip()
            if level_str.isdigit():
                level = min(max(int(level_str), 1), 6)
                return f"{'#' * level} {text}"
        if "List" in style_name:
            return f"- {text}"

        return text

    @staticmethod
    def _format_table(table: Table) -> str:
        rows: list[list[str]] = []
        for row in table.rows:
            cells = [
                " ".join(cell.text.split()).replace("|", "\\|")
                for cell in row.cells
            ]
            if any(cells):
                rows.append(cells)

        if not rows:
            return ""

        col_count = max(len(r) for r in rows)
        normalized = [r + [""] * (col_count - len(r)) for r in rows]

        header = "| " + " | ".join(normalized[0]) + " |"
        separator = "|" + "|".join(["---"] * col_count) + "|"
        body = ["| " + " | ".join(r) + " |" for r in normalized[1:]]
        return "\n".join([header, separator, *body])
