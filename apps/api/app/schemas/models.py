"""API sözleşmesi. Değişince `npm run contract` çalıştırılır."""

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

Speaker = Literal["narrator", "facilitator"]
AudioMode = Literal["auto", "local"]
InputKind = Literal["text", "image", "audio", "video"]
ImageRole = Literal["atmosphere", "place", "person", "object"]
Style = Literal["ruya", "analog", "suluboya"]
BlurLevel = Literal["light", "medium", "heavy"]
RefineMode = Literal["auto", "single", "divergent"]
VideoSource = Literal["tree", "direct"]
VideoDurationMode = Literal["short", "story30"]
JobStatus = Literal["idle", "running", "done", "error"]


# ---------- Kişi kasası (sadece yerelde) ----------


class Relative(BaseModel):
    name: str = Field(description="Gerçek isim. Dışarı gönderilmez.")
    role: str = Field(description="Dışarıya giden karşılığı, ör. 'babası', 'eşi', 'arkadaşı'.")


class Consent(BaseModel):
    audio: bool = Field(
        default=False, description="Ses kaydı yazıya dökülmek için fal'a gönderilebilir."
    )
    likeness: bool = Field(
        default=False,
        description="Fotoğraflardaki yüzler bulanıklaştırılmadan referans olarak kullanılabilir.",
    )
    research: bool = Field(
        default=True, description="Yer ve dönem için web araştırması yapılabilir."
    )


class PersonIn(BaseModel):
    display_name: str
    birth_year: int | None = None
    hometown: str | None = Field(default=None, description="Şehir düzeyinde. Açık adres yazılmaz.")
    relatives: list[Relative] = []
    sensitive_terms: list[str] = Field(
        default=[], description="Her zaman maskelenecek ek kelimeler (sokak adı, okul adı...)."
    )
    consent: Consent = Consent()


class Person(PersonIn):
    id: str


# ---------- Anı ----------


class Finding(BaseModel):
    type: str
    count: int


class InterviewSegment(BaseModel):
    start: float
    end: float
    text: str


class InterviewCandidate(BaseModel):
    memory_id: str = ""
    title: str
    summary: str
    segments: list[int]
    contradictions: list[str] = []


class ImageMeta(BaseModel):
    width: int = 0
    height: int = 0
    faces_blurred: int = 0
    blur_applied: bool = True
    exif_stripped: bool = True
    role: ImageRole = "atmosphere"


class MemoryInput(BaseModel):
    segments: list[InterviewSegment] = []
    candidates: list[InterviewCandidate] = []
    processing_seconds: float = 0

    id: str
    kind: InputKind
    speaker: Speaker | None = None
    redacted_text: str = Field(default="", description="Dışarıya giden, maskelenmiş metin.")
    local_text: str = Field(
        default="", description="Maskeler geri açılmış hali; sadece yerelde gösterilir."
    )
    file: str | None = Field(default=None, description="Yerel dosya yolu (/media altında).")
    safe_file: str | None = Field(default=None, description="Yüzleri bulanık, EXIF'siz kopya.")
    caption_redacted: str = Field(
        default="", description="Girdinin maskelenmiş kullanıcı açıklaması."
    )
    caption_local: str = Field(
        default="", description="Maskesiz kullanıcı açıklaması; yalnız uygulamada gösterilir."
    )
    image_role: ImageRole | None = None
    image_meta: ImageMeta | None = None
    findings: list[Finding] = []
    note: str = ""


class PersonSketch(BaseModel):
    role: str
    age: str = ""
    look: str = ""


class Sensory(BaseModel):
    light: str = ""
    weather: str = ""
    sounds: str = ""
    smells: str = ""
    colors: str = ""


class Moment(BaseModel):
    caption: str = Field(description="Türkçe kısa açıklama")
    visual_en: str = Field(description="Görsel modeli için İngilizce sahne tarifi")
    motion_en: str = Field(default="", description="Video için yavaş hareket tarifi")


class MemoryCard(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _drop_nulls(cls, data: Any) -> Any:
        """Model boş alanları null döndürebiliyor; varsayılan değer kullanılsın."""
        if isinstance(data, dict):
            data = {k: v for k, v in data.items() if v is not None}
            if isinstance(data.get("sensory"), dict):
                data["sensory"] = {k: v for k, v in data["sensory"].items() if v is not None}
            for list_key in ("people", "moments"):
                if isinstance(data.get(list_key), list):
                    data[list_key] = [
                        {k: v for k, v in item.items() if v is not None}
                        if isinstance(item, dict)
                        else item
                        for item in data[list_key]
                    ]
        return data

    title: str
    era_year: int | None = None
    era_label: str = ""
    place: str = ""
    season: str = ""
    time_of_day: str = ""
    scene: str = ""
    people: list[PersonSketch] = []
    action: str = ""
    objects: list[str] = []
    sensory: Sensory = Sensory()
    emotion: str = ""
    moments: list[Moment] = []
    follow_up_questions: list[str] = []
    search_queries: list[str] = []
    narration: str = ""
    music_en: str = ""
    ambient_en: str = ""


class Source(BaseModel):
    title: str
    url: str
    extract: str = ""


class Research(BaseModel):
    queries: list[str] = []
    sources: list[Source] = []
    era_notes_en: str = ""
    era_notes_tr: str = ""


class GenImage(BaseModel):
    id: str
    kind: Literal["draft", "refine"]
    moment: int = 0
    parent_id: str | None = None
    round_id: str = ""
    branch_label: str = ""
    depth: int = 0
    feedback: str = ""
    prompt: str = ""
    url: str = Field(description="Yerel kopya (/media/...)")
    raw_url: str = Field(default="", description="Rüya filtresi öncesi ham çıktı")
    remote_url: str = ""
    model: str = ""
    ambient_id: str = ""


class GenVideo(BaseModel):
    id: str
    image_id: str
    moment: int = 0
    source: VideoSource = "tree"
    duration_mode: VideoDurationMode = "short"
    ambient_id: str = ""
    prompt: str = ""
    url: str
    remote_url: str = ""
    duration_ms: int = 0


class Film(BaseModel):
    url: str = ""
    remote_url: str = ""
    narration_url: str = ""
    music_url: str = ""


class VoiceClip(BaseModel):
    url: str = Field(description="Sesin yerel medya adresi")
    duration_ms: int


class AmbientSound(BaseModel):
    id: str
    url: str
    raw_url: str = ""
    remote_url: str = ""
    prompt: str = ""
    description_tr: str = ""
    layers: list[str] = []
    duration_sec: int = 15
    model: str = ""
    sound_signature: str = ""


class Egress(BaseModel):
    at: str
    endpoint: str
    purpose: str
    preview: str = Field(description="Gönderilen içeriğin maskelenmiş özeti")
    files: list[str] = []
    cost_usd: float = 0


class Job(BaseModel):
    status: JobStatus = "idle"
    error: str = ""


class InterviewAttempt(BaseModel):
    id: str
    index: int
    strategy: Literal["draft", "edit"] = "draft"
    parent_attempt_id: str | None = None
    status: Literal["pending", "accepted", "rejected"] = "pending"
    prompt: str = ""
    summary_tr: str = ""
    feedback_tr: str = ""
    url: str = ""
    raw_url: str = ""
    remote_url: str = ""
    model: str = ""
    ambient_id: str = ""


class InterviewTurn(BaseModel):
    id: str
    role: Literal["ai", "user"]
    text: str
    verdict: Literal["start", "ask", "yes_refine", "yes_done", "no_retry", "clarify"] = "ask"
    reason: str = ""
    proposals: list[str] = Field(default_factory=list)
    attempt_id: str | None = None
    audio_url: str = ""
    duration_ms: int = 0


class VoiceInterview(BaseModel):
    active: bool = False
    completed: bool = False
    current_attempt_id: str | None = None
    last_accepted_attempt_id: str | None = None
    promoted_image_id: str | None = None
    attempts: list[InterviewAttempt] = Field(default_factory=list)
    turns: list[InterviewTurn] = Field(default_factory=list)


class Memory(BaseModel):
    id: str
    person_id: str
    title: str = "Yeni anı"
    created_at: str
    style: Style = "ruya"
    blur_level: BlurLevel = "medium"
    inputs: list[MemoryInput] = []
    card: MemoryCard | None = None
    research: Research | None = None
    images: list[GenImage] = []
    selected: dict[int, str] = Field(default={}, description="moment index -> seçili görsel id")
    videos: list[GenVideo] = []
    ambient_sounds: list[AmbientSound] = []
    film: Film = Film()
    speech_clips: dict[str, VoiceClip] = Field(default_factory=dict)
    egress: list[Egress] = []
    tokens: dict[str, str] = Field(
        default={}, description="Maske jetonu -> gerçek değer. Sadece yerelde."
    )
    prompt_answers: dict[str, str] = Field(
        default_factory=dict, description="Prompt gücü sorularına verilen cevaplar."
    )
    interview: VoiceInterview = Field(default_factory=VoiceInterview)
    cost_usd: float = 0
    jobs: dict[str, Job] = {}


class InterviewReplyResponse(BaseModel):
    memory: Memory
    reply_turn: InterviewTurn | None = None
    job_started: bool = False


class MemoryCreate(BaseModel):
    person_id: str
    title: str = "Yeni anı"


class TextInput(BaseModel):
    text: str


class DraftRequest(BaseModel):
    style: Style = "ruya"
    blur_level: BlurLevel = "medium"
    moment: int = Field(default=0, ge=0)
    count: int = Field(default=1, ge=1, le=4)
    ref_input_ids: list[str] | None = Field(
        default=None,
        description="Görsel referans olarak verilecek fotoğraf girdileri. Boş = varsayılan davranış.",
    )


class RefineRequest(BaseModel):
    image_id: str | None = Field(
        default=None,
        description="Hedef görsel düğümü. Verilmezse `moment` için seçili daldan devam eder.",
    )
    moment: int = Field(default=0, ge=0)
    feedback: str
    blur_level: BlurLevel | None = None
    mode: RefineMode = "auto"
    count: int | None = Field(default=None, ge=1, le=3)
    ref_input_ids: list[str] | None = Field(
        default=None,
        description="Görsel referans olarak verilecek fotoğraf girdileri. Boş = varsayılan davranış.",
    )


class TreeNode(BaseModel):
    image: GenImage
    is_selected: bool = False
    on_active_path: bool = False
    children: list["TreeNode"] = []


TreeNode.model_rebuild()


class MomentTree(BaseModel):
    moment: int
    selected_id: str | None = None
    active_path_ids: list[str] = []
    active_path: list[GenImage] = []
    pending_round_id: str = ""
    pending_choice_ids: list[str] = []
    roots: list[TreeNode] = []
    node_count: int = 0


class MemoryTreeResponse(BaseModel):
    memory_id: str
    moments: list[MomentTree] = []


class SelectRequest(BaseModel):
    image_id: str


class AnimateRequest(BaseModel):
    image_id: str | None = Field(
        default=None,
        description="Hedef görsel düğümü. Verilmezse `moment` için seçili dal canlandırılır.",
    )
    moment: int = Field(default=0, ge=0)
    motion_hint: str = Field(default="", description="İsteğe bağlı hareket/atmosfer yönlendirmesi.")
    blur_level: BlurLevel | None = None
    with_ambient: bool = True
    duration_mode: VideoDurationMode = "short"


class DirectVideoRequest(BaseModel):
    moment: int = Field(default=0, ge=0)
    style: Style = "ruya"
    blur_level: BlurLevel = "medium"
    motion_hint: str = Field(default="", description="İsteğe bağlı hareket/atmosfer yönlendirmesi.")
    ref_input_ids: list[str] | None = Field(
        default=None,
        description="Seçili referans fotoğraf girdileri. Boş = varsayılan fotoğraflar.",
    )
    with_ambient: bool = True
    duration_mode: VideoDurationMode = "short"


class AmbientRequest(BaseModel):
    narration: str | None = None
    duration: int = Field(default=15, ge=5, le=30)
    muffled: bool = True


class RedactPreview(BaseModel):
    redacted_text: str
    local_text: str
    findings: list[Finding]


class ModelInfo(BaseModel):
    role: str
    endpoint: str
    why: str
    price: str


class Config(BaseModel):
    styles: dict[str, str]
    blur_levels: dict[str, str] = {}
    models: list[ModelInfo]


class PromptOption(BaseModel):
    id: str
    label: str


class PromptQuestion(BaseModel):
    key: str
    label_tr: str
    question_tr: str
    impact: int
    options: list[PromptOption]
    unsure_id: str = "unsure"
    unsure_label: str = "Emin değilim"


class PromptStrengthItem(BaseModel):
    key: str
    label_tr: str
    score: int
    max_score: int
    status: Literal["present", "answered", "unsure", "missing"]


class PromptStrengthResponse(BaseModel):
    memory_id: str
    score: int
    target_score: int = 70
    ready: bool
    answered_count: int = 0
    max_questions: int = 4
    breakdown: list[PromptStrengthItem] = []
    next_question: PromptQuestion | None = None
    remaining_questions: list[PromptQuestion] = []


class PromptAnswerRequest(BaseModel):
    question_key: str
    option_id: str
