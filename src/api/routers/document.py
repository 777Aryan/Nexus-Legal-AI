import io
from html import escape
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from starlette.concurrency import run_in_threadpool
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT

router = APIRouter(
    prefix="/api/document",
    tags=["document"],
)

class ExportPdfRequest(BaseModel):
    text: str
    title: str = "Legal Document"

MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 10
MAX_EXTRACTED_CHARS = 12_000


class AttachmentSummary(BaseModel):
    summary: str
    pages_read: int | None = None
    total_pages: int | None = None


class AttachmentExcerpt(BaseModel):
    text: str
    pages_read: int | None = None
    total_pages: int | None = None


@router.post("/summarize-excerpt", response_model=AttachmentSummary)
def summarize_excerpt(excerpt: AttachmentExcerpt):
    if len(excerpt.text) > MAX_EXTRACTED_CHARS:
        raise HTTPException(413, "The extracted excerpt exceeds the supported length.")
    if excerpt.pages_read is not None and (
        excerpt.total_pages is None or not 1 <= excerpt.pages_read <= min(MAX_PDF_PAGES, excerpt.total_pages)
    ):
        raise HTTPException(422, "Invalid PDF page counts.")
    return summarize_text(excerpt.text, excerpt.pages_read, excerpt.total_pages)


def summarize_text(text: str, pages_read: int | None, total_pages: int | None) -> AttachmentSummary:
    from src.api.services.local_onnx import T5_DIR, t5_generate

    text = text[:MAX_EXTRACTED_CHARS].strip()
    if not text:
        raise HTTPException(422, "No readable text found. Scanned PDFs need OCR before upload.")
    if not (T5_DIR / "decoder.onnx").is_file():
        raise HTTPException(503, "The local T5 model is not installed on this server.")
    summary = t5_generate(text)
    if not summary:
        raise HTTPException(422, "The model returned an empty summary. Try a different file.")
    return AttachmentSummary(summary=summary, pages_read=pages_read, total_pages=total_pages)


def summarize_attachment(data: bytes | bytearray, content_type: str) -> AttachmentSummary:
    pages_read = total_pages = None
    if content_type == "application/pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise HTTPException(422, "This PDF is password-protected. Upload an unlocked copy.")
            total_pages = len(reader.pages)
            excerpts = []
            character_count = 0
            pages_read = 0
            for page in reader.pages[:MAX_PDF_PAGES]:
                excerpt = (page.extract_text() or "").strip()[:MAX_EXTRACTED_CHARS]
                excerpts.append(excerpt)
                character_count += len(excerpt)
                pages_read += 1
                if character_count >= MAX_EXTRACTED_CHARS:
                    break
            text = "\n\n".join(excerpts)
        except (PyPdfError, ValueError, RecursionError) as error:
            raise HTTPException(422, "Could not read this PDF. Try a different file.") from error
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise HTTPException(422, "Save the text file as UTF-8 and try again.") from error
        if "\x00" in text:
            raise HTTPException(422, "This file does not appear to be plain text.")

    return summarize_text(text, pages_read, total_pages)


@router.post("/summarize-attachment", response_model=AttachmentSummary)
async def upload_and_summarize(request: Request):
    content_type = request.headers.get("content-type", "").partition(";")[0].lower()
    if content_type not in {"application/pdf", "text/plain"}:
        raise HTTPException(415, "Choose a PDF or UTF-8 text file.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_ATTACHMENT_BYTES:
            raise HTTPException(413, "Choose a file no larger than 5 MB.")
        data.extend(chunk)
    if not data:
        raise HTTPException(422, "The attached file is empty.")
    return await run_in_threadpool(summarize_attachment, data, content_type)


@router.post("/export-pdf")
async def export_pdf_endpoint(req: ExportPdfRequest):
    try:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=40,
            rightMargin=40,
            topMargin=40,
            bottomMargin=40
        )
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'TitleStyle',
            parent=styles['Heading1'],
            alignment=1,
            fontSize=15,
            leading=18,
            spaceAfter=14
        )
        body_style = ParagraphStyle(
            'BodyStyle',
            parent=styles['BodyText'],
            alignment=TA_LEFT,
            fontSize=10,
            leading=14
        )
        
        flow = []
        flow.append(Paragraph(escape(req.title), title_style))
        flow.append(Spacer(1, 10))
        
        # Split into paragraphs and escape xml entities safely
        paragraphs = req.text.rstrip().split("\n")
        for index, p in enumerate(paragraphs):
            clean_p = p.strip()
            if clean_p:
                escaped_p = escape(clean_p)
                flow.append(Paragraph(escaped_p, body_style))
                if index < len(paragraphs) - 1:
                    flow.append(Spacer(1, 4))
            else:
                flow.append(Spacer(1, 6))
                
        doc.build(flow)
        buffer.seek(0)
        pdf_bytes = buffer.getvalue()
        
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{req.title.lower().replace(" ", "_")}.pdf"'
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")
