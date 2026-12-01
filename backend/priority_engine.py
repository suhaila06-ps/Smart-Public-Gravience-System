import re
from datetime import datetime, timedelta, timezone
from typing import Tuple, Optional

# Keywords that escalate priority
CRITICAL_KEYWORDS = [
    "emergency", "accident", "fatal", "death", "collapsed", "sinkhole", "toxic",
    "poison", "live wire", "sparking", "high tension", "electrocution", "bleeding",
    "casualty", "fire", "explosion", "choked completely", "outbreak", "epidemic"
]

HIGH_KEYWORDS = [
    "danger", "hazard", "injury", "severely", "overflowing", "contamination",
    "blackout", "no water for days", "robbery", "eve-teasing", "harassment",
    "cracked", "ambulance delayed", "substandard food", "broken railing"
]

MEDIUM_KEYWORDS = [
    "pothole", "garbage", "leak", "dirty", "streetlight", "delay", "rude",
    "subsidized", "uncleaned", "unannounced", "stagnant"
]

def determine_priority(title: str, description: str, category: str) -> Tuple[str, str]:
    """
    Intelligent rule-based priority engine.
    Analyzes safety impact, urgency, severity, and service disruption.
    Returns: (priority, reason)
    """
    combined = f"{title} {description}".lower()

    # 1. Critical Checks
    for kw in CRITICAL_KEYWORDS:
        if kw in combined:
            return "Critical", f"Urgent safety/health risk detected keyword: '{kw}'"

    # Category-specific critical overrides
    if category in ["Public Safety", "Healthcare"] and any(w in combined for w in ["hospital", "assault", "wire", "collapse", "child"]):
        return "Critical", f"High-risk incident within {category}"

    # 2. High Checks
    for kw in HIGH_KEYWORDS:
        if kw in combined:
            return "High", f"Significant public impact or service disruption detected: '{kw}'"

    # 3. Medium Checks
    for kw in MEDIUM_KEYWORDS:
        if kw in combined:
            return "Medium", f"Standard public service maintenance requirement"

    # Default to Low/Medium
    return "Medium", "Standard civic complaint evaluation"

def calculate_deadline(priority: str, sla_config: dict = None) -> datetime:
    """
    Calculates resolution deadline based on SLA hours.
    """
    now = datetime.now(timezone.utc)
    sla = sla_config or {
        "Critical": 24,
        "High": 48,
        "Medium": 120, # 5 days
        "Low": 240     # 10 days
    }
    hours = sla.get(priority, 120)
    return now + timedelta(hours=hours)
