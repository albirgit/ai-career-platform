"""embed_texts(texts): turn each text into 384 numbers.

Runs all-MiniLM-L6-v2 with ONNX Runtime instead of the sentence-transformers library. It is the
same model, but needs far less memory, so the app fits in Streamlit's 1 GB.
"""
import os
from functools import lru_cache
from pathlib import Path

import numpy as np

from .skills import clean_text, normalise_skills, skill_label

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
MAX_TOKENS = 256  # the model's own limit, about 200 words
BATCH_SIZE = 16


def load_tokenizer(file):
    from tokenizers import Tokenizer  # version 1.0 dropped these functions, see requirements.txt

    tokenizer = Tokenizer.from_file(str(file))
    tokenizer.enable_truncation(MAX_TOKENS)
    tokenizer.enable_padding()
    return tokenizer


class Embedder:
    def __init__(self, model_file, tokenizer_file):
        import onnxruntime

        self.tokenizer = load_tokenizer(tokenizer_file)
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = min(os.cpu_count() or 1, 4)
        options.enable_cpu_mem_arena = False  # gives memory back after each batch
        self.session = onnxruntime.InferenceSession(str(model_file), options, providers=["CPUExecutionProvider"])
        self.inputs = [i.name for i in self.session.get_inputs()]

    def encode(self, texts) -> np.ndarray:
        vectors = np.zeros((len(texts), 384), dtype=np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # similar lengths run faster
        for start in range(0, len(order), BATCH_SIZE):
            batch = order[start:start + BATCH_SIZE]
            encoded = self.tokenizer.encode_batch([texts[i] for i in batch])
            mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
            values = {
                "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            words = self.session.run(None, {name: values[name] for name in self.inputs})[0]
            weights = mask[..., None].astype(np.float32)
            average = (words * weights).sum(axis=1) / weights.sum(axis=1)
            vectors[batch] = average / np.maximum(np.linalg.norm(average, axis=1, keepdims=True), 1e-9)
        return vectors


@lru_cache(maxsize=1)
def load_model() -> Embedder:
    """Load the model once per process. The first call ever downloads about 90 MB.

    ML_MODEL_PATH can point to a folder that holds model.onnx and tokenizer.json.
    """
    folder = os.getenv("ML_MODEL_PATH")
    if folder:
        return Embedder(Path(folder) / "model.onnx", Path(folder) / "tokenizer.json")
    from huggingface_hub import hf_hub_download
    return Embedder(hf_hub_download(MODEL_NAME, "onnx/model.onnx"),
                    hf_hub_download(MODEL_NAME, "tokenizer.json"))


def embed_texts(texts: list[str]) -> list[list[float]]:
    """One list of 384 numbers per text, in the same order. Each vector has length 1."""
    if isinstance(texts, str):
        raise TypeError("embed_texts needs a list of texts, not a single string")
    texts = [text if isinstance(text, str) else "" for text in texts]
    return load_model().encode(texts).tolist() if texts else []


# The model only reads about the first 200 words, so the important part comes first.

def job_text(job: dict) -> str:
    """The text to embed for a job: title, then skills, then description."""
    skills = ", ".join(skill_label(s) for s in normalise_skills(job.get("skills"))[:20])
    description = " ".join(clean_text(job.get("description")).split())[:1200]
    parts = [clean_text(job.get("title")), f"Skills: {skills}" if skills else "", description]
    return ". ".join(p for p in parts if p)


def profile_text(profile: dict) -> str:
    """The text to embed for a CV, built only from the parse_cv() profile."""
    skills = ", ".join(skill_label(s) for s in (profile.get("skills") or [])[:25])
    education = "; ".join(map(str, (profile.get("education") or [])[:1]))
    projects = "; ".join(str(p)[:200] for p in (profile.get("projects") or [])[:4])
    parts = [f"Skills: {skills}" if skills else "", education, projects]
    return ". ".join(p for p in parts if p)
