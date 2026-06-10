import os
import re
import datetime
from src.integrations.ollama_client import OllamaClient
from src.generators.doc_writer import save_markdown_to_docx
from src.utils.logger import logger

def clean_filename(name: str) -> str:
    """Removes invalid characters for Windows filenames."""
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()

class CoverLetterGenerator:
    def __init__(self, config: dict, ollama_client: OllamaClient):
        self.config = config
        self.ollama_client = ollama_client
        self.output_dir = config.get('output', {}).get('cover_letters_dir', 'output/cover_letters')
        self.format = config.get('output', {}).get('format', 'docx')

    def generate(self, job_data: dict, cv_text: str) -> str:
        """
        Orchestrates cover letter creation.
        Returns the absolute file path of the generated cover letter.
        """
        company = job_data.get('company', 'Unknown Company')
        position = job_data.get('position', 'Job Position')
        source_platform = job_data.get('source_platform', 'Job Board')
        language = job_data.get('language', 'id')
        job_description = job_data.get('job_description', '')
        
        # Prepare Ollama prompt context
        context = {
            'company': company,
            'position': position,
            'source_platform': source_platform,
            'language': language,
            'cv_text': cv_text,
            'job_description': job_description
        }
        
        logger.info(f"Generating Cover Letter for '{position}' at '{company}'...")
        
        # Call LLM
        start_time = datetime.datetime.now()
        raw_output = self.ollama_client.generate_cover_letter(context)
        duration = (datetime.datetime.now() - start_time).seconds
        logger.info(f"Ollama generation completed in {duration} seconds.")
        
        # Prepare output path
        today_str = datetime.date.today().strftime('%Y%m%d')
        safe_company = clean_filename(company)
        safe_position = clean_filename(position)
        
        # Output sub-directory: output/cover_letters/{company}_{position}_{date}
        subdir_name = f"{safe_company}_{safe_position}_{today_str}"
        output_subdir = os.path.join(self.output_dir, subdir_name)
        os.makedirs(output_subdir, exist_ok=True)
        
        file_name = f"{safe_company}_{safe_position}_{today_str}_cover_letter.{self.format}"
        file_path = os.path.join(output_subdir, file_name)
        
        # Save file based on format config
        if self.format.lower() in ['docx', 'pdf']:
            # For PDF, we must generate DOCX first, then convert it
            docx_file_path = file_path if self.format.lower() == 'docx' else file_path.replace(".pdf", ".docx")
            title = f"SURAT LAMARAN PEKERJAAN - {position.upper()}"
            saved_path = save_markdown_to_docx(raw_output, docx_file_path, title=title)
            
            if self.format.lower() == 'pdf':
                from src.generators.doc_writer import convert_docx_to_pdf
                saved_path = convert_docx_to_pdf(docx_file_path)
                # Cleanup temporary docx if PDF conversion succeeded and returned a new path
                try:
                    if os.path.exists(docx_file_path) and docx_file_path != saved_path:
                        os.remove(docx_file_path)
                except Exception as e:
                    logger.debug(f"Failed to delete temporary docx: {e}")
        else:
            # Markdown output
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(raw_output)
            saved_path = os.path.abspath(file_path)
            
        logger.info(f"Cover letter saved to: {saved_path}")
        return saved_path
