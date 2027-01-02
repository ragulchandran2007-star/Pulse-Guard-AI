from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MachineStatus = Literal["active", "maintenance", "inactive", "retired"]
DataSource = Literal["simulated", "physical_iot"]
FaultScenario = Literal["normal", "bearing_wear", "cooling_failure", "overload"]
RiskLevel = Literal["healthy", "attention", "critical"]
AlertSeverity = Literal["warning", "critical"]
AlertStatus = Literal["open", "acknowledged", "resolved"]
InspectionPriority = Literal["low", "medium", "high", "critical"]
InspectionStatus = Literal["scheduled", "completed", "cancelled"]


# ---------- Machine Schemas ----------

class MachineCreate(BaseModel):
    machine_code: str = Field(..., min_length=2, max_length=50, examples=["CNC-001"])
    name: str = Field(..., min_length=2, max_length=120, examples=["CNC Lathe #1"])
    machine_type: str = Field(..., min_length=2, max_length=80, examples=["CNC Lathe"])
    location: str = Field(default="Main Workshop", min_length=2, max_length=120)
    total_operating_hours: float = Field(default=0.0, ge=0.0)


class MachineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    machine_type: str | None = Field(default=None, min_length=2, max_length=80)
    location: str | None = Field(default=None, min_length=2, max_length=120)
    status: MachineStatus | None = None
    total_operating_hours: float | None = Field(default=None, ge=0.0)


class MachineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_code: str
    name: str
    machine_type: str
    location: str
    status: str
    is_active: bool
    total_operating_hours: float
    last_maintenance_at: datetime | None
    hours_since_last_maintenance: float
    maintenance_count: int
    installed_at: datetime
    created_at: datetime
    updated_at: datetime


# ---------- Technician Schemas ----------

class TechnicianCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120, examples=["Riya Sharma"])
    specialty: str = Field(..., min_length=2, max_length=80, examples=["Hydraulics"])
    email: str = Field(..., min_length=5, max_length=160, examples=["riya@workshop.local"])
    is_available: bool = True
    shift_window: str = Field(default="09:00-17:00", min_length=3, max_length=60)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Please provide a valid email address.")
        return cleaned


class TechnicianResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    specialty: str
    email: str
    is_available: bool
    shift_window: str
    created_at: datetime


# ---------- Maintenance History Schemas ----------

class MaintenanceCreate(BaseModel):
    machine_id: int = Field(..., gt=0)
    technician_id: int | None = Field(default=None, gt=0)
    fault_type: str = Field(..., min_length=2, max_length=100, examples=["Bearing Wear"])
    action_taken: str = Field(..., min_length=3, max_length=2000, examples=["Replaced spindle bearing and lubricated shaft."])
    downtime_hours: float = Field(default=0.0, ge=0.0)
    cost: float = Field(default=0.0, ge=0.0)
    performed_at: datetime | None = None


class MaintenanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    technician_id: int | None
    fault_type: str
    action_taken: str
    downtime_hours: float
    cost: float
    performed_at: datetime
    created_at: datetime


# ---------- Sensor Reading Schemas ----------

class SensorIngestRequest(BaseModel):
    machine_id: int = Field(..., gt=0)
    temperature_c: float = Field(..., ge=-20.0, le=250.0, examples=[68.4])
    vibration_mm_s: float = Field(..., ge=0.0, le=100.0, examples=[2.35])
    load_percent: float = Field(..., ge=0.0, le=150.0, examples=[74.2])
    operating_hours: float = Field(..., ge=0.0, examples=[125.4])
    data_source: DataSource = Field(..., examples=["simulated"])
    fault_scenario: FaultScenario | None = Field(default=None)
    recorded_at: datetime | None = None


class SensorReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    temperature_c: float
    vibration_mm_s: float
    load_percent: float
    operating_hours: float
    data_source: DataSource
    fault_scenario: str | None
    recorded_at: datetime


# ---------- Simulator Control Schemas ----------

class SimulatorStartRequest(BaseModel):
    interval_seconds: float = Field(default=2.0, ge=0.5, le=60.0)
    seed: int = Field(default=42, ge=0)
    scenario: FaultScenario = Field(default="normal")


class SimulatorScenarioRequest(BaseModel):
    machine_id: int | None = Field(default=None, gt=0, description="Omit to set scenario for all machines")
    scenario: FaultScenario


class SimulatorStatusResponse(BaseModel):
    running: bool
    interval_seconds: float
    seed: int
    default_scenario: FaultScenario
    machine_scenarios: dict[int, str]
    readings_generated: int


# ---------- Prediction Schemas ----------

class PredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    reading_id: int | None
    failure_probability: float
    risk_level: RiskLevel
    predicted_fault_type: str
    model_version: str
    data_source: DataSource
    predicted_at: datetime


class PredictionTestRequest(BaseModel):
    machine_label: str = Field(default="Workshop Machine", min_length=1, max_length=80)
    temperature_c: float = Field(..., ge=-20.0, le=350.0, examples=[172.0])
    vibration_mm_s: float = Field(..., ge=0.0, le=150.0, examples=[41.5])
    load_percent: float = Field(..., ge=0.0, le=250.0, examples=[101.0])
    hours_since_maintenance: float = Field(..., ge=0.0, examples=[12.0])


class PredictionTestResponse(BaseModel):
    machine_label: str
    failure_probability: float
    risk_level: RiskLevel
    predicted_fault_type: str
    model_version: str
    recommendation: str


# ---------- Alert Schemas ----------

class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    severity: AlertSeverity
    title: str
    message: str
    status: AlertStatus
    data_source: DataSource
    created_at: datetime
    resolved_at: datetime | None


# ---------- Inspection Schedule Schemas ----------

class InspectionCreate(BaseModel):
    machine_id: int = Field(..., gt=0)
    technician_id: int = Field(..., gt=0)
    priority: InspectionPriority = "medium"
    scheduled_start: datetime
    scheduled_end: datetime
    notes: str = Field(default="", max_length=1000)


class InspectionStatusUpdate(BaseModel):
    status: InspectionStatus


class InspectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    machine_id: int
    technician_id: int
    priority: InspectionPriority
    status: InspectionStatus
    scheduled_start: datetime
    scheduled_end: datetime
    notes: str
    created_at: datetime


# ---------- System Settings Schemas ----------

class SystemSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warning_prob_threshold: float
    critical_prob_threshold: float
    temp_warning_c: float
    vibration_warning_mm_s: float
    updated_at: datetime


class SystemSettingsUpdate(BaseModel):
    warning_prob_threshold: float | None = Field(default=None, gt=0.0, lt=1.0)
    critical_prob_threshold: float | None = Field(default=None, gt=0.0, lt=1.0)
    temp_warning_c: float | None = Field(default=None, gt=0.0, le=200.0)
    vibration_warning_mm_s: float | None = Field(default=None, gt=0.0, le=100.0)


# ---------- Auth Schemas ----------

class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_auth_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Please provide a valid email address.")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_login_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UserUpdate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)


class TechnicianUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    specialty: str | None = Field(default=None, min_length=2, max_length=80)
    is_available: bool | None = None
    shift_window: str | None = Field(default=None, min_length=3, max_length=60)


class MaintenanceUpdate(BaseModel):
    fault_type: str | None = Field(default=None, min_length=2, max_length=100)
    action_taken: str | None = Field(default=None, min_length=3, max_length=2000)
    downtime_hours: float | None = Field(default=None, ge=0.0)
    cost: float | None = Field(default=None, ge=0.0)
