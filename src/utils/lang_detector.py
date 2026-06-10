import re

def detect_language(text: str) -> str:
    """Detects whether a text is in Indonesian ('id') or English ('en').
    
    Uses stop-word frequency scoring, which is highly robust against hybrid
    texts (e.g. Indonesian postings containing English technical terms like 'skills' or 'requirements').
    """
    if not text:
        return "id"
        
    text = text.lower()
    words = re.findall(r"\b[a-z]+\b", text)
    
    if not words:
        return "id"
        
    id_stopwords = {
        'dan', 'yang', 'di', 'ke', 'dari', 'untuk', 'dengan', 'adalah', 'pada', 
        'sebagai', 'akan', 'bisa', 'dapat', 'atau', 'ini', 'itu', 'dalam', 'ada', 
        'tidak', 'bahwa', 'oleh', 'kami', 'saya', 'anda', 'kamu', 'loker', 
        'lowongan', 'kerja', 'persyaratan', 'kualifikasi', 'deskripsi'
    }
    
    en_stopwords = {
        'the', 'of', 'to', 'and', 'a', 'in', 'is', 'that', 'for', 'it', 'as', 
        'with', 'on', 'are', 'this', 'by', 'from', 'they', 'will', 'be', 'have',
        'candidate', 'requirements', 'responsibilities', 'experience', 'skills'
    }
    
    id_count = sum(1 for w in words if w in id_stopwords)
    en_count = sum(1 for w in words if w in en_stopwords)
    
    if id_count > 0 and id_count >= en_count:
        return 'id'
    elif en_count > 0:
        return 'en'
    else:
        # Fallback if no stopwords match (e.g. short technical titles/bullet points)
        en_tech = {'skills', 'requirements', 'experience', 'develop', 'design'}
        en_tech_count = sum(1 for w in words if w in en_tech)
        return 'en' if en_tech_count > 0 else 'id'
