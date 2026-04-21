"""
PDF parsing with Docling.
Outputs text chunks and structured tables from financial PDFs.
"""
from pathlib import Path
from docling.document_converter import DocumentConverter
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import PdfFormatOption


def get_converter() -> DocumentConverter:
    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_ocr = False          # faster; enable if scanned PDFs
    pipeline_options.do_table_structure = True
    pipeline_options.table_structure_options.do_cell_matching = True

    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)
        }
    )


def parse_pdf(pdf_path: str) -> dict:
    """
    Parse a PDF and return text chunks and table dataframes.

    Returns:
        {
            "text_chunks": [{"text": str, "page": int, "source": str}, ...],
            "tables": [pd.DataFrame, ...]
        }
    """
    converter = get_converter()
    result = converter.convert(pdf_path)
    doc = result.document

    source = str(pdf_path)
    text_chunks = []
    tables = []

    for element, _level in doc.iterate_items():
        element_type = type(element).__name__

        if element_type == "TextItem":
            page = element.prov[0].page_no if element.prov else 0
            text_chunks.append({
                "text": element.text,
                "page": page,
                "source": source,
            })

        elif element_type == "TableItem":
            try:
                page = element.prov[0].page_no if element.prov else 0
                md = element.export_to_markdown(doc=doc)
                if md and md.strip():
                    text_chunks.append({
                        "text": md,
                        "page": page,
                        "source": source,
                    })
                df = element.export_to_dataframe(doc=doc)
                tables.append({"df": df, "page": page, "source": source})
            except Exception:
                pass

    return {"text_chunks": text_chunks, "tables": tables}
