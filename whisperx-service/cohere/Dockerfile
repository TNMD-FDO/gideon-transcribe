# The Cohere Transcribe image (Phase 1 chapter 7, ADR 0035): Cohere
# Transcribe 2.0, which writes the words of an upload, in a container of its
# own beside the WhisperX service. It cannot share the recogniser's image:
# the model needs Transformers 5.27.1 and Qwen3-ASR's package pins 4.57.6.
# The stack is the one the trial ran, written down in
# docs/research/cohere-transcribe-image.md: the same base as the other GPU
# images, a newer torch on the same CUDA 12.8 runtime, and every package at
# the version the counts were made on. Do not bump anything casually.
FROM nvidia/cuda:12.8.2-base-ubuntu24.04@sha256:b382332b575435b081b805b15b3aa1779a350a4e513f4d0449b4d7ad098e94ff

LABEL org.opencontainers.image.title="Gideon Transcribe Cohere Transcribe"
LABEL org.opencontainers.image.description="Cohere Transcribe 2.0, served to the WhisperX service on its private network."
LABEL org.opencontainers.image.source="https://github.com/TNMD-FDO/gideon-transcribe"
LABEL org.opencontainers.image.licenses="CC0-1.0"

# Ubuntu 24.04's Python 3.12, the version the trial ran, and the sound
# library soundfile reads with. As in the other images, the apt packages
# come from the distribution, fixed by the base digest.
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 \
      python3-venv \
      libsndfile1 \
      ca-certificates \
 && rm -rf /var/lib/apt/lists/*

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:${PATH}"
RUN python3 -m venv "${VIRTUAL_ENV}"

# torch in a layer of its own (the release workflow's 10 GB layer limit),
# then the pins.
COPY requirements-torch.txt /tmp/requirements-torch.txt
RUN pip install --no-cache-dir -r /tmp/requirements-torch.txt

COPY requirements.txt requirements-held.txt /tmp/
RUN pip install --no-cache-dir -c /tmp/requirements-held.txt -r /tmp/requirements.txt

# The model's classes must import, not merely install, against this torch:
# a mismatch fails here, at build, and not at the first recording. The
# weights are not in the image.
RUN python -c "import torch, torchaudio, soundfile, soxr, accelerate; from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor"

# The container runs as the office's own account (Compose's `user:`), which
# has no entry in the image's passwd file; torch's compile machinery asks
# the account's name and its cache folder, so both are given here.
ENV HOME=/tmp MPLCONFIGDIR=/tmp/matplotlib \
    USER=cohere LOGNAME=cohere \
    TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor

# The same mounted model folder as the WhisperX service: the pull fetches
# the model there by revision, and this container reads it offline.
# USE_HUB_KERNELS=NO: Transformers 5 would otherwise ask the hub for
# compiled kernels at load, which an offline container cannot do and which
# nothing here needs.
ENV HF_HOME=/models/hf \
    TORCH_HOME=/models/torch \
    CUDA_CACHE_PATH=/models/cuda-cache \
    CUDA_CACHE_MAXSIZE=4294967296 \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    USE_HUB_KERNELS=NO \
    TOKENIZERS_PARALLELISM=false \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY server.py /opt/cohere/
WORKDIR /opt/cohere
EXPOSE 8300
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8300", "--workers", "1"]
