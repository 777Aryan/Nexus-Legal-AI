"""CPU-only inference with the local quantized T5 and MiniLM exports."""

from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODELS_DIR = Path(__file__).resolve().parents[3] / "data" / "models"
T5_DIR = MODELS_DIR / "t5-small"
MINILM_DIR = MODELS_DIR / "all-MiniLM-L6-v2"


def cpu_session(path: Path) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


@lru_cache(maxsize=1)
def load_minilm():
    tokenizer = Tokenizer.from_file(str(MINILM_DIR / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding()
    return tokenizer, cpu_session(MINILM_DIR / "model.onnx")


def embed_passages(texts: list[str]) -> list[list[float]]:
    tokenizer, model = load_minilm()
    encoded = tokenizer.encode_batch(texts)
    mask = np.asarray([row.attention_mask for row in encoded], dtype=np.int64)
    inputs = {
        "input_ids": np.asarray([row.ids for row in encoded], dtype=np.int64),
        "attention_mask": mask,
        "token_type_ids": np.asarray([row.type_ids for row in encoded], dtype=np.int64),
    }
    hidden = model.run(["last_hidden_state"], {i.name: inputs[i.name] for i in model.get_inputs()})[0]
    pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
    norms = np.linalg.norm(pooled, axis=1, keepdims=True)
    return (pooled / np.maximum(norms, 1e-12)).astype(np.float32).tolist()


@lru_cache(maxsize=1)
def load_t5():
    tokenizer = Tokenizer.from_file(str(T5_DIR / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    return tokenizer, cpu_session(T5_DIR / "encoder.onnx"), cpu_session(T5_DIR / "decoder.onnx")


def t5_generate(text: str, task: str = "summarize", max_new_tokens: int = 96) -> str:
    tokenizer, encoder, decoder = load_t5()
    encoded = tokenizer.encode(f"{task}: {text.strip()}")
    mask = np.asarray([encoded.attention_mask], dtype=np.int64)
    hidden = encoder.run(
        ["last_hidden_state"],
        {"input_ids": np.asarray([encoded.ids], dtype=np.int64), "attention_mask": mask},
    )[0]
    start_token = tokenizer.token_to_id("<pad>")
    end_token = tokenizer.token_to_id("</s>")
    tokens = [start_token]
    min_tokens = min(12, len(encoded.ids) // 3, max_new_tokens) if task == "summarize" else 0
    for step in range(max_new_tokens):
        logits = decoder.run(
            ["logits"],
            {
                "input_ids": np.asarray([tokens], dtype=np.int64),
                "encoder_hidden_states": hidden,
            },
        )[0]
        next_logits = logits[0, -1]
        if step < min_tokens:
            next_logits[end_token] = -np.inf
        token = int(np.argmax(next_logits))
        if token == end_token:
            break
        tokens.append(token)
    return tokenizer.decode(tokens, skip_special_tokens=True).strip()
