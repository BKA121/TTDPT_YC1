"""Hợp đồng Pydantic object dùng chung (sửa cần thống nhất cả nhóm).

Quy ước: dung lượng tính bằng byte, thời gian bằng giây, bitrate bằng kbit/s,
đường dẫn là đường dẫn tương đối so với gốc project.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.config import ID_PATTERN, to_media_url

Identifier = Annotated[str, Field(pattern=ID_PATTERN)]
RateControl = Literal["qscale", "bitrate"]


class StrictModel(BaseModel):
    """Từ chối trường lạ để phát hiện sớm sai lệch hợp đồng."""

    model_config = ConfigDict(extra="forbid")


class EncodingConfig(StrictModel):
    gop_size: int = Field(ge=1, le=600)
    b_frames: int = Field(ge=0, le=16)
    mbd: int = Field(ge=0, le=2, description="MB decision của FFmpeg: 0=simple, 1=bits, 2=rd")
    rate_control: RateControl
    qscale: int | None = Field(default=None, ge=1, le=31)
    bitrate_kbps: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def check_rate_control(self) -> "EncodingConfig":
        if self.rate_control == "qscale":
            if self.qscale is None or self.bitrate_kbps is not None:
                raise ValueError("Chế độ qscale: cần qscale và không được đặt bitrate_kbps.")
        elif self.bitrate_kbps is None or self.qscale is not None:
            raise ValueError("Chế độ bitrate: cần bitrate_kbps và không được đặt qscale.")
        return self


class EncodingResult(StrictModel):
    experiment_id: Identifier
    video_id: Identifier
    params: EncodingConfig
    reference_path: str
    encoded_path: str
    raw_size_bytes: int = Field(gt=0, description="Dung lượng pixel chưa nén của video tham chiếu")
    encoded_size_bytes: int = Field(gt=0)
    duration_sec: float = Field(gt=0)
    encode_time_sec: float = Field(ge=0)
    compression_ratio: float = Field(gt=0, description="raw_size_bytes / encoded_size_bytes")


class EvaluationResult(StrictModel):
    experiment_id: Identifier
    psnr_db: float = Field(ge=0, allow_inf_nan=False)
    ssim: float = Field(ge=-1, le=1)
    preview_path: str
    reference_preview_path: str

    def to_public(self) -> "EvaluationResult":
        """Bản trả về trình duyệt: đường dẫn preview được đổi thành URL media."""
        return self.model_copy(
            update={
                "preview_path": to_media_url(self.preview_path),
                "reference_preview_path": to_media_url(self.reference_preview_path),
            }
        )


def _check_same_experiment(encoding: EncodingResult, evaluation: EvaluationResult) -> None:
    if encoding.experiment_id != evaluation.experiment_id:
        raise ValueError("Kết quả mã hóa và đánh giá không cùng experiment_id.")


class ExperimentResult(StrictModel):
    experiment_id: Identifier
    encoding: EncodingResult
    evaluation: EvaluationResult
    saving_percent: float = Field(le=100, description="Âm nếu file nén lớn hơn video chưa nén")
    actual_bitrate_kbps: float = Field(gt=0)

    @model_validator(mode="after")
    def check_experiment_id(self) -> "ExperimentResult":
        _check_same_experiment(self.encoding, self.evaluation)
        if self.experiment_id != self.encoding.experiment_id:
            raise ValueError("experiment_id không khớp với kết quả mã hóa.")
        return self

    def to_public(self) -> "ExperimentResult":
        return self.model_copy(update={"evaluation": self.evaluation.to_public()})


# --- Request / response của REST API ---


class UploadResponse(StrictModel):
    video_id: Identifier
    filename: str
    size_bytes: int = Field(gt=0)
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    duration_sec: float | None = None


class EncodeRequest(StrictModel):
    video_id: Identifier
    params: EncodingConfig


class RunRequest(StrictModel):
    video_id: Identifier
    scenarios: list[EncodingConfig] = Field(min_length=1)


class ImportRequest(StrictModel):
    encoding: EncodingResult
    evaluation: EvaluationResult

    @model_validator(mode="after")
    def check_experiment_id(self) -> "ImportRequest":
        _check_same_experiment(self.encoding, self.evaluation)
        return self
