from sqlalchemy.orm import Session
from backend.models import Grievance, DuplicateGrievance
from ml_engine.classifier import ml_engine

def check_duplicates(
    db: Session,
    new_grievance: Grievance,
    threshold: float = 0.65
) -> list:
    """
    Scans recent grievances in the same district and category using TF-IDF cosine similarity.
    If similarity >= threshold, records candidate in DuplicateGrievance table.
    """
    candidates = db.query(Grievance).filter(
        Grievance.id != new_grievance.id,
        Grievance.district == new_grievance.district,
        Grievance.status.notin_(["Resolved", "Closed", "Rejected"])
    ).order_by(Grievance.id.desc()).limit(50).all()

    duplicates = []
    for cand in candidates:
        sim = ml_engine.compute_similarity(new_grievance.description, cand.description)
        if sim >= threshold:
            dup_record = DuplicateGrievance(
                primary_grievance_id=cand.id,
                duplicate_grievance_id=new_grievance.id,
                similarity_score=round(float(sim), 4)
            )
            db.add(dup_record)
            duplicates.append({
                "matching_grievance_id": cand.tracking_id,
                "similarity_score": round(float(sim), 4),
                "title": cand.title,
                "status": cand.status,
                "district": cand.district,
                "locality": cand.locality
            })
            
    if duplicates:
        new_grievance.is_duplicate = True
        db.commit()

    return duplicates
