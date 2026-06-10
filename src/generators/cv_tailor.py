import os
import datetime
from src.integrations.ollama_client import OllamaClient
from src.generators.doc_writer import save_markdown_to_docx
from src.generators.cover_letter import clean_filename
from src.utils.logger import logger

class CvTailor:
    def __init__(self, config: dict, ollama_client: OllamaClient):
        self.config = config
        self.ollama_client = ollama_client
        self.output_dir = config.get('output', {}).get('tailored_cvs_dir', 'output/tailored_cvs')
        self.format = config.get('output', {}).get('format', 'docx')

    def tailor(self, job_data: dict, cv_text: str) -> str:
        """
        Orchestrates tailoring of the CV.
        Returns the absolute file path of the generated tailored CV.
        """
        company = job_data.get('company', 'Unknown Company')
        position = job_data.get('position', 'Job Position')
        job_description = job_data.get('job_description', '')
        
        logger.info(f"Tailoring CV for '{position}' at '{company}'...")
        
        # Call LLM
        start_time = datetime.datetime.now()
        raw_output = self.ollama_client.tailor_cv(cv_text, job_description, position)
        duration = (datetime.datetime.now() - start_time).seconds
        logger.info(f"Ollama CV tailoring completed in {duration} seconds.")
        
        # Prepare output path
        today_str = datetime.date.today().strftime('%Y%m%d')
        safe_company = clean_filename(company)
        safe_position = clean_filename(position)
        
        # Output sub-directory: output/tailored_cvs/{company}_{position}_{date}
        subdir_name = f"{safe_company}_{safe_position}_{today_str}"
        output_subdir = os.path.join(self.output_dir, subdir_name)
        os.makedirs(output_subdir, exist_ok=True)
        
        file_name = f"{safe_company}_{safe_position}_{today_str}_cv.{self.format}"
        file_path = os.path.join(output_subdir, file_name)
        
        # Save file based on format config
        if self.format.lower() in ['docx', 'pdf']:
            # For PDF, we must generate DOCX first, then convert it
            docx_file_path = file_path if self.format.lower() == 'docx' else file_path.replace(".pdf", ".docx")
            title = f"CURRICULUM VITAE - {job_data.get('name', '').upper()}"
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
            
        logger.info(f"Tailored CV saved to: {saved_path}")
        return saved_path
