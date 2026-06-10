import os
from src.generators.doc_writer import save_markdown_to_docx, convert_docx_to_pdf

def test_pdf():
    # 1. Create a dummy docx
    test_docx_path = "scratch/test_document.docx"
    test_pdf_path = "scratch/test_document.pdf"
    
    # Remove existing files if any
    for p in [test_docx_path, test_pdf_path]:
        if os.path.exists(p):
            os.remove(p)
            
    print("Creating sample DOCX file...")
    md_text = """# Heading 1
This is a paragraph with **bold** text.
- List item 1
- List item 2
"""
    save_markdown_to_docx(md_text, test_docx_path, title="Test Document Title")
    print(f"DOCX created at {test_docx_path}. Exists? {os.path.exists(test_docx_path)}")
    
    print("Attempting to convert to PDF...")
    result_path = convert_docx_to_pdf(test_docx_path)
    print(f"Result path returned: {result_path}")
    print(f"PDF exists? {os.path.exists(test_pdf_path)}")

if __name__ == "__main__":
    test_pdf()
