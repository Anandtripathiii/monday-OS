from __future__ import annotations

import zlib
from pathlib import Path
from typing import Any

from docx import Document
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from pypdf import PdfReader, PdfWriter

from app.tools.registry import ExecutionContext, ToolDefinition


def _resolve_doc_path(params: dict[str, Any], ctx: ExecutionContext, default_name: str, ext: str) -> Path:
    raw = params.get("output_path")
    if raw:
        p = Path(raw)
        if not p.is_absolute():
            p = Path(ctx.workspace_root) / p
    else:
        name = params.get("filename", default_name)
        if not name.lower().endswith(ext):
            name += ext
        p = Path(ctx.workspace_root) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p.resolve()


def _build_pptx_topics(topic: str, slide_count: int, audience: str) -> list[dict[str, Any]]:
    base_sections = [
        ("Introduction & Overview", [f"What is {topic}?", f"Why it matters for {audience}", "Key goals of this session"]),
        ("Core Architecture & Concepts", ["Foundational building blocks", "How components interact", "Key terminology and models"]),
        ("Layers, Protocols & Standards", ["Layered communication model", "Standard protocols in practice", "Interoperability across systems"]),
        ("Data Flow & Mechanics", ["Step-by-step request lifecycle", "Packet/message routing", "Reliability and error control"]),
        ("Performance & Scalability", ["Latency, throughput, and bottlenecks", "Caching and load distribution", "Optimizing real-world workloads"]),
        ("Security & Privacy", ["Common threat vectors", "Encryption and authentication", "Least-privilege access controls"]),
        ("Real-World Applications", ["Industry use cases", "Everyday tools built on these principles", "Case study highlights"]),
        ("Tools, Debugging & Best Practices", ["Diagnostic utilities", "Testing and verification workflows", "Avoiding common pitfalls"]),
        ("Summary & Next Steps", ["Key takeaways", "Recommended study resources", "Questions & discussion"]),
    ]
    slides: list[dict[str, Any]] = []
    slides.append({
        "title": topic.title(),
        "subtitle": f"Prepared by MONDAY • Tailored for {audience}",
        "bullets": [],
        "notes": f"Welcome slide introducing {topic} for {audience}.",
        "is_title": True,
    })
    needed = max(1, slide_count - 1)
    for idx in range(needed):
        sec_title, bullets = base_sections[idx % len(base_sections)]
        slides.append({
            "title": sec_title if idx < len(base_sections) else f"{sec_title} (Part {idx // len(base_sections) + 1})",
            "bullets": bullets,
            "notes": f"Explain {sec_title} clearly with practical examples suited for {audience}.",
            "is_title": False,
        })
    return slides[:slide_count]


def _write_minimal_pdf(path: Path, title: str, lines: list[str]) -> None:
    """Write a standards-compliant multi-line text PDF using pure Python + pypdf verification."""
    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    safe_lines = [title, ""] + lines
    stream_cmds = ["BT", "/F1 16 Tf", "50 760 Td", f"({esc(safe_lines[0])}) Tj", "/F1 11 Tf", "0 -24 Td"]
    y_used = 0
    for line in safe_lines[1:]:
        # Wrap long lines cleanly
        chunk = line[:92]
        stream_cmds.append(f"({esc(chunk)}) Tj")
        stream_cmds.append("0 -16 Td")
        y_used += 16
        if y_used > 640:
            break
    stream_cmds.append("ET")
    content_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")

    objs: list[bytes] = []
    objs.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    objs.append(b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n")
    objs.append(
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
    )
    objs.append(
        f"4 0 obj << /Length {len(content_bytes)} >> stream\n".encode("ascii")
        + content_bytes
        + b"\nendstream endobj\n"
    )
    objs.append(b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")

    pdf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for obj in objs:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(bytes(pdf))


async def create_presentation(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    topic = params.get("topic", "Computer Networks")
    slide_count = max(2, min(25, int(params.get("slide_count", 9))))
    audience = params.get("audience", "college students")
    also_pdf = bool(params.get("also_pdf", False))
    out_path = _resolve_doc_path(params, ctx, f"{topic.replace(' ', '_')}.pptx", ".pptx")

    await ctx.progress(1, 3, f"Structuring {slide_count} slides for {topic}")
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    slide_specs = params.get("slides") or _build_pptx_topics(topic, slide_count, audience)
    await ctx.progress(2, 3, "Generating slides, layouts, and speaker notes")

    pdf_lines: list[str] = [f"Audience: {audience}", ""]
    for idx, spec in enumerate(slide_specs, start=1):
        if spec.get("is_title"):
            slide = prs.slides.add_slide(prs.slide_layouts[0])
            slide.shapes.title.text = spec["title"]
            if len(slide.placeholders) > 1:
                slide.placeholders[1].text = spec.get("subtitle", "")
        else:
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            title_shape = slide.shapes.title
            title_shape.text = spec["title"]
            for p in title_shape.text_frame.paragraphs:
                p.font.color.rgb = RGBColor(0x31, 0x5C, 0x55)
                p.font.bold = True
                p.font.size = Pt(28)

            body = slide.placeholders[1].text_frame
            body.clear()
            for b_idx, bullet in enumerate(spec.get("bullets", [])):
                p = body.paragraphs[0] if b_idx == 0 else body.add_paragraph()
                p.text = f"• {bullet}"
                p.font.size = Pt(18)
                p.font.color.rgb = RGBColor(0x18, 0x25, 0x22)
                p.space_after = Pt(10)

        if spec.get("notes"):
            slide.notes_slide.notes_text_frame.text = spec["notes"]

        pdf_lines.append(f"Slide {idx}: {spec['title']}")
        for b in spec.get("bullets", []):
            pdf_lines.append(f"  - {b}")

    prs.save(out_path)
    result: dict[str, Any] = {
        "file_path": str(out_path),
        "slide_count": len(prs.slides),
        "topic": topic,
        "audience": audience,
    }

    if also_pdf:
        pdf_path = out_path.with_suffix(".pdf")
        _write_minimal_pdf(pdf_path, topic, pdf_lines)
        result["pdf_path"] = str(pdf_path)

    await ctx.progress(3, 3, f"Saved presentation ({len(prs.slides)} slides)")
    return result


async def verify_presentation(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    path = Path(result["file_path"])
    if not path.exists() or path.stat().st_size == 0:
        return {"verified": False, "reason": "PPTX file missing"}
    prs = Presentation(path)
    expected = int(result["slide_count"])
    actual = len(prs.slides)
    if actual != expected:
        return {"verified": False, "reason": f"Expected {expected} slides, found {actual}"}
    pdf_verified = None
    if result.get("pdf_path"):
        pdf_p = Path(result["pdf_path"])
        reader = PdfReader(str(pdf_p))
        pdf_verified = len(reader.pages) >= 1
        if not pdf_verified:
            return {"verified": False, "reason": "Companion PDF has 0 pages"}
    return {
        "verified": True,
        "file_path": str(path),
        "slide_count": actual,
        "pdf_verified": pdf_verified,
    }


async def create_word_document(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    title = params.get("title", "MONDAY Document")
    sections = params.get("sections") or [
        {"heading": "Overview", "body": params.get("content", "Prepared automatically by MONDAY.")},
    ]
    out_path = _resolve_doc_path(params, ctx, f"{title.replace(' ', '_')}.docx", ".docx")
    await ctx.progress(1, 2, f"Drafting Word document: {title}")

    doc = Document()
    doc.add_heading(title, level=0)
    for sec in sections:
        if sec.get("heading"):
            doc.add_heading(sec["heading"], level=1)
        if sec.get("body"):
            doc.add_paragraph(sec["body"])
        for bullet in sec.get("bullets", []):
            doc.add_paragraph(bullet, style="List Bullet")

    doc.save(out_path)
    await ctx.progress(2, 2, f"Saved {out_path.name}")
    return {"file_path": str(out_path), "title": title, "section_count": len(sections)}


async def verify_word_document(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    path = Path(result["file_path"])
    if not path.exists() or path.stat().st_size == 0:
        return {"verified": False, "reason": "DOCX file missing"}
    doc = Document(path)
    return {"verified": True, "file_path": str(path), "paragraphs": len(doc.paragraphs)}


async def process_pdf(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    action = params.get("action", "create")
    if action == "extract":
        src = Path(params["source_path"]).resolve()
        reader = PdfReader(str(src))
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
        return {"action": "extract", "source_path": str(src), "pages": len(reader.pages), "text": text[:8000]}

    if action == "merge":
        writer = PdfWriter()
        for src in params.get("source_paths", []):
            reader = PdfReader(str(Path(src).resolve()))
            for page in reader.pages:
                writer.add_page(page)
        out_path = _resolve_doc_path(params, ctx, "Merged_Document.pdf", ".pdf")
        with out_path.open("wb") as f:
            writer.write(f)
        return {"action": "merge", "file_path": str(out_path), "pages": len(writer.pages)}

    title = params.get("title", "MONDAY Document")
    lines = params.get("lines") or [params.get("content", "Generated by MONDAY.")]
    out_path = _resolve_doc_path(params, ctx, f"{title.replace(' ', '_')}.pdf", ".pdf")
    _write_minimal_pdf(out_path, title, lines)
    return {"action": "create", "file_path": str(out_path), "pages": 1}


async def verify_pdf(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if result.get("action") == "extract":
        return {"verified": True, "pages": result["pages"]}
    path = Path(result["file_path"])
    if not path.exists() or path.stat().st_size == 0:
        return {"verified": False, "reason": "PDF file missing"}
    reader = PdfReader(str(path))
    return {"verified": len(reader.pages) >= 1, "file_path": str(path), "pages": len(reader.pages)}


def build_document_tools() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="documents.create_presentation",
            description="Create a real editable PowerPoint (.pptx) presentation with optional companion PDF.",
            input_schema={"type": "object", "properties": {"topic": {"type": "string"}, "slide_count": {"type": "integer"}, "audience": {"type": "string"}, "also_pdf": {"type": "boolean"}}},
            output_schema={"type": "object", "properties": {"file_path": {"type": "string"}, "slide_count": {"type": "integer"}}},
            required_permissions=[{"capability": "documents.create", "access_level": "write", "path_scoped": "true", "reason": "Save your PowerPoint presentation in the selected folder"}],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="medium",
            timeout_sec=60,
            cancellation_behavior="safe_abort",
            verification_method="Re-open .pptx with python-pptx and verify slide count",
            retry_policy={"max_retries": 1},
            handler=create_presentation,
            verifier=verify_presentation,
            scope_resolver=lambda p, c: str(_resolve_doc_path(p, c, "Presentation.pptx", ".pptx").parent),
        ),
        ToolDefinition(
            name="documents.create_word",
            description="Create a real editable Word (.docx) document.",
            input_schema={"type": "object", "properties": {"title": {"type": "string"}, "content": {"type": "string"}, "sections": {"type": "array"}}},
            output_schema={"type": "object", "properties": {"file_path": {"type": "string"}}},
            required_permissions=[{"capability": "documents.create", "access_level": "write", "path_scoped": "true", "reason": "Save your Word document in the selected folder"}],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="medium",
            timeout_sec=45,
            cancellation_behavior="safe_abort",
            verification_method="Re-open .docx with python-docx and verify paragraphs",
            retry_policy={"max_retries": 1},
            handler=create_word_document,
            verifier=verify_word_document,
            scope_resolver=lambda p, c: str(_resolve_doc_path(p, c, "Document.docx", ".docx").parent),
        ),
        ToolDefinition(
            name="documents.pdf",
            description="Create, merge, or extract text from PDF documents.",
            input_schema={"type": "object", "properties": {"action": {"type": "string"}, "title": {"type": "string"}, "content": {"type": "string"}}},
            output_schema={"type": "object", "properties": {"file_path": {"type": "string"}, "pages": {"type": "integer"}}},
            required_permissions=[{"capability": "documents.create", "access_level": "write", "path_scoped": "true", "reason": "Read or create PDF files in the selected folder"}],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="medium",
            timeout_sec=45,
            cancellation_behavior="safe_abort",
            verification_method="Validate PDF readability and page count via pypdf",
            retry_policy={"max_retries": 1},
            handler=process_pdf,
            verifier=verify_pdf,
            scope_resolver=lambda p, c: str(_resolve_doc_path(p, c, "Document.pdf", ".pdf").parent),
        ),
    ]
