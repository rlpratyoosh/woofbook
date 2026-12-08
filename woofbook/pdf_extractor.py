import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

import pypdfium2 as pdfium

LIGATURE_REPLACEMENTS = {
    "ﬁ": "fi",
    "ﬂ": "fl",
    "ﬀ": "ff",
    "ﬃ": "ffi",
    "ﬄ": "ffl",
    "’": "'",
    "‘": "'",
    "“": '"',
    "”": '"',
    "—": " -- ",
    "–": "-",
    "…": "...",
}

STANDALONE_PAGE_NUMBER_PATTERN = re.compile(r"^[-–—\[\(]?\s*\d+\s*[-–—\]\)]?$")
HYPHENATED_LINE_BREAK_PATTERN = re.compile(r"(\b[a-zA-Z]{2,})-\s+([a-zA-Z]{2,}\b)")
WHITESPACE_NORMALIZATION_PATTERN = re.compile(r"\s+")

# Rejoin line-wrapped words across single newlines without crossing paragraph boundaries (\n\n)
# or stripping hyphens from multi-hyphen chains (end-of-\nline) / proper compounds (Franco-\nPrussian).
_LINE_WRAP_LOWER_HYPHEN_PATTERN = re.compile(
    r"(?<![A-Za-z]-)\b([A-Za-z]{2,})[-‐]\r?\n[^\S\r\n]*([a-z]{2,}\b)"
)
_LINE_WRAP_UPPER_HYPHEN_PATTERN = re.compile(
    r"(?<![A-Za-z]-)\b([A-Z]{2,})[-‐]\r?\n[^\S\r\n]*([A-Z]{2,}\b)"
)
_COMPOUND_LINE_WRAP_PATTERN = re.compile(
    r"([A-Za-z0-9])([-‐])\r?\n[^\S\r\n]*([A-Za-z0-9])"
)
_SOFT_HYPHEN_BREAK_PATTERN = re.compile(r"\u00ad\r?\n[^\S\r\n]*")

CHAPTER_HEADING_PATTERN = re.compile(
    r"^(?:"
    r"(?:\d+[\.\)]\s*)?(?:chapter|book|part|act|section)\s+(?:[0-9]+|[ivxlcdm]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)"
    r"|(?:prologue|epilogue|introduction|preface|foreword|afterword|conclusion)"
    r")\b.*$",
    re.IGNORECASE,
)


@dataclass
class Chapter:
    title: str
    index: int
    start_page: int
    end_page: int
    paragraphs: List[str] = field(default_factory=list)

    @property
    def total_words(self) -> int:
        return sum(len(paragraph.split()) for paragraph in self.paragraphs)

    @property
    def total_chars(self) -> int:
        return sum(len(paragraph) for paragraph in self.paragraphs)


@dataclass
class _DetectedBookSection:
    start_page: int
    end_page: int
    title: str
    paragraphs: List[str]


class PDFExtractor:
    CHAPTER_HEADING_PATTERN = CHAPTER_HEADING_PATTERN
    CHAPTER_REGEX = CHAPTER_HEADING_PATTERN

    def __init__(self, pdf_path: str | Path):
        self.pdf_path = Path(pdf_path).resolve()
        if not self.pdf_path.exists():
            raise FileNotFoundError(f"PDF file not found: {self.pdf_path}")

    @staticmethod
    def dehyphenate_line_breaks(raw_text: str) -> str:
        """Rejoin words hyphenated across line wraps without mangling compound hyphens or paragraph breaks."""
        text = _SOFT_HYPHEN_BREAK_PATTERN.sub("", raw_text).replace("\u00ad", "")
        text = _LINE_WRAP_LOWER_HYPHEN_PATTERN.sub(r"\1\2", text)
        text = _LINE_WRAP_UPPER_HYPHEN_PATTERN.sub(r"\1\2", text)
        text = _COMPOUND_LINE_WRAP_PATTERN.sub(r"\1\2\3", text)
        return text

    @staticmethod
    def _extract_textpage_layout(textpage) -> str:
        """Reconstruct lines, word spaces, and paragraph breaks from PDFium character boxes."""
        char_count = textpage.count_chars()
        if char_count <= 0:
            return ""

        page_chars = textpage.get_text_range()
        lines: List[Tuple[float, float, str]] = []
        current_chars: List[str] = []
        current_y_values: List[float] = []
        current_heights: List[float] = []
        prev_right: Optional[float] = None
        prev_char: Optional[str] = None
        height_sum = 0.0
        height_count = 0

        def flush_line() -> None:
            nonlocal current_chars, current_y_values, current_heights, prev_right, prev_char, height_sum, height_count
            if current_chars:
                line_text = "".join(current_chars).strip()
                if line_text:
                    lines.append(
                        (
                            statistics.median(current_y_values),
                            statistics.median(current_heights),
                            line_text,
                        )
                    )
            current_chars = []
            current_y_values = []
            current_heights = []
            prev_right = None
            prev_char = None
            height_sum = 0.0
            height_count = 0

        for char_index, character in enumerate(page_chars):
            if character in ("\r", "\n"):
                flush_line()
                continue

            left, bottom, right, top = textpage.get_charbox(char_index)
            box_width = right - left
            box_height = top - bottom
            if character == " " or (box_width <= 0 and box_height <= 0):
                if current_chars and current_chars[-1] != " ":
                    current_chars.append(" ")
                prev_char = character
                continue

            glyph_height = max(box_height, 1.0)
            if not current_y_values:
                current_y_values.append(bottom)
                current_heights.append(glyph_height)
                height_sum += glyph_height
                height_count += 1
            else:
                avg_height = height_sum / height_count
                if abs(bottom - current_y_values[-1]) > max(glyph_height, avg_height) * 0.85:
                    flush_line()
                    current_y_values.append(bottom)
                    current_heights.append(glyph_height)
                    height_sum += glyph_height
                    height_count += 1
                else:
                    current_y_values.append(bottom)
                    current_heights.append(glyph_height)
                    height_sum += glyph_height
                    height_count += 1

            if (
                prev_right is not None
                and prev_char != " "
                and current_chars
                and current_chars[-1] != " "
            ):
                ref_height = max(glyph_height, height_sum / height_count)
                horizontal_gap = left - prev_right
                if horizontal_gap > ref_height * 0.28:
                    current_chars.append(" ")

            current_chars.append(character)
            prev_right = right
            prev_char = character

        flush_line()

        if not lines:
            return ""

        positive_gaps = [
            lines[idx - 1][0] - lines[idx][0]
            for idx in range(1, len(lines))
            if lines[idx - 1][0] - lines[idx][0] > 0
        ]
        # Filter out large paragraph/section gaps when estimating normal line leading.
        typical_heights = [line[1] for line in lines]
        median_font_height = statistics.median(typical_heights) if typical_heights else 8.0
        normal_line_gaps = [g for g in positive_gaps if g <= median_font_height * 3.0]
        baseline_leading = (
            statistics.median(normal_line_gaps)
            if normal_line_gaps
            else (median_font_height * 1.8)
        )

        output_lines = [lines[0][2]]
        for idx in range(1, len(lines)):
            vertical_gap = lines[idx - 1][0] - lines[idx][0]
            if vertical_gap > max(baseline_leading * 1.35, lines[idx][1] * 2.2):
                output_lines.append("")
            output_lines.append(lines[idx][2])

        return "\n".join(output_lines)

    def get_metadata(self) -> dict:
        metadata = {
            "title": self.pdf_path.stem.replace("_", " ").title(),
            "author": "Unknown Author",
            "pages": 0,
        }

        pdf_document = pdfium.PdfDocument(str(self.pdf_path))
        try:
            metadata["pages"] = len(pdf_document)
            raw_metadata = pdf_document.get_metadata_dict() or {}
            pdf_title = (raw_metadata.get("Title") or "").strip()
            pdf_author = (raw_metadata.get("Author") or "").strip()
            if pdf_title:
                metadata["title"] = pdf_title
            if pdf_author:
                metadata["author"] = pdf_author
        finally:
            pdf_document.close()

        return metadata

    def extract_raw_pages(
        self, start_page: int = 1, end_page: Optional[int] = None
    ) -> List[Tuple[int, str]]:
        pdf_document = pdfium.PdfDocument(str(self.pdf_path))
        try:
            total_pages = len(pdf_document)
            if total_pages == 0:
                return []

            effective_start = max(1, start_page)
            effective_end = total_pages if end_page is None else min(end_page, total_pages)
            if effective_start > effective_end:
                return []

            extracted_pages: List[Tuple[int, str]] = []
            for page_number in range(effective_start, effective_end + 1):
                page = pdf_document[page_number - 1]
                textpage = None
                try:
                    textpage = page.get_textpage()
                    raw_page_text = self._extract_textpage_layout(textpage)
                    dehyphenated_page_text = self.dehyphenate_line_breaks(raw_page_text)
                    extracted_pages.append((page_number, dehyphenated_page_text))
                finally:
                    if textpage is not None:
                        textpage.close()
                    page.close()

            return extracted_pages
        finally:
            pdf_document.close()

    @classmethod
    def clean_text(cls, raw_text: str) -> str:
        cleaned_text = cls.dehyphenate_line_breaks(raw_text.replace("\r\n", "\n").replace("\r", "\n"))
        for ligature, replacement in LIGATURE_REPLACEMENTS.items():
            cleaned_text = cleaned_text.replace(ligature, replacement)

        filtered_lines = []
        for line in cleaned_text.splitlines():
            stripped_line = line.strip()
            if STANDALONE_PAGE_NUMBER_PATTERN.match(stripped_line):
                continue
            filtered_lines.append(line)

        cleaned_paragraphs = []
        accumulated_paragraph_lines = []

        def commit_current_paragraph():
            nonlocal accumulated_paragraph_lines
            if accumulated_paragraph_lines:
                merged_line_text = " ".join(accumulated_paragraph_lines)
                dehyphenated_text = HYPHENATED_LINE_BREAK_PATTERN.sub(r"\1\2", merged_line_text)
                normalized_text = WHITESPACE_NORMALIZATION_PATTERN.sub(" ", dehyphenated_text).strip()
                if normalized_text:
                    cleaned_paragraphs.append(normalized_text)
                accumulated_paragraph_lines = []

        for line in filtered_lines:
            stripped_line = line.strip()
            if not stripped_line:
                commit_current_paragraph()
            elif cls.CHAPTER_HEADING_PATTERN.match(stripped_line):
                commit_current_paragraph()
                cleaned_heading = WHITESPACE_NORMALIZATION_PATTERN.sub(" ", stripped_line).strip()
                cleaned_paragraphs.append(cleaned_heading)
            else:
                accumulated_paragraph_lines.append(stripped_line)

        commit_current_paragraph()
        return "\n\n".join(cleaned_paragraphs)

    def extract_chapters(
        self, start_page: int = 1, end_page: Optional[int] = None
    ) -> List[Chapter]:
        raw_pages = self.extract_raw_pages(start_page, end_page)

        detected_sections: List[_DetectedBookSection] = []
        current_title = None
        current_start_page = start_page
        current_paragraphs = []

        for page_number, raw_content in raw_pages:
            cleaned_content = self.clean_text(raw_content)
            if not cleaned_content.strip():
                continue

            page_paragraphs = [
                paragraph.strip()
                for paragraph in cleaned_content.split("\n\n")
                if paragraph.strip()
            ]

            for paragraph in page_paragraphs:
                first_line = paragraph.splitlines()[0].strip()
                if len(first_line) < 120 and self.CHAPTER_HEADING_PATTERN.match(first_line):
                    if current_paragraphs:
                        section_title = current_title or (
                            f"Chapter {len(detected_sections) + 1}"
                            if detected_sections
                            else "Opening / Front Matter"
                        )
                        detected_sections.append(
                            _DetectedBookSection(
                                start_page=current_start_page,
                                end_page=page_number - 1,
                                title=section_title,
                                paragraphs=current_paragraphs,
                            )
                        )
                        current_paragraphs = []
                    current_title = first_line
                    current_start_page = page_number
                    remaining_text = paragraph[len(first_line):].strip()
                    if remaining_text:
                        current_paragraphs.append(remaining_text)
                else:
                    current_paragraphs.append(paragraph)

        if current_paragraphs:
            section_title = current_title or (
                f"Chapter {len(detected_sections) + 1}"
                if detected_sections
                else "Full Book"
            )
            detected_sections.append(
                _DetectedBookSection(
                    start_page=current_start_page,
                    end_page=raw_pages[-1][0],
                    title=section_title,
                    paragraphs=current_paragraphs,
                )
            )

        if not detected_sections:
            return []

        if len(detected_sections) == 1 and detected_sections[0].title == "Full Book":
            single_section = detected_sections[0]
            total_pages = single_section.end_page - single_section.start_page + 1
            if total_pages > 25:
                pages_per_chunk = 15
                estimated_chunks = (total_pages + pages_per_chunk - 1) // pages_per_chunk
                paragraphs_per_chunk = max(1, len(single_section.paragraphs) // estimated_chunks)
                chapters = []
                chunk_index = 1
                for offset in range(0, len(single_section.paragraphs), paragraphs_per_chunk):
                    chunk_paragraphs = single_section.paragraphs[offset : offset + paragraphs_per_chunk]
                    chunk_start_page = single_section.start_page + (
                        offset // max(1, len(single_section.paragraphs) // total_pages)
                    )
                    chunk_end_page = min(single_section.end_page, chunk_start_page + pages_per_chunk - 1)
                    chapters.append(
                        Chapter(
                            title=f"Section {chunk_index} (Pages {chunk_start_page}-{chunk_end_page})",
                            index=chunk_index,
                            start_page=chunk_start_page,
                            end_page=chunk_end_page,
                            paragraphs=chunk_paragraphs,
                        )
                    )
                    chunk_index += 1
                return chapters

        chapters = []
        for chapter_index, section in enumerate(detected_sections, start=1):
            chapters.append(
                Chapter(
                    title=section.title,
                    index=chapter_index,
                    start_page=section.start_page,
                    end_page=max(section.start_page, section.end_page),
                    paragraphs=section.paragraphs,
                )
            )

        return chapters
