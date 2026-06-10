import re
import ollama
from src.utils.logger import logger

class OllamaClient:
    def __init__(self, config: dict):
        self.base_url = config['llm']['base_url']
        self.model_fast = config['llm']['model_fast']      # e.g., qwen2.5:3b
        self.model_quality = config['llm']['model_quality'] # e.g., qwen2.5:7b
        self.client = ollama.Client(host=self.base_url)

    def test_connection(self) -> bool:
        """Tests connection to Ollama and checks if models are available."""
        try:
            # Try to list models
            models_list = self.client.list()
            available_models = [m['model'] for m in models_list.get('models', [])]
            logger.info(f"Ollama connected successfully. Available models: {available_models}")
            
            # Check fast model
            if self.model_fast not in available_models and f"{self.model_fast}:latest" not in available_models:
                logger.warning(f"Fast model '{self.model_fast}' might not be pulled. Run 'ollama pull {self.model_fast}'")
            
            # Check quality model
            if self.model_quality not in available_models and f"{self.model_quality}:latest" not in available_models:
                logger.warning(f"Quality model '{self.model_quality}' might not be pulled. Run 'ollama pull {self.model_quality}'")
                
            return True
        except Exception as e:
            logger.error(f"Ollama connection failed: {e}")
            return False

    def _parse_score(self, response_text: str) -> float:
        """Parses the score from the Ollama response text with high resilience."""
        text = response_text.strip().lower()
        
        # 1. Look for percentage format (e.g. "85%", "8.5 percent", "85 percent")
        pct_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", text)
        if pct_match:
            try:
                val = float(pct_match.group(1))
                return max(0.0, min(1.0, val / 100.0))
            except ValueError:
                pass

        # 2. Look for fraction format (e.g. "8.5/10", "8.5 out of 10", "85/100", "0.85 out of 1.0")
        frac_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:\/|out\s+of)\s*(\d+(?:\.\d+)?)", text)
        if frac_match:
            try:
                num = float(frac_match.group(1))
                den = float(frac_match.group(2))
                if den > 0:
                    return max(0.0, min(1.0, num / den))
            except ValueError:
                pass

        # 3. Look for standalone float values (e.g. "0.85", "0.5")
        float_matches = re.findall(r"\d+\.\d+", text)
        for val_str in float_matches:
            try:
                val = float(val_str)
                if 0.0 <= val <= 1.0:
                    return val
                # Handle cases like "8.5" returned (implied out of 10)
                if 1.0 < val <= 10.0:
                    return val / 10.0
            except ValueError:
                pass

        # 4. Fallback to extracting first single integer 0 or 1
        int_matches = re.findall(r"\b(0|1)\b", text)
        if int_matches:
            try:
                return float(int_matches[0])
            except ValueError:
                pass

        # 5. Last resort regex search
        match = re.search(r"(0\.\d+|1\.0|1|0)", text)
        if match:
            return float(match.group(1))
            
        raise ValueError("No valid score format found in response")

    def score_job_match(self, cv_text: str, job_description: str) -> float:
        """Uses the fast model to score the match between CV and Job Description (0.0 to 1.0)."""
        prompt = f"""
You are an expert technical recruiter. Analyze the following CV and Job Description.
Evaluate how well the candidate's skills, experience, and education match the job requirements.

Provide a match score between 0.0 (no match) and 1.0 (perfect match).
Your response must contain ONLY the decimal number (e.g., 0.85). Do not write any other explanation or text.

CV:
{cv_text[:3000]}

JOB DESCRIPTION:
{job_description[:3000]}

Match Score:
"""
        try:
            logger.debug(f"Scoring job match using model: {self.model_fast}")
            response = self.client.generate(
                model=self.model_fast,
                prompt=prompt,
                options={"temperature": 0.1, "num_predict": 100}
            )
            response_text = response.get('response', '').strip()
            logger.debug(f"Ollama raw response for score: '{response_text}'")
            
            score = self._parse_score(response_text)
            logger.info(f"Calculated match score: {score}")
            return score
        except Exception as e:
            logger.error(f"Failed to score job match or parse response: {e}")
            return 0.5

    def generate_cover_letter(self, context: dict) -> str:
        """Uses the quality model to generate a tailored cover letter."""
        language = context.get('language', 'id')
        lang_str = "Indonesian" if language == 'id' else "English"
        
        prompt = f"""
You are a professional cover letter writer. Write a cover letter based on the following instructions:

INSTRUCTIONS:
1. Write a cover letter for the position of "{context.get('position')}" at "{context.get('company')}".
2. Language: Write in {lang_str}.
3. Tone: Professional, polite, and enthusiastic.
4. Length: 3 to 4 paragraphs.
5. Job Source: You MUST state that you found the job on "{context.get('source_platform')}".
6. CV Context: ONLY use information from the candidate's CV below. Do NOT invent achievements or details. Highlight skills and experiences that are highly relevant to the Job Description.

APPLICANT CV:
{context.get('cv_text')}

JOB DESCRIPTION:
{context.get('job_description')}

COMPANY & JOB INFO:
Company Name: {context.get('company')}
Position: {context.get('position')}
Job Source: {context.get('source_platform')}

OUTPUT FORMAT:
[Tempat/City, Tanggal/Date]
[Salam Pembuka / Salutation]
[Paragraf 1: Introduction, target position, and where you found the job listing]
[Paragraf 2: Why you are a good fit - relevant skills, projects, and experiences]
[Paragraf 3: Motivation and value you bring to the company]
[Penutup / Professional closing & signature line]
"""
        try:
            logger.info(f"Generating cover letter using model: {self.model_quality}")
            response = self.client.generate(
                model=self.model_quality,
                prompt=prompt,
                options={"temperature": 0.7, "num_predict": 1000}
            )
            return response.get('response', '').strip()
        except Exception as e:
            logger.error(f"Failed to generate cover letter: {e}")
            raise e

    def tailor_cv(self, cv_text: str, job_description: str, position: str) -> str:
        """Uses the quality model to reorganize and optimize the CV structure based on the job description."""
        prompt = f"""
You are an expert career consultant. 
Reorganize and tailor the following candidate CV to match the job description for the position of "{position}".

RULES:
1. DO NOT invent or fabricate any skills, work experiences, or certifications. Only use existing info.
2. Optimize the professional summary to highlight the candidate's fit for this specific role.
3. Re-order or emphasize technical skills and experience bullet points that directly match the job description.
4. Output the result in clean Markdown format keeping a structure similar to the original CV.

JOB DESCRIPTION:
{job_description}

ORIGINAL CV:
{cv_text}

TAILORED CV (Markdown format):
"""
        try:
            logger.info(f"Tailoring CV for position '{position}' using model: {self.model_quality}")
            response = self.client.generate(
                model=self.model_quality,
                prompt=prompt,
                options={"temperature": 0.3, "num_predict": 2000}
            )
            return response.get('response', '').strip()
        except Exception as e:
            logger.error(f"Failed to tailor CV: {e}")
            raise e
