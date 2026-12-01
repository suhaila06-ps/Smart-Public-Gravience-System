from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    full_name: str = Field(..., min_length=2)
    phone: Optional[str] = None
    role: Optional[str] = "citizen"
    department_id: Optional[int] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    phone: Optional[str]
    department_id: Optional[int]
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class GrievanceCreate(BaseModel):
    title: str = Field(..., min_length=5, max_length=255)
    description: str = Field(..., min_length=10)
    state: Optional[str] = "National Capital Region"
    district: str = Field(..., min_length=2)
    city: str = Field(..., min_length=2)
    locality: str = Field(..., min_length=2)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    category: Optional[str] = None # Optional citizen category hint
    contact_phone: Optional[str] = None

class GrievanceStatusUpdate(BaseModel):
    status: str
    remarks: Optional[str] = None
    assigned_officer_id: Optional[int] = None
    resolution_evidence_url: Optional[str] = None

class GrievancePriorityUpdate(BaseModel):
    priority: str
    reason: str

class GrievanceAssignmentUpdate(BaseModel):
    department_id: Optional[int] = None
    officer_id: Optional[int] = None
    remarks: Optional[str] = None

class GrievanceRemarkCreate(BaseModel):
    remark: str = Field(..., min_length=2)
    is_internal_only: bool = False

class GrievanceFeedbackCreate(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comments: Optional[str] = None
    is_satisfied: bool = True
    request_reopen: bool = False

class DepartmentCreate(BaseModel):
    name: str
    code: str
    description: Optional[str] = None
    sla_hours_critical: Optional[int] = 24
    sla_hours_high: Optional[int] = 48
    sla_hours_medium: Optional[int] = 120
    sla_hours_low: Optional[int] = 240

class MLPredictRequest(BaseModel):
    text: str = Field(..., min_length=3)

class MLTrainRequest(BaseModel):
    dataset_name: Optional[str] = "ichangemycity_complaints_2019_2022.csv"
    text_column: str = "description"
    target_column: str = "category_title"
    test_size: float = 0.2
    version_label: Optional[str] = None
    expected_checksum: Optional[str] = None
    encoding: Optional[str] = None
