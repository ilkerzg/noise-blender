import hashlib
import os
from pathlib import Path

import fal
from fal.container import ContainerImage
from fal.toolkit import File
from pydantic import BaseModel, Field

BLENDER = "5.2.3"
HERE = Path(__file__).resolve().parent
SOURCES = {name: (HERE / name).read_text() for name in ("farm_worker.py", "bl_worker.py")}
CODE_HASH = hashlib.sha256(b"".join((HERE / n).read_bytes() for n in ("farm_app.py", "farm_worker.py",
                                                                        "bl_worker.py"))).hexdigest()[:12]

DOCKERFILE = f"""
FROM python:3.12-slim-bookworm
ENV NVIDIA_DRIVER_CAPABILITIES=all NVIDIA_VISIBLE_DEVICES=all DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \\
      libxi6 libxrender1 libxkbcommon0 libxkbcommon-x11-0 libsm6 libice6 libgl1 libegl1 libxxf86vm1 libxfixes3 \\
      libgomp1 libx11-6 libxext6 libxcursor1 libxinerama1 libxrandr2 libwayland-client0 libwayland-cursor0 \\
      libwayland-egl1 libdbus-1-3 libfontconfig1 libfreetype6 libglib2.0-0 libtbb12 \\
      ffmpeg xz-utils curl ca-certificates procps \\
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://download.blender.org/release/Blender{BLENDER.rsplit('.', 1)[0]}/blender-{BLENDER}-linux-x64.tar.xz \\
      | tar -xJ -C /opt && ln -s /opt/blender-{BLENDER}-linux-x64 /opt/blender && /opt/blender/blender --version
RUN pip install --no-cache-dir numpy opencv-python-headless OpenEXR OpenImageIO scipy imageio httpx
"""


class Job(BaseModel):
    mode: str = Field("chunk", description="chunk: finished mp4 of the frames; preview: finished JPEGs; refinish: "
                      "finish the kept slim EXRs of keep_exr again into a chunk (no render, no bundle)")
    bundle_files: dict = Field(default_factory=dict, description="{path under blender/: {url, sha}}: the shot and "
                               "every dependency")
    bundle_hash: str = ""
    blend: str = Field("", description="shot .blend path inside the bundle, e.g. shots/D2.blend")
    frames: list[int]
    res_x: int = Field(0, description="0: the file's resolution (finals 3840x2160); previews pick a 16:9 size")
    res_y: int = 0
    samples: int = Field(0, description="0: the shot file's samples")
    adaptive_threshold: float = Field(0, description="0: the shot file's adaptive sampling settings")
    denoiser: str = Field("", description="OPENIMAGEDENOISE | OPTIX | NONE; empty: the shot file's")
    finish_files: dict | None = Field(None, description="{path: {url, sha}}: the finish package (finish/...)")
    finish_hash: str | None = None
    finish_params: dict = Field(default_factory=dict, description="{frame: params} for the finish")
    raw: bool = Field(False, description="skip the finish: the beauty through the file's view transform")
    return_exr: bool = False
    write_exr: bool = Field(False, description="raw: also write the passes EXR (benchmarks), without returning it")
    jpeg_quality: int = 92
    max_first_frame_s: float = Field(0, description=">0: abort if the first frame takes longer (budget guard)")
    data_samples: int = Field(0, description="NOISE_DATA layer samples (0: noise_passes default)")
    data_pass: str = Field("single", description="single: NOISE_DATA renders with the beauty (DOF included) into "
                           "fNNNN.exr; separate: a second, sharp data render into dNNNN.exr (the shot's display sidecar)")
    persistent: bool = Field(True, description="Cycles persistent data between the frames of a job")
    cancel_key: str = Field("", description="the job stops when /data/noise-farm/cancel/<cancel_key> appears")
    keep_exr: str = Field("", description="chunks: keep each frame's slim EXR at /data/noise-farm/exr/<keep_exr>/; "
                          "refinish: read them from there")
    keep_exr_cap: float = Field(0, description="bytes: no keeping once the EXR store is above this")
    engine: str = Field("cycles", description="cycles | workbench | eevee (motion previews: raw, no passes)")
    wb_color: str = Field("", description="workbench colour type (MATERIAL default, OBJECT, RANDOM, ...)")
    clip: bool = Field(False, description="preview: return one 24 fps H.264 clip (frame numbers burnt in), no JPEGs")
    clip_label: str = Field("", description="clip: text burnt in before the frame number")
    name: str = "chunk"


class Result(BaseModel):
    video: File | None = None
    images: list[File] = []
    exrs: list[File] = Field([], description="return_exr: the EXR per frame (fNNNN.exr), as a one-member stored zip")
    data_exrs: list[File] = Field([], description="return_exr, data_pass separate: dNNNN.exr per frame, zipped")
    cameras: dict = Field({}, description="return_exr: {frame: noise_passes.camera_record} (fNNNN.cam.json)")
    stats: dict = {}


def zipped(path):
    import zipfile
    z = Path(path).with_suffix(".zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        zf.write(path, arcname="f")
    return File.from_path(str(z), content_type="application/zip")


class NoiseFarm(fal.App):
    num_gpus = 1
    machine_type = os.environ.get("NOISE_FARM_MACHINE", "GPU-RTXPRO6000")
    image = ContainerImage.from_dockerfile_str(DOCKERFILE)
    max_concurrency = int(os.environ.get("NOISE_FARM_MAX", "20"))
    min_concurrency = 0
    max_multiplexing = 1
    keep_alive = int(os.environ.get("NOISE_FARM_KEEPALIVE", "120"))
    request_timeout = 3600
    startup_timeout = 1800

    def setup(self):
        import importlib
        import sys
        code = Path("/tmp/noise-farm/code")
        code.mkdir(parents=True, exist_ok=True)
        for name, text in SOURCES.items():
            (code / name).write_text(text)
        sys.path.insert(0, str(code))
        farm_worker = importlib.import_module("farm_worker")
        self.worker = farm_worker.Worker()

    @fal.endpoint("/")
    def render(self, job: Job) -> Result:
        from fastapi import HTTPException
        try:
            out = self.worker.run(job.model_dump())
        except (RuntimeError, ValueError, KeyError, FileNotFoundError) as e:
            raise HTTPException(status_code=422, detail=str(e)[-6000:]) from e
        return Result(
            video=File.from_path(out["video"], content_type="video/mp4") if out.get("video") else None,
            images=[File.from_path(p, content_type="image/jpeg") for p in out.get("images", [])],
            exrs=[zipped(p) for p in out.get("exrs", [])],
            data_exrs=[zipped(p) for p in out.get("data_exrs", [])],
            cameras=out.get("cameras", {}),
            stats=dict(out["stats"], code=CODE_HASH),
        )
