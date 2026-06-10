import datetime
import random

def generate_job_id(counter: int = None) -> str:
    """
    Generates a unique Job ID in the format JH-YYYYMMDD-XXXX.
    If counter is provided, it uses it as the sequential suffix (e.g., 0001).
    Otherwise, it uses a random 4-digit number.
    """
    today_str = datetime.date.today().strftime('%Y%m%d')
    if counter is not None:
        suffix = f"{counter:04d}"
    else:
        suffix = f"{random.randint(1000, 9999)}"
    return f"JH-{today_str}-{suffix}"
