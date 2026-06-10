import re
import os
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from src.utils.logger import logger

def save_markdown_to_docx(md_text: str, output_path: str, title: str = None) -> str:
    """
    Parses Markdown text and saves it as a styled Word document (.docx).
    Handles headers (#, ##, ###), bullet points (- or *), and bold text (**bold**).
    Returns the absolute path of the saved file.
    """
    try:
        # Ensure output directory exists
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        doc = Document()
        
        # Configure standard page margins (1 inch on all sides)
        for section in doc.sections:
            section.top_margin = Inches(1)
            section.bottom_margin = Inches(1)
            section.left_margin = Inches(1)
            section.right_margin = Inches(1)

        # Base Normal Style configuration
        style = doc.styles['Normal']
        font = style.font
        font.name = 'Calibri'
        font.size = Pt(11)
        font.color.rgb = RGBColor(0x33, 0x33, 0x33)  # Professional charcoal gray
        
        # Add a document title header if provided
        if title:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(title)
            run.bold = True
            run.font.size = Pt(18)
            run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)  # Navy Blue
            p.paragraph_format.space_after = Pt(18)

        # Parse lines
        lines = md_text.split('\n')
        in_list = False
        
        for line in lines:
            line_strip = line.strip()
            if not line_strip:
                continue
                
            # Header 1: # Header
            if line_strip.startswith('# '):
                p = doc.add_paragraph()
                run = p.add_run(line_strip[2:])
                run.bold = True
                run.font.size = Pt(16)
                run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)  # Navy Blue
                p.paragraph_format.space_before = Pt(12)
                p.paragraph_format.space_after = Pt(6)
                in_list = False
                
            # Header 2: ## Header
            elif line_strip.startswith('## '):
                p = doc.add_paragraph()
                run = p.add_run(line_strip[3:])
                run.bold = True
                run.font.size = Pt(14)
                run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)  # Navy Blue
                p.paragraph_format.space_before = Pt(10)
                p.paragraph_format.space_after = Pt(4)
                in_list = False
                
            # Header 3: ### Header
            elif line_strip.startswith('### '):
                p = doc.add_paragraph()
                run = p.add_run(line_strip[4:])
                run.bold = True
                run.font.size = Pt(12)
                p.paragraph_format.space_before = Pt(8)
                p.paragraph_format.space_after = Pt(2)
                in_list = False
                
            # Bullet List Item: - Item or * Item
            elif line_strip.startswith('- ') or line_strip.startswith('* '):
                p = doc.add_paragraph(style='List Bullet')
                text_content = line_strip[2:]
                _add_formatted_text(p, text_content)
                p.paragraph_format.space_after = Pt(3)
                in_list = True
                
            # Regular Text Paragraph
            else:
                p = doc.add_paragraph()
                _add_formatted_text(p, line_strip)
                p.paragraph_format.space_after = Pt(6)
                in_list = False
                
        doc.save(output_path)
        logger.info(f"Successfully saved styled document to {output_path}")
        return os.path.abspath(output_path)
    except Exception as e:
        logger.error(f"Failed to generate docx file: {e}")
        raise e

def _add_formatted_text(paragraph, text: str):
    """Parses basic Markdown inline formatting (like bold **text**) and adds it to the paragraph."""
    # Split text by bold markers (**bold**)
    parts = re.split(r'(\*\*.*?\*\*)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            # Text inside bold tags
            clean_text = part[2:-2]
            run = paragraph.add_run(clean_text)
            run.bold = True
        else:
            # Standard plain text
            paragraph.add_run(part)

def convert_docx_to_pdf(docx_path: str) -> str:
    """
    Converts a DOCX file to a PDF file using docx2pdf.
    Requires Microsoft Word to be installed on Windows.
    If MS Word is not present, falls back to using LibreOffice (soffice) if available.
    If conversion fails, it returns the original DOCX path.
    """
    try:
        from docx2pdf import convert
        pdf_path = os.path.splitext(docx_path)[0] + ".pdf"
        logger.info(f"Converting DOCX to PDF: {docx_path} -> {pdf_path}")
        
        # docx2pdf convert call
        convert(docx_path, pdf_path)
        
        logger.info(f"PDF conversion successful: {pdf_path}")
        return os.path.abspath(pdf_path)
    except Exception as e:
        logger.warning(f"Failed to convert DOCX to PDF using docx2pdf (make sure MS Word is installed): {e}")
        
        # Fallback to LibreOffice
        logger.info("Attempting fallback conversion using LibreOffice...")
        soffice_paths = [
            "soffice",
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"
        ]
        
        import shutil
        soffice_bin = None
        for path in soffice_paths:
            if path == "soffice":
                if shutil.which("soffice"):
                    soffice_bin = "soffice"
                    break
            elif os.path.exists(path):
                soffice_bin = path
                break
                
        if soffice_bin:
            try:
                import subprocess
                output_dir = os.path.dirname(docx_path)
                logger.info(f"LibreOffice executable found at '{soffice_bin}'. Running conversion...")
                
                # Run headless conversion command
                result = subprocess.run(
                    [soffice_bin, "--headless", "--convert-to", "pdf", "--outdir", output_dir, docx_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=30,
                    check=False
                )
                
                pdf_path = os.path.splitext(docx_path)[0] + ".pdf"
                if os.path.exists(pdf_path):
                    logger.info(f"LibreOffice PDF conversion successful: {pdf_path}")
                    return os.path.abspath(pdf_path)
                else:
                    logger.error(f"LibreOffice conversion exited but output PDF was not found. stdout: {result.stdout}, stderr: {result.stderr}")
            except Exception as le:
                logger.error(f"LibreOffice conversion failed: {le}")
        else:
            logger.error("LibreOffice executable ('soffice') not found on system PATH or default directories.")
            
        logger.warning("All PDF conversion methods failed. Returning the original DOCX path.")
        return os.path.abspath(docx_path)
