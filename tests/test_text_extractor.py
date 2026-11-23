import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.document_extractor.text_extractor import TextExtractor


def main() -> None:
    if len(sys.argv) > 1:
        raw_path = sys.argv[1]
    else:
        raw_path = input("Nhập đường dẫn file PDF/DOCX: ")

    file_path = raw_path.strip().strip('"').strip("'")
    extractor = TextExtractor()
    text = extractor.extract(file_path)

    print("\n=== NỘI DUNG TRÍCH XUẤT ===")
    print(text)


if __name__ == "__main__":
    main()
