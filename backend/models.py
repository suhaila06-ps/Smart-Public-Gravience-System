import os
import json
from datetime import datetime, timezone
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, Float, Boolean, DateTime, ForeignKey, Index
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./smart_grievances.db")

# For SQLite, enable check_same_thread=False
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ----------------- Models -----------------

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False)  # admin, dept_admin, officer, citizen
    phone = Column(String(50), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationships
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    department = relationship("Department", back_populates="members")
    assigned_grievances = relationship("Grievance", back_populates="assigned_officer", foreign_keys="Grievance.assigned_officer_id")
    submitted_grievances = relationship("Grievance", back_populates="citizen", foreign_keys="Grievance.citizen_id")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")

class Department(Base):
    __tablename__ = "departments"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), unique=True, nullable=False)
    code = Column(String(50), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    sla_hours_critical = Column(Integer, default=24)
    sla_hours_high = Column(Integer, default=48)
    sla_hours_medium = Column(Integer, default=120)
    sla_hours_low = Column(Integer, default=240)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    members = relationship("User", back_populates="department")
    grievances = relationship("Grievance", back_populates="department")

class GrievanceCategory(Base):
    __tablename__ = "grievance_categories"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    default_priority = Column(String(50), default="Medium")
    is_active = Column(Boolean, default=True)

class Grievance(Base):
    __tablename__ = "grievances"
    
    id = Column(Integer, primary_key=True, index=True)
    tracking_id = Column(String(50), unique=True, index=True, nullable=False) # e.g. GRV-2026-00001
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    
    # Citizen Info
    citizen_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    citizen_name = Column(String(255), nullable=True)
    citizen_phone = Column(String(50), nullable=True)
    citizen_email = Column(String(255), nullable=True)
    
    # Location
    state = Column(String(100), default="National Capital Region")
    district = Column(String(100), nullable=False)
    city = Column(String(100), nullable=False)
    locality = Column(String(255), nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    
    # Classification & Assignment
    citizen_selected_category = Column(String(100), nullable=True)
    predicted_category = Column(String(100), nullable=True)
    final_category = Column(String(100), nullable=False)
    ml_confidence = Column(Float, default=0.0)
    ml_model_version = Column(String(50), default="v1")
    ml_probabilities_json = Column(Text, nullable=True)
    
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    assigned_officer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    # Priority & Status
    priority = Column(String(50), default="Medium")  # Critical, High, Medium, Low
    priority_reason = Column(String(255), nullable=True)
    status = Column(String(50), default="Submitted") # Submitted, AI Classified, Assigned, Under Investigation, In Progress, Resolved, Rejected, Closed
    is_escalated = Column(Boolean, default=False)
    escalation_reason = Column(Text, nullable=True)
    
    # SLA & Deadlines
    deadline = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolution_remarks = Column(Text, nullable=True)
    resolution_evidence_url = Column(String(500), nullable=True)
    
    # Duplicate tracking
    is_duplicate = Column(Boolean, default=False)
    duplicate_of_id = Column(Integer, ForeignKey("grievances.id"), nullable=True)
    
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    citizen = relationship("User", foreign_keys=[citizen_id], back_populates="submitted_grievances")
    department = relationship("Department", back_populates="grievances")
    assigned_officer = relationship("User", foreign_keys=[assigned_officer_id], back_populates="assigned_grievances")
    status_history = relationship("GrievanceStatusHistory", back_populates="grievance", cascade="all, delete-orphan", order_by="GrievanceStatusHistory.created_at.asc()")
    remarks = relationship("GrievanceRemark", back_populates="grievance", cascade="all, delete-orphan", order_by="GrievanceRemark.created_at.asc()")
    attachments = relationship("GrievanceAttachment", back_populates="grievance", cascade="all, delete-orphan")
    feedback = relationship("GrievanceFeedback", uselist=False, back_populates="grievance", cascade="all, delete-orphan")

class GrievanceStatusHistory(Base):
    __tablename__ = "grievance_status_history"
    
    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id"), nullable=False)
    old_status = Column(String(50), nullable=True)
    new_status = Column(String(50), nullable=False)
    action_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action_by_name = Column(String(255), nullable=True)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    grievance = relationship("Grievance", back_populates="status_history")

class GrievanceRemark(Base):
    __tablename__ = "grievance_remarks"
    
    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    author_name = Column(String(255), nullable=False)
    author_role = Column(String(50), nullable=False)
    remark = Column(Text, nullable=False)
    is_internal_only = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    grievance = relationship("Grievance", back_populates="remarks")

class GrievanceAttachment(Base):
    __tablename__ = "grievance_attachments"
    
    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id"), nullable=False)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_type = Column(String(100), nullable=True)
    file_size_bytes = Column(Integer, default=0)
    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    grievance = relationship("Grievance", back_populates="attachments")

class GrievanceFeedback(Base):
    __tablename__ = "grievance_feedback"
    
    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id"), unique=True, nullable=False)
    rating = Column(Integer, nullable=False) # 1 to 5
    comments = Column(Text, nullable=True)
    is_satisfied = Column(Boolean, default=True)
    request_reopen = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    grievance = relationship("Grievance", back_populates="feedback")

class DuplicateGrievance(Base):
    __tablename__ = "duplicate_grievances"
    
    id = Column(Integer, primary_key=True, index=True)
    primary_grievance_id = Column(Integer, ForeignKey("grievances.id"), nullable=False)
    duplicate_grievance_id = Column(Integer, ForeignKey("grievances.id"), nullable=False)
    similarity_score = Column(Float, nullable=False)
    detected_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    verified_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    is_verified = Column(Boolean, default=False)

class EscalationHistory(Base):
    __tablename__ = "escalation_history"
    
    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id"), nullable=False)
    escalated_from_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    escalated_to_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reason = Column(Text, nullable=False)
    previous_priority = Column(String(50), nullable=True)
    new_priority = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class Notification(Base):
    __tablename__ = "notifications"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    grievance_id = Column(Integer, ForeignKey("grievances.id"), nullable=True)
    is_read = Column(Boolean, default=False)
    notification_type = Column(String(50), default="status_update")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="notifications")

class MLTrainingHistory(Base):
    __tablename__ = "ml_training_history"
    
    id = Column(Integer, primary_key=True, index=True)
    version = Column(String(50), unique=True, nullable=False)
    dataset_name = Column(String(255), nullable=False)
    total_samples = Column(Integer, nullable=False)
    train_samples = Column(Integer, nullable=False)
    test_samples = Column(Integer, nullable=False)
    accuracy = Column(Float, nullable=False)
    f1_macro = Column(Float, nullable=False)
    precision_macro = Column(Float, nullable=False)
    recall_macro = Column(Float, nullable=False)
    metrics_json = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True)
    trained_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class AuditLog(Base):
    __tablename__ = "audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True)
    user_email = Column(String(255), nullable=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(String(100), nullable=True)
    details = Column(Text, nullable=True)
    ip_address = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class SystemSetting(Base):
    __tablename__ = "system_settings"
    
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

def init_db():
    Base.metadata.create_all(bind=engine)
