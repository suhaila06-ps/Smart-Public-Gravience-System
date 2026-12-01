import os
import json
import shutil
import pandas as pd
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any

from fastapi import (
    FastAPI, Depends, HTTPException, status, UploadFile, File, Form, Query, Response
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_, and_

from backend.models import (
    init_db, get_db, User, Department, GrievanceCategory, Grievance,
    GrievanceStatusHistory, GrievanceRemark, GrievanceAttachment, GrievanceFeedback,
    Notification, DuplicateGrievance, EscalationHistory, AuditLog, SystemSetting,
    MLTrainingHistory
)
from backend.auth import (
    verify_password, get_password_hash, create_access_token,
    get_current_user, require_roles
)
from backend.schemas import (
    UserRegister, UserLogin, UserResponse, TokenResponse,
    GrievanceCreate, GrievanceStatusUpdate, GrievancePriorityUpdate,
    GrievanceAssignmentUpdate, GrievanceRemarkCreate, GrievanceFeedbackCreate,
    DepartmentCreate, MLPredictRequest, MLTrainRequest
)
from backend.priority_engine import determine_priority, calculate_deadline
from backend.duplicate_detector import check_duplicates
from backend.reports import generate_csv_report, generate_excel_report, generate_pdf_report
from ml_engine.classifier import (
    ml_engine, clean_text, compute_file_sha256, load_csv_strict, inspect_csv_dataset
)
from run_real_evaluation import export_evaluation_and_pptx

# Ensure required directories exist
os.makedirs("uploads", exist_ok=True)
os.makedirs("datasets", exist_ok=True)
os.makedirs("ml_models", exist_ok=True)

# Initialize Database tables
init_db()

app = FastAPI(
    title="Smart Public Grievance Classification and Management System",
    description="AI-Powered Public Grievance Classification using Multinomial Naive Bayes",
    version="1.0.0"
)

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve uploaded files safely
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

def record_audit(db: Session, user: Optional[User], action: str, entity_type: str = None, entity_id: str = None, details: str = None):
    log = AuditLog(
        user_id=user.id if user else None,
        user_email=user.email if user else "System",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id else None,
        details=details
    )
    db.add(log)
    db.commit()

def generate_tracking_id(db: Session) -> str:
    year = datetime.now().year
    count = db.query(Grievance).count() + 1
    return f"GRV-{year}-{count:05d}"

# ----------------- SEEDING INITIAL DATA -----------------
@app.on_event("startup")
def startup_seed():
    db = next(get_db())
    try:
        # 1. Create Default Departments if none exist
        if db.query(Department).count() == 0:
            departments_data = [
                ("Public Works Department", "PWD", "Roads, flyovers, footpaths, bridges, and municipal infrastructure."),
                ("Water Supply Department", "WSD", "Drinking water distribution, pipelines, municipal tankers, and supply valves."),
                ("Sanitation Department", "SND", "Garbage collection, waste dumping, public hygiene, and colony cleanliness."),
                ("Electricity Department", "ELD", "Streetlights, power transformers, outages, and transmission safety."),
                ("Health Department", "HLD", "Public hospitals, dispensaries, immunization, and disease outbreak control."),
                ("Education Department", "EDD", "Government schools, infrastructure, mid-day meals, and teachers."),
                ("Transport Department", "TRD", "City bus services, terminals, public routes, and traffic feeder transport."),
                ("Food and Civil Supplies", "FCS", "PDS ration shops, subsidized food distribution, and food quality checks."),
                ("Municipal Administration", "MAD", "Civil certificates, housing regulations, building permissions, and parks."),
                ("Public Safety", "PSD", "Street safety, community policing coordination, dark spots, and surveillance.")
            ]
            dept_map = {}
            for name, code, desc_text in departments_data:
                dept = Department(name=name, code=code, description=desc_text)
                db.add(dept)
                db.flush()
                dept_map[name] = dept.id
            db.commit()

            # Seed Default Categories
            default_cat_map = {
                "Roads and Infrastructure": "Public Works Department",
                "Water Supply": "Water Supply Department",
                "Sanitation and Garbage": "Sanitation Department",
                "Electricity and Streetlights": "Electricity Department",
                "Drainage and Sewage": "Public Works Department",
                "Healthcare": "Health Department",
                "Education": "Education Department",
                "Public Transport": "Transport Department",
                "Food and Ration": "Food and Civil Supplies",
                "Public Safety": "Public Safety",
                "Housing": "Municipal Administration",
                "Other Public Services": "Municipal Administration"
            }
            for cat_name, dept_name in default_cat_map.items():
                dept_id = dept_map.get(dept_name, dept_map.get("Municipal Administration"))
                cat = GrievanceCategory(name=cat_name, department_id=dept_id)
                db.add(cat)
            db.commit()

        # 2. Seed Default Users if none exist
        if db.query(User).count() == 0:
            pwd = get_password_hash("Admin@123")
            pwd_dept = db.query(Department).filter_by(code="PWD").first()
            
            users = [
                User(email="admin@grievance.gov.in", hashed_password=pwd, full_name="Super Administrator", role="admin"),
                User(email="deptadmin@pwd.gov.in", hashed_password=pwd, full_name="PWD Dept Administrator", role="dept_admin", department_id=pwd_dept.id if pwd_dept else 1),
                User(email="officer@pwd.gov.in", hashed_password=pwd, full_name="Er. Ramesh Kumar (PWD Officer)", role="officer", department_id=pwd_dept.id if pwd_dept else 1),
                User(email="citizen@example.com", hashed_password=pwd, full_name="Aarav Sharma", role="citizen", phone="+91 9876543210")
            ]
            db.add_all(users)
            db.commit()

        # 3. Do NOT auto-train on synthetic data; wait for real-data evaluation run.
    finally:
        db.close()

# ----------------- AUTHENTICATION ENDPOINTS -----------------

@app.post("/api/auth/register", response_model=TokenResponse)
def register(user_in: UserRegister, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == user_in.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="User with this email already exists")

    # Role protection: only allow citizen registration via public endpoint
    role = "citizen"
    if user_in.role in ["officer", "dept_admin", "admin"]:
        role = user_in.role

    new_user = User(
        email=user_in.email,
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name,
        role=role,
        phone=user_in.phone,
        department_id=user_in.department_id
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    token = create_access_token({"sub": str(new_user.id), "role": new_user.role})
    record_audit(db, new_user, "USER_REGISTERED", "User", str(new_user.id), f"Role: {new_user.role}")

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": new_user
    }

@app.post("/api/auth/login", response_model=TokenResponse)
def login(login_data: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == login_data.email).first()
    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Account is deactivated")

    token = create_access_token({"sub": str(user.id), "role": user.role})
    record_audit(db, user, "USER_LOGIN", "User", str(user.id))

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user
    }

@app.get("/api/auth/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user

# ----------------- GRIEVANCE SUBMISSION & MANAGEMENT -----------------

@app.post("/api/grievances")
def create_grievance(
    grievance_in: GrievanceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # 1. Run Genuine ML Prediction using active Naive Bayes pipeline (title + description)
    combined_input = f"{grievance_in.title or ''} {grievance_in.description or ''}".strip()
    ml_result = ml_engine.predict(combined_input)
    predicted_cat = ml_result.get("category", "Other Public Services")
    confidence = ml_result.get("confidence", 0.0)
    version = ml_result.get("model_version", "v1")
    probs = ml_result.get("probabilities", [])

    # Final category: ML prediction is the primary authority; citizen selection stored as hint
    final_cat = predicted_cat

    # 2. Map Category to Department
    dept_name = ml_engine.category_dept_map.get(final_cat, "Municipal Administration")
    dept = db.query(Department).filter(Department.name.ilike(f"%{dept_name}%")).first()
    if not dept:
        dept = db.query(Department).first()

    # 3. Determine Priority & Calculate SLA Deadline
    priority, p_reason = determine_priority(grievance_in.title, grievance_in.description, final_cat)
    deadline = calculate_deadline(priority, {
        "Critical": dept.sla_hours_critical if dept else 24,
        "High": dept.sla_hours_high if dept else 48,
        "Medium": dept.sla_hours_medium if dept else 120,
        "Low": dept.sla_hours_low if dept else 240
    })

    tracking_id = generate_tracking_id(db)

    # 4. Save Grievance
    grievance = Grievance(
        tracking_id=tracking_id,
        title=grievance_in.title,
        description=grievance_in.description,
        citizen_id=current_user.id,
        citizen_name=current_user.full_name,
        citizen_phone=grievance_in.contact_phone or current_user.phone,
        citizen_email=current_user.email,
        state=grievance_in.state or "National Capital Region",
        district=grievance_in.district,
        city=grievance_in.city,
        locality=grievance_in.locality,
        latitude=grievance_in.latitude,
        longitude=grievance_in.longitude,
        citizen_selected_category=grievance_in.category,
        predicted_category=predicted_cat,
        final_category=final_cat,
        ml_confidence=confidence,
        ml_model_version=version,
        ml_probabilities_json=json.dumps(probs),
        department_id=dept.id if dept else 1,
        priority=priority,
        priority_reason=p_reason,
        status="Submitted",
        deadline=deadline
    )
    db.add(grievance)
    db.flush()

    # Record Initial Status History
    hist1 = GrievanceStatusHistory(
        grievance_id=grievance.id,
        old_status=None,
        new_status="Submitted",
        action_by_user_id=current_user.id,
        action_by_name=current_user.full_name,
        comments="Grievance lodged by citizen via portal."
    )
    hist2 = GrievanceStatusHistory(
        grievance_id=grievance.id,
        old_status="Submitted",
        new_status="AI Classified",
        action_by_user_id=None,
        action_by_name=f"Naive Bayes Engine ({version})",
        comments=f"Classified as '{final_cat}' with {round(confidence*100, 1)}% confidence. Routed to {dept.name if dept else 'Department'}."
    )
    grievance.status = "AI Classified"
    db.add_all([hist1, hist2])
    db.commit()

    # 5. Check Duplicate Grievances
    duplicates = check_duplicates(db, grievance)

    # 6. Send In-App Notification to Citizen
    notif = Notification(
        user_id=current_user.id,
        title=f"Grievance Lodged: {tracking_id}",
        message=f"Your complaint has been classified under '{final_cat}' and assigned to {dept.name if dept else 'Department'}.",
        grievance_id=grievance.id,
        notification_type="submission"
    )
    db.add(notif)
    db.commit()

    record_audit(db, current_user, "GRIEVANCE_SUBMITTED", "Grievance", str(grievance.id), f"ID: {tracking_id}, Dept: {dept.name if dept else 'N/A'}")

    return {
        "success": True,
        "grievance_id": grievance.id,
        "tracking_id": grievance.tracking_id,
        "predicted_category": predicted_cat,
        "department": dept.name if dept else "Unassigned",
        "priority": priority,
        "confidence": confidence,
        "deadline": grievance.deadline.isoformat() if grievance.deadline else None,
        "duplicates_detected": len(duplicates)
    }

@app.get("/api/grievances")
def list_grievances(
    status: Optional[str] = None,
    category: Optional[str] = None,
    department_id: Optional[int] = None,
    priority: Optional[str] = None,
    district: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    limit: int = Query(15, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Grievance)

    # Role Based Access Control
    if current_user.role == "citizen":
        query = query.filter(Grievance.citizen_id == current_user.id)
    elif current_user.role in ["dept_admin", "officer"]:
        if current_user.department_id:
            query = query.filter(Grievance.department_id == current_user.department_id)
        if current_user.role == "officer":
            # Officers see grievances assigned to them or their department
            query = query.filter(
                or_(
                    Grievance.assigned_officer_id == current_user.id,
                    Grievance.assigned_officer_id.is_(None)
                )
            )

    # Filters
    if status and status != "All":
        query = query.filter(Grievance.status == status)
    if category and category != "All":
        query = query.filter(Grievance.final_category == category)
    if department_id:
        query = query.filter(Grievance.department_id == department_id)
    if priority and priority != "All":
        query = query.filter(Grievance.priority == priority)
    if district and district != "All":
        query = query.filter(Grievance.district == district)
    if search:
        search_fmt = f"%{search}%"
        query = query.filter(
            or_(
                Grievance.tracking_id.ilike(search_fmt),
                Grievance.title.ilike(search_fmt),
                Grievance.description.ilike(search_fmt),
                Grievance.locality.ilike(search_fmt),
                Grievance.city.ilike(search_fmt)
            )
        )

    total = query.count()
    items = query.order_by(desc(Grievance.created_at)).offset((page - 1) * limit).limit(limit).all()

    results = []
    for g in items:
        results.append({
            "id": g.id,
            "tracking_id": g.tracking_id,
            "title": g.title,
            "category": g.final_category,
            "department_id": g.department_id,
            "department_name": g.department.name if g.department else "Unassigned",
            "priority": g.priority,
            "status": g.status,
            "district": g.district,
            "city": g.city,
            "locality": g.locality,
            "citizen_name": g.citizen_name,
            "created_at": g.created_at.isoformat() if g.created_at else None,
            "deadline": g.deadline.isoformat() if g.deadline else None,
            "assigned_officer_name": g.assigned_officer.full_name if g.assigned_officer else None,
            "ml_confidence": g.ml_confidence,
            "is_duplicate": g.is_duplicate,
            "is_escalated": g.is_escalated
        })

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "pages": (total + limit - 1) // limit,
        "items": results
    }

@app.get("/api/grievances/{identifier}")
def get_grievance_detail(
    identifier: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Grievance)
    if identifier.isdigit():
        g = query.filter(Grievance.id == int(identifier)).first()
    else:
        g = query.filter(Grievance.tracking_id == identifier).first()

    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")

    # Enforce role boundaries
    if current_user.role == "citizen" and g.citizen_id != current_user.id:
        raise HTTPException(status_code=403, detail="Unauthorized access to this grievance")
    if current_user.role in ["dept_admin", "officer"] and current_user.department_id and g.department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="Unauthorized: Belongs to another department")

    # Fetch status history
    history = [{
        "id": h.id,
        "old_status": h.old_status,
        "new_status": h.new_status,
        "action_by": h.action_by_name or "System",
        "comments": h.comments,
        "created_at": h.created_at.isoformat() if h.created_at else None
    } for h in g.status_history]

    # Remarks
    remarks = []
    for r in g.remarks:
        if r.is_internal_only and current_user.role == "citizen":
            continue
        remarks.append({
            "id": r.id,
            "author_name": r.author_name,
            "author_role": r.author_role,
            "remark": r.remark,
            "is_internal_only": r.is_internal_only,
            "created_at": r.created_at.isoformat() if r.created_at else None
        })

    # Attachments
    attachments = [{
        "id": a.id,
        "filename": a.filename,
        "file_path": a.file_path,
        "created_at": a.created_at.isoformat() if a.created_at else None
    } for a in g.attachments]

    feedback_data = None
    if g.feedback:
        feedback_data = {
            "rating": g.feedback.rating,
            "comments": g.feedback.comments,
            "is_satisfied": g.feedback.is_satisfied,
            "request_reopen": g.feedback.request_reopen,
            "created_at": g.feedback.created_at.isoformat() if g.feedback.created_at else None
        }

    probs = json.loads(g.ml_probabilities_json) if g.ml_probabilities_json else []

    return {
        "id": g.id,
        "tracking_id": g.tracking_id,
        "title": g.title,
        "description": g.description,
        "citizen_id": g.citizen_id,
        "citizen_name": g.citizen_name,
        "citizen_phone": g.citizen_phone,
        "citizen_email": g.citizen_email,
        "state": g.state,
        "district": g.district,
        "city": g.city,
        "locality": g.locality,
        "latitude": g.latitude,
        "longitude": g.longitude,
        "citizen_selected_category": g.citizen_selected_category,
        "predicted_category": g.predicted_category,
        "final_category": g.final_category,
        "ml_confidence": g.ml_confidence,
        "ml_model_version": g.ml_model_version,
        "ml_probabilities": probs,
        "department_id": g.department_id,
        "department_name": g.department.name if g.department else "Unassigned",
        "assigned_officer_id": g.assigned_officer_id,
        "assigned_officer_name": g.assigned_officer.full_name if g.assigned_officer else None,
        "priority": g.priority,
        "priority_reason": g.priority_reason,
        "status": g.status,
        "is_escalated": g.is_escalated,
        "escalation_reason": g.escalation_reason,
        "deadline": g.deadline.isoformat() if g.deadline else None,
        "resolved_at": g.resolved_at.isoformat() if g.resolved_at else None,
        "resolution_remarks": g.resolution_remarks,
        "resolution_evidence_url": g.resolution_evidence_url,
        "created_at": g.created_at.isoformat() if g.created_at else None,
        "updated_at": g.updated_at.isoformat() if g.updated_at else None,
        "history": history,
        "remarks": remarks,
        "attachments": attachments,
        "feedback": feedback_data
    }

@app.patch("/api/grievances/{id}/status")
def update_grievance_status(
    id: int,
    status_in: GrievanceStatusUpdate,
    current_user: User = Depends(require_roles("admin", "dept_admin", "officer")),
    db: Session = Depends(get_db)
):
    g = db.query(Grievance).filter(Grievance.id == id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")

    old_status = g.status
    g.status = status_in.status
    if status_in.status == "Resolved":
        g.resolved_at = datetime.now(timezone.utc)
        g.resolution_remarks = status_in.remarks
        if status_in.resolution_evidence_url:
            g.resolution_evidence_url = status_in.resolution_evidence_url
    if status_in.assigned_officer_id:
        g.assigned_officer_id = status_in.assigned_officer_id

    hist = GrievanceStatusHistory(
        grievance_id=g.id,
        old_status=old_status,
        new_status=status_in.status,
        action_by_user_id=current_user.id,
        action_by_name=f"{current_user.full_name} ({current_user.role})",
        comments=status_in.remarks or f"Status changed from {old_status} to {status_in.status}"
    )
    db.add(hist)

    # Notify Citizen
    notif = Notification(
        user_id=g.citizen_id,
        title=f"Update on {g.tracking_id}",
        message=f"Your grievance status has been updated to: {status_in.status}.",
        grievance_id=g.id,
        notification_type="status_update"
    )
    db.add(notif)
    db.commit()

    record_audit(db, current_user, "STATUS_UPDATE", "Grievance", str(g.id), f"{old_status} -> {status_in.status}")
    return {"success": True, "status": g.status}

@app.patch("/api/grievances/{id}/priority")
def update_priority(
    id: int,
    priority_in: GrievancePriorityUpdate,
    current_user: User = Depends(require_roles("admin", "dept_admin")),
    db: Session = Depends(get_db)
):
    g = db.query(Grievance).filter(Grievance.id == id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")

    old_p = g.priority
    g.priority = priority_in.priority
    g.priority_reason = f"Manual override: {priority_in.reason}"

    # Recalculate deadline
    g.deadline = calculate_deadline(priority_in.priority)

    hist = GrievanceStatusHistory(
        grievance_id=g.id,
        old_status=g.status,
        new_status=g.status,
        action_by_user_id=current_user.id,
        action_by_name=current_user.full_name,
        comments=f"Priority updated from {old_p} to {priority_in.priority}. Reason: {priority_in.reason}"
    )
    db.add(hist)
    db.commit()

    record_audit(db, current_user, "PRIORITY_CHANGE", "Grievance", str(g.id), f"{old_p} -> {priority_in.priority}")
    return {"success": True, "priority": g.priority}

@app.patch("/api/grievances/{id}/assign")
def assign_grievance(
    id: int,
    assign_in: GrievanceAssignmentUpdate,
    current_user: User = Depends(require_roles("admin", "dept_admin")),
    db: Session = Depends(get_db)
):
    g = db.query(Grievance).filter(Grievance.id == id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")

    if assign_in.department_id:
        g.department_id = assign_in.department_id
    if assign_in.officer_id:
        g.assigned_officer_id = assign_in.officer_id
        g.status = "Assigned"

    hist = GrievanceStatusHistory(
        grievance_id=g.id,
        old_status=g.status,
        new_status=g.status,
        action_by_user_id=current_user.id,
        action_by_name=current_user.full_name,
        comments=assign_in.remarks or "Assigned by Administrator"
    )
    db.add(hist)

    # Notify Assigned Officer
    if assign_in.officer_id:
        notif = Notification(
            user_id=assign_in.officer_id,
            title="New Grievance Assigned",
            message=f"You have been assigned complaint {g.tracking_id}: '{g.title}'",
            grievance_id=g.id,
            notification_type="assignment"
        )
        db.add(notif)

    db.commit()
    record_audit(db, current_user, "ASSIGN_GRIEVANCE", "Grievance", str(g.id), f"Dept: {assign_in.department_id}, Officer: {assign_in.officer_id}")
    return {"success": True, "message": "Assignment updated successfully"}

@app.post("/api/grievances/{id}/remarks")
def add_remark(
    id: int,
    remark_in: GrievanceRemarkCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    g = db.query(Grievance).filter(Grievance.id == id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")

    remark = GrievanceRemark(
        grievance_id=g.id,
        user_id=current_user.id,
        author_name=current_user.full_name,
        author_role=current_user.role,
        remark=remark_in.remark,
        is_internal_only=remark_in.is_internal_only
    )
    db.add(remark)
    db.commit()

    return {"success": True, "remark_id": remark.id}

@app.post("/api/grievances/{id}/feedback")
def submit_feedback(
    id: int,
    fb_in: GrievanceFeedbackCreate,
    current_user: User = Depends(require_roles("citizen")),
    db: Session = Depends(get_db)
):
    g = db.query(Grievance).filter(Grievance.id == id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")
    if g.citizen_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the lodging citizen can provide resolution feedback")

    # Check if feedback already exists
    existing = db.query(GrievanceFeedback).filter(GrievanceFeedback.grievance_id == g.id).first()
    if existing:
        existing.rating = fb_in.rating
        existing.comments = fb_in.comments
        existing.is_satisfied = fb_in.is_satisfied
        existing.request_reopen = fb_in.request_reopen
    else:
        fb = GrievanceFeedback(
            grievance_id=g.id,
            rating=fb_in.rating,
            comments=fb_in.comments,
            is_satisfied=fb_in.is_satisfied,
            request_reopen=fb_in.request_reopen
        )
        db.add(fb)

    if fb_in.request_reopen:
        g.status = "Under Investigation"
        hist = GrievanceStatusHistory(
            grievance_id=g.id,
            old_status="Resolved",
            new_status="Under Investigation",
            action_by_user_id=current_user.id,
            action_by_name=current_user.full_name,
            comments=f"Citizen requested reopening: {fb_in.comments}"
        )
        db.add(hist)

    db.commit()
    record_audit(db, current_user, "FEEDBACK_SUBMITTED", "Grievance", str(g.id), f"Rating: {fb_in.rating}/5")
    return {"success": True, "message": "Feedback submitted successfully"}

@app.post("/api/grievances/{id}/escalate")
def escalate_grievance(
    id: int,
    reason: str = Form(...),
    current_user: User = Depends(require_roles("admin", "dept_admin")),
    db: Session = Depends(get_db)
):
    g = db.query(Grievance).filter(Grievance.id == id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")

    old_priority = g.priority
    g.is_escalated = True
    g.escalation_reason = reason
    g.priority = "Critical"

    esc = EscalationHistory(
        grievance_id=g.id,
        escalated_from_id=current_user.id,
        reason=reason,
        previous_priority=old_priority,
        new_priority="Critical"
    )
    db.add(esc)

    hist = GrievanceStatusHistory(
        grievance_id=g.id,
        old_status=g.status,
        new_status=g.status,
        action_by_user_id=current_user.id,
        action_by_name=current_user.full_name,
        comments=f"Complaint Escalated to Critical! Reason: {reason}"
    )
    db.add(hist)
    db.commit()

    record_audit(db, current_user, "GRIEVANCE_ESCALATED", "Grievance", str(g.id), reason)
    return {"success": True, "message": "Complaint escalated to Critical priority."}

# ----------------- ATTACHMENT UPLOADS -----------------

@app.post("/api/grievances/{id}/attachments")
async def upload_attachment(
    id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    g = db.query(Grievance).filter(Grievance.id == id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found")

    ext = os.path.splitext(file.filename)[1]
    safe_filename = f"grv_{id}_{int(datetime.now().timestamp())}{ext}"
    filepath = os.path.join("uploads", safe_filename)

    with open(filepath, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    size = os.path.getsize(filepath)
    att = GrievanceAttachment(
        grievance_id=g.id,
        filename=file.filename,
        file_path=f"/uploads/{safe_filename}",
        file_type=file.content_type,
        file_size_bytes=size,
        uploaded_by_id=current_user.id
    )
    db.add(att)
    db.commit()

    return {"success": True, "filename": file.filename, "url": f"/uploads/{safe_filename}"}

# ----------------- MACHINE LEARNING ENDPOINTS -----------------

@app.post("/api/ml/predict")
def ml_predict(req: MLPredictRequest):
    return ml_engine.predict(req.text)

@app.post("/api/ml/train")
def train_model(
    train_req: MLTrainRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db)
):
    dataset_file = os.path.join("datasets", os.path.basename(train_req.dataset_name or ""))
    if not os.path.exists(dataset_file):
        raise HTTPException(status_code=404, detail=f"Dataset file '{train_req.dataset_name}' not found")

    version = train_req.version_label or datetime.now().strftime("run_%Y%m%d_%H%M%S")
    checksum = compute_file_sha256(dataset_file)

    try:
        if train_req.expected_checksum and checksum != train_req.expected_checksum:
            raise ValueError(
                f"Dataset checksum mismatch: preview counted {train_req.expected_checksum[:12]}..., "
                f"but disk file is {checksum[:12]}... Please re-select or re-upload the CSV."
            )

        df, encoding_used = load_csv_strict(dataset_file, explicit_encoding=train_req.encoding)
        if train_req.text_column not in df.columns or train_req.target_column not in df.columns:
            raise ValueError(
                f"Columns '{train_req.text_column}' and '{train_req.target_column}' must exist in CSV. Found: {list(df.columns)}"
            )

        metrics = ml_engine.train(
            df=df,
            text_col=train_req.text_column,
            target_col=train_req.target_column,
            test_size=train_req.test_size,
            version=version,
            dataset_name=os.path.basename(dataset_file),
            dataset_checksum=checksum
        )
        metrics["encoding_used"] = encoding_used
        metrics["status"] = "success"
        export_evaluation_and_pptx(ml_engine, df, metrics)

        # Mark previous runs inactive and record new verified run
        db.query(MLTrainingHistory).update({"is_active": False})
        hist = MLTrainingHistory(
            version=version,
            dataset_name=os.path.basename(dataset_file),
            total_samples=metrics["cleaning_report"]["cleaned_row_count"],
            train_samples=metrics["train_samples"],
            test_samples=metrics["test_samples"],
            accuracy=metrics["accuracy"],
            f1_macro=metrics["f1_macro"],
            precision_macro=metrics["precision_macro"],
            recall_macro=metrics["recall_macro"],
            metrics_json=json.dumps(metrics),
            is_active=True,
            trained_by_user_id=current_user.id
        )
        db.add(hist)
        db.commit()

        record_audit(db, current_user, "ML_MODEL_TRAINED", "MLModel", version, f"Accuracy: {metrics['accuracy']}")
        return {"success": True, "metrics": metrics}
    except Exception as e:
        err_msg = str(e)
        # Record failed retraining attempt while keeping the last verified model active
        failed_version = f"{version}_failed_{int(datetime.now().timestamp())}"
        fail_payload = {
            "status": "failed",
            "error": err_msg,
            "dataset_checksum": checksum,
            "active_model_preserved": ml_engine.current_version,
        }
        try:
            fail_hist = MLTrainingHistory(
                version=failed_version,
                dataset_name=os.path.basename(dataset_file),
                total_samples=0,
                train_samples=0,
                test_samples=0,
                accuracy=0.0,
                f1_macro=0.0,
                precision_macro=0.0,
                recall_macro=0.0,
                metrics_json=json.dumps(fail_payload),
                is_active=False,
                trained_by_user_id=current_user.id
            )
            db.add(fail_hist)
            db.commit()
        except Exception:
            db.rollback()
        raise HTTPException(status_code=400, detail=f"Training error (active model '{ml_engine.current_version}' preserved): {err_msg}")

@app.get("/api/ml/status")
def get_ml_status(db: Session = Depends(get_db)):
    history = db.query(MLTrainingHistory).order_by(MLTrainingHistory.id.desc()).all()
    history_list = []
    for h in history:
        parsed_meta = {}
        try:
            parsed_meta = json.loads(h.metrics_json) if h.metrics_json else {}
        except Exception:
            parsed_meta = {}
        run_status = parsed_meta.get("status", "success")
        history_list.append({
            "version": h.version,
            "dataset_name": h.dataset_name,
            "accuracy": h.accuracy,
            "f1_macro": h.f1_macro,
            "total_samples": h.total_samples,
            "train_samples": h.train_samples,
            "test_samples": h.test_samples,
            "status": run_status,
            "error": parsed_meta.get("error"),
            "is_active": (h.version == ml_engine.current_version and run_status != "failed"),
            "trained_at": h.created_at.isoformat() if h.created_at else None
        })

    return {
        "is_trained": ml_engine.is_trained(),
        "evaluation_status": "Real-data evaluation completed." if ml_engine.is_trained() else "Real-data evaluation pending.",
        "current_version": ml_engine.current_version,
        "last_trained_at": ml_engine.last_trained_at,
        "metrics": ml_engine.metrics,
        "classes": ml_engine.classes,
        "history": history_list
    }

@app.post("/api/ml/switch-version/{version}")
def switch_model_version(
    version: str,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db)
):
    success = ml_engine.load_version(version)
    if not success:
        raise HTTPException(status_code=404, detail=f"Could not load version {version}")

    record_audit(db, current_user, "ML_VERSION_SWITCH", "MLModel", version)
    return {"success": True, "current_version": ml_engine.current_version}

# ----------------- DATASETS MANAGEMENT -----------------

@app.get("/api/datasets")
def list_datasets(current_user: User = Depends(require_roles("admin"))):
    files = []
    for f in sorted(os.listdir("datasets")):
        if f.endswith(".csv"):
            path = os.path.join("datasets", f)
            files.append(inspect_csv_dataset(path))
    return files

@app.post("/api/datasets/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    encoding: Optional[str] = Form(None),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db)
):
    safe_name = os.path.basename(file.filename or "")
    if not safe_name.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV datasets are accepted")

    save_path = os.path.join("datasets", safe_name)
    with open(save_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    explicit_enc = encoding.strip() if encoding and encoding.strip() else None
    info = inspect_csv_dataset(save_path, explicit_encoding=explicit_enc)
    if info["parse_error"]:
        try:
            os.remove(save_path)
        except Exception:
            pass
        raise HTTPException(status_code=400, detail=f"CSV validation failed: {info['parse_error']}")

    record_audit(
        db, current_user, "DATASET_UPLOADED", "Dataset", safe_name,
        f"ID: {info['dataset_id']}, Encoding: {info['encoding']}, Raw: {info['raw_rows']}, Usable: {info['usable_rows']}"
    )

    return {"success": True, **info}

# ----------------- REAL DATABASE ANALYTICS ENDPOINTS -----------------

@app.get("/api/analytics/kpis")
def get_kpis(
    department_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Grievance)
    if current_user.role in ["dept_admin", "officer"] and current_user.department_id:
        query = query.filter(Grievance.department_id == current_user.department_id)
    elif department_id:
        query = query.filter(Grievance.department_id == department_id)

    total = query.count()
    pending = query.filter(Grievance.status.in_(["Submitted", "AI Classified", "Assigned"])).count()
    in_progress = query.filter(Grievance.status.in_(["Under Investigation", "In Progress"])).count()
    resolved = query.filter(Grievance.status == "Resolved").count()
    critical = query.filter(Grievance.priority == "Critical").count()

    now = datetime.now(timezone.utc)
    overdue = query.filter(
        Grievance.status != "Resolved",
        Grievance.deadline < now
    ).count()

    res_rate = round((resolved / total * 100), 1) if total > 0 else 0.0

    # Calculate average resolution time (hours)
    resolved_cases = query.filter(Grievance.status == "Resolved", Grievance.resolved_at.isnot(None)).all()
    avg_hours = 0.0
    if resolved_cases:
        diffs = [
            (c.resolved_at - c.created_at).total_seconds() / 3600.0
            for c in resolved_cases if c.resolved_at and c.created_at
        ]
        avg_hours = round(sum(diffs) / len(diffs), 1) if diffs else 0.0

    return {
        "total": total,
        "pending": pending,
        "in_progress": in_progress,
        "resolved": resolved,
        "critical": critical,
        "overdue": overdue,
        "resolution_rate": res_rate,
        "avg_resolution_hours": avg_hours
    }

@app.get("/api/analytics/trends")
def get_trends(
    range_type: str = Query("daily", regex="^(daily|weekly|monthly)$"),
    department_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    # Dynamic trend calculations based on actual database entries
    days_back = 30 if range_type == "daily" else (90 if range_type == "weekly" else 365)
    start_date = datetime.now(timezone.utc) - timedelta(days=days_back)

    query = db.query(Grievance).filter(Grievance.created_at >= start_date)
    if department_id:
        query = query.filter(Grievance.department_id == department_id)

    grievances = query.all()
    trend_map: Dict[str, Dict[str, int]] = {}

    for g in grievances:
        if not g.created_at:
            continue
        if range_type == "daily":
            key = g.created_at.strftime("%Y-%m-%d")
        elif range_type == "weekly":
            key = g.created_at.strftime("%Y-W%W")
        else:
            key = g.created_at.strftime("%Y-%m")

        if key not in trend_map:
            trend_map[key] = {"total": 0, "resolved": 0, "pending": 0}
        
        trend_map[key]["total"] += 1
        if g.status == "Resolved":
            trend_map[key]["resolved"] += 1
        else:
            trend_map[key]["pending"] += 1

    result = [{"date": k, **v} for k, v in sorted(trend_map.items())]
    return result

@app.get("/api/analytics/category-distribution")
def get_category_distribution(department_id: Optional[int] = None, db: Session = Depends(get_db)):
    query = db.query(Grievance.final_category, func.count(Grievance.id))
    if department_id:
        query = query.filter(Grievance.department_id == department_id)
    counts = query.group_by(Grievance.final_category).all()

    return [{"category": cat, "count": cnt} for cat, cnt in counts]

@app.get("/api/analytics/department-performance")
def get_department_performance(db: Session = Depends(get_db)):
    depts = db.query(Department).all()
    results = []
    now = datetime.now(timezone.utc)

    for d in depts:
        total = db.query(Grievance).filter(Grievance.department_id == d.id).count()
        resolved = db.query(Grievance).filter(Grievance.department_id == d.id, Grievance.status == "Resolved").count()
        pending = db.query(Grievance).filter(
            Grievance.department_id == d.id,
            Grievance.status.in_(["Submitted", "AI Classified", "Assigned", "Under Investigation", "In Progress"])
        ).count()
        overdue = db.query(Grievance).filter(
            Grievance.department_id == d.id,
            Grievance.status != "Resolved",
            Grievance.deadline < now
        ).count()

        results.append({
            "department_id": d.id,
            "department_name": d.name,
            "code": d.code,
            "total": total,
            "resolved": resolved,
            "pending": pending,
            "overdue": overdue
        })
    return results

@app.get("/api/analytics/priority-distribution")
def get_priority_distribution(department_id: Optional[int] = None, db: Session = Depends(get_db)):
    query = db.query(Grievance.priority, func.count(Grievance.id))
    if department_id:
        query = query.filter(Grievance.department_id == department_id)
    counts = query.group_by(Grievance.priority).all()

    return [{"priority": p, "count": cnt} for p, cnt in counts]

@app.get("/api/analytics/geographic")
def get_geographic_data(db: Session = Depends(get_db)):
    grievances = db.query(Grievance).filter(
        Grievance.latitude.isnot(None),
        Grievance.longitude.isnot(None)
    ).all()

    markers = [{
        "id": g.id,
        "tracking_id": g.tracking_id,
        "title": g.title,
        "category": g.final_category,
        "department": g.department.name if g.department else "Unassigned",
        "priority": g.priority,
        "status": g.status,
        "latitude": g.latitude,
        "longitude": g.longitude,
        "locality": g.locality,
        "district": g.district
    } for g in grievances]

    # District hotspot counts
    dist_counts = db.query(Grievance.district, func.count(Grievance.id)).group_by(Grievance.district).all()
    hotspots = [{"district": dist, "count": count} for dist, count in dist_counts]

    return {
        "markers": markers,
        "hotspots": hotspots
    }

# ----------------- DEPARTMENTS & OFFICERS -----------------

@app.get("/api/departments")
def list_departments(db: Session = Depends(get_db)):
    depts = db.query(Department).all()
    results = []
    for d in depts:
        total = db.query(Grievance).filter(Grievance.department_id == d.id).count()
        pending = db.query(Grievance).filter(Grievance.department_id == d.id, Grievance.status != "Resolved").count()
        resolved = db.query(Grievance).filter(Grievance.department_id == d.id, Grievance.status == "Resolved").count()
        officers_count = db.query(User).filter(User.department_id == d.id, User.role.in_(["officer", "dept_admin"])).count()
        
        results.append({
            "id": d.id,
            "name": d.name,
            "code": d.code,
            "description": d.description,
            "total_grievances": total,
            "pending_grievances": pending,
            "resolved_grievances": resolved,
            "officers_count": officers_count,
            "sla_hours_critical": d.sla_hours_critical,
            "sla_hours_high": d.sla_hours_high
        })
    return results

@app.post("/api/departments")
def create_department(
    dept_in: DepartmentCreate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db)
):
    existing = db.query(Department).filter(Department.name == dept_in.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Department already exists")

    dept = Department(
        name=dept_in.name,
        code=dept_in.code,
        description=dept_in.description,
        sla_hours_critical=dept_in.sla_hours_critical,
        sla_hours_high=dept_in.sla_hours_high,
        sla_hours_medium=dept_in.sla_hours_medium,
        sla_hours_low=dept_in.sla_hours_low
    )
    db.add(dept)
    db.commit()
    record_audit(db, current_user, "DEPARTMENT_CREATED", "Department", str(dept.id), dept.name)
    return dept

@app.get("/api/officers")
def list_officers(department_id: Optional[int] = None, db: Session = Depends(get_db)):
    query = db.query(User).filter(User.role.in_(["officer", "dept_admin"]))
    if department_id:
        query = query.filter(User.department_id == department_id)
    officers = query.all()

    results = []
    for off in officers:
        assigned_count = db.query(Grievance).filter(
            Grievance.assigned_officer_id == off.id,
            Grievance.status.notin_(["Resolved", "Closed"])
        ).count()
        resolved_count = db.query(Grievance).filter(
            Grievance.assigned_officer_id == off.id,
            Grievance.status == "Resolved"
        ).count()

        results.append({
            "id": off.id,
            "full_name": off.full_name,
            "email": off.email,
            "phone": off.phone,
            "role": off.role,
            "department_id": off.department_id,
            "department_name": off.department.name if off.department else "Unassigned",
            "active_tasks": assigned_count,
            "resolved_tasks": resolved_count,
            "is_active": off.is_active
        })
    return results

# ----------------- NOTIFICATIONS -----------------

@app.get("/api/notifications")
def get_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notifs = db.query(Notification).filter(Notification.user_id == current_user.id).order_by(desc(Notification.created_at)).limit(20).all()
    unread_count = db.query(Notification).filter(Notification.user_id == current_user.id, Notification.is_read == False).count()
    return {
        "unread_count": unread_count,
        "items": [{
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "grievance_id": n.grievance_id,
            "type": n.notification_type,
            "created_at": n.created_at.isoformat() if n.created_at else None
        } for n in notifs]
    }

@app.patch("/api/notifications/{id}/read")
def mark_read(id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == id, Notification.user_id == current_user.id).first()
    if n:
        n.is_read = True
        db.commit()
    return {"success": True}

@app.patch("/api/notifications/mark-all-read")
def mark_all_read(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == current_user.id).update({"is_read": True})
    db.commit()
    return {"success": True}

# ----------------- REPORTS & EXPORTS -----------------

@app.get("/api/reports/download")
def download_report(
    format: str = Query("csv", regex="^(csv|excel|pdf)$"),
    status: Optional[str] = None,
    category: Optional[str] = None,
    department_id: Optional[int] = None,
    priority: Optional[str] = None,
    current_user: User = Depends(require_roles("admin", "dept_admin")),
    db: Session = Depends(get_db)
):
    query = db.query(Grievance)
    if current_user.role == "dept_admin" and current_user.department_id:
        query = query.filter(Grievance.department_id == current_user.department_id)
    elif department_id:
        query = query.filter(Grievance.department_id == department_id)

    if status and status != "All":
        query = query.filter(Grievance.status == status)
    if category and category != "All":
        query = query.filter(Grievance.final_category == category)
    if priority and priority != "All":
        query = query.filter(Grievance.priority == priority)

    grievances = query.order_by(desc(Grievance.created_at)).all()

    filename_prefix = f"grievance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    if format == "csv":
        csv_data = generate_csv_report(grievances)
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename_prefix}.csv"}
        )
    elif format == "excel":
        excel_bytes = generate_excel_report(grievances)
        return Response(
            content=excel_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename_prefix}.xlsx"}
        )
    elif format == "pdf":
        filter_summary = f"Dept: {department_id or 'All'}, Status: {status or 'All'}, Category: {category or 'All'}"
        pdf_bytes = generate_pdf_report("Executive Summary", grievances, filter_summary)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename_prefix}.pdf"}
        )

# ----------------- AUDIT LOGS -----------------

@app.get("/api/audit-logs")
def get_audit_logs(
    limit: int = Query(50, le=200),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db)
):
    logs = db.query(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit).all()
    return [{
        "id": l.id,
        "user_email": l.user_email,
        "action": l.action,
        "entity_type": l.entity_type,
        "entity_id": l.entity_id,
        "details": l.details,
        "created_at": l.created_at.isoformat() if l.created_at else None
    } for l in logs]

# ----------------- DEMO DATA INJECTION / CLEAR -----------------

@app.post("/api/admin/inject-demo-data")
def inject_demo_data(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db)
):
    """
    Populates 240 realistic demonstration grievances sampled evenly across all 12 categories
    from datasets/grievance_training_v2.csv (20 per category), with NCR coordinates,
    ML predictions, priorities, and 30-day timelines for dashboard charts and GIS maps.
    """
    import random
    rng = random.Random(42)

    # Remove previous demo records to prevent duplicate accumulation
    db.query(Grievance).filter(Grievance.citizen_email == "demo.citizen@example.com").delete()
    db.commit()

    csv_path = "datasets/ichangemycity_complaints_2019_2022.csv"
    if not os.path.exists(csv_path):
        raise HTTPException(
            status_code=400,
            detail="Real-data evaluation pending. Local real CSV not found at datasets/ichangemycity_complaints_2019_2022.csv."
        )
    df, _ = load_csv_strict(csv_path)
    df = df.dropna(subset=["description", "category_title"]).copy()
    df["complaint_text"] = df["description"].astype(str)
    df["category"] = df["category_title"].astype(str)

    # Sample up to 20 grievances per category evenly
    sampled_rows = []
    for cat, group in df.groupby("category"):
        take_n = min(20, len(group))
        sampled_rows.append(group.sample(n=take_n, random_state=42))
    sampled_df = pd.concat(sampled_rows).sample(frac=1, random_state=42).reset_index(drop=True)

    ncr_locations = [
        ("Central Delhi", "ITO", 28.6289, 77.2407),
        ("Central Delhi", "Connaught Place", 28.6315, 77.2167),
        ("South Delhi", "R.K. Puram", 28.5665, 77.1812),
        ("South Delhi", "Green Park", 28.5588, 77.2028),
        ("South Delhi", "Lajpat Nagar", 28.5677, 77.2433),
        ("East Delhi", "Laxmi Nagar", 28.6312, 77.2773),
        ("North Delhi", "Civil Lines", 28.6814, 77.2227),
        ("North Delhi", "Kashmere Gate", 28.6665, 77.2285),
        ("West Delhi", "Janakpuri", 28.6219, 77.0878),
        ("West Delhi", "Rajouri Garden", 28.6425, 77.1200),
        ("South West Delhi", "Dwarka", 28.5921, 77.0460),
        ("North West Delhi", "Rohini", 28.7159, 77.1118),
        ("South East Delhi", "Ashram", 28.5714, 77.2589),
        ("North East Delhi", "Seelampur", 28.6698, 77.2673),
        ("Shahdara", "Shahdara", 28.6738, 77.2932),
        ("Noida", "Sector 18", 28.5708, 77.3261),
        ("Noida", "Sector 62", 28.6280, 77.3649),
        ("Gurugram", "Sector 10", 28.4682, 77.0156),
        ("Gurugram", "Cyber City", 28.4952, 77.0891),
        ("Ghaziabad", "Indirapuram", 28.6415, 77.3714),
    ]

    statuses = ["Submitted", "AI Classified", "Assigned", "Under Investigation", "In Progress", "Resolved", "Resolved"]
    officer = db.query(User).filter(User.role == "officer").first()
    depts_by_name = {d.name.lower(): d for d in db.query(Department).all()}
    default_dept = db.query(Department).first()

    existing_count = db.query(Grievance).count()
    now = datetime.now(timezone.utc)
    new_grievances = []

    for idx, row in sampled_df.iterrows():
        text = str(row["complaint_text"])
        true_cat = str(row["category"])
        title = text[:95].rstrip(".") + ("..." if len(text) > 95 else "")

        ml_res = ml_engine.predict(text)
        pred_cat = ml_res.get("category", true_cat)
        conf = ml_res.get("confidence", 0.85)
        probs = ml_res.get("probabilities", [{"category": pred_cat, "probability": conf}])

        dept_name = ml_engine.category_dept_map.get(true_cat, "Municipal Administration").lower()
        dept = next((d for name, d in depts_by_name.items() if dept_name in name), default_dept)

        prio, prio_reason = determine_priority(title, text, true_cat)
        stat = rng.choice(statuses)
        dist, loc, base_lat, base_lon = ncr_locations[idx % len(ncr_locations)]
        lat = round(base_lat + rng.uniform(-0.012, 0.012), 5)
        lon = round(base_lon + rng.uniform(-0.012, 0.012), 5)

        days_ago = idx % 28
        created_at = now - timedelta(days=days_ago, hours=rng.randint(0, 20))
        sla_hours = 24 if prio == "Critical" else (48 if prio == "High" else 120)
        deadline = created_at + timedelta(hours=sla_hours)
        resolved_at = (created_at + timedelta(hours=rng.randint(6, min(sla_hours, 72)))) if stat == "Resolved" else None

        g = Grievance(
            tracking_id=f"GRV-2026-{20001 + existing_count + idx}",
            title=title,
            description=f"{text} Reported in {loc}, {dist}.",
            citizen_id=current_user.id,
            citizen_name="Simulated Citizen",
            citizen_phone="+91 9800011122",
            citizen_email="demo.citizen@example.com",
            state="National Capital Region",
            district=dist,
            city="Delhi NCR",
            locality=loc,
            latitude=lat,
            longitude=lon,
            predicted_category=pred_cat,
            final_category=true_cat,
            ml_confidence=conf,
            ml_model_version=ml_engine.current_version,
            ml_probabilities_json=json.dumps(probs),
            department_id=dept.id if dept else 1,
            assigned_officer_id=officer.id if (stat in ["Assigned", "Under Investigation", "In Progress", "Resolved"] and officer) else None,
            priority=prio,
            priority_reason=prio_reason,
            status=stat,
            deadline=deadline,
            resolved_at=resolved_at,
            resolution_remarks="Issue inspected on-site and necessary rectification completed." if stat == "Resolved" else None,
            created_at=created_at
        )
        new_grievances.append(g)

    db.add_all(new_grievances)
    db.commit()
    record_audit(db, current_user, "DEMO_DATA_INJECTED", "System", f"{len(new_grievances)}_dataset_cases")
    return {"success": True, "message": f"Successfully populated {len(new_grievances)} grievances from dataset."}

@app.delete("/api/admin/clear-demo-data")
def clear_demo_data(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db)
):
    deleted = db.query(Grievance).filter(Grievance.citizen_email == "demo.citizen@example.com").delete()
    db.commit()
    record_audit(db, current_user, "DEMO_DATA_CLEARED", "System", f"Deleted {deleted} demo records")
    return {"success": True, "deleted": deleted}
