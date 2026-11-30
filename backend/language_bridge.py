"""
language_bridge.py - Safe, Low-RAM Assamese/Indic to English Translation Bridge.

Complies strictly with Hardware & System Safety Locks:
1. Zero GPU / Zero Integrated GPU: Forces providers=["CPUExecutionProvider"].
2. Zero Training / Fine-Tuning: Read-only INT8 inference only.
3. Zero Forbidden Packages: Never imports forbidden ML/training frameworks.
4. Strict CPU & Thermal Ceiling: intra_op_num_threads=2, inter_op_num_threads=1,
   GraphOptimizationLevel.ORT_ENABLE_BASIC.

"""

from __future__ import annotations

import os
import sys
import re
import json
import time
import unicodedata
import logging
from pathlib import Path
from functools import lru_cache
from typing import Dict, Any, List, Optional, Tuple

import numpy as np

logger = logging.getLogger("neurobuddyy.language_bridge")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] [LanguageBridge] %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


class LanguageBridge:
    """
    Singleton translation bridge supporting Local CPU (IndicTrans2 INT8 ONNX),
    Bhashini Cloud API, and Zero-Server-RAM Browser Mode descriptors.
    """
    _instance: Optional[LanguageBridge] = None
    _initialized: bool = False

    def __new__(cls) -> LanguageBridge:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self.reload_config()
        self._onnx_sessions_loaded = False
        self._enc_session = None
        self._dec_session = None
        self._dec_past_session = None
        self._src_tokenizer = None
        self._tgt_tokenizer = None
        self._tokenizer_meta: Dict[str, Any] = {}
        self._decoder_start_id: int = 2
        self._eos_id: int = 2
        self._num_layers: int = 18
        self._model_local_dir: Optional[Path] = None
        self._call_count: int = 0
        self._cache_hits: int = 0
        self._initialized = True

    def reload_config(self) -> None:
        """Reload configuration from environment variables."""
        self.engine: str = os.getenv("TRANSLATOR_ENGINE", "local_cpu").strip().lower()
        self.model_id: str = os.getenv(
            "TRANSLATOR_MODEL_ID",
            "hari31416/indictrans2-indic-en-dist-200M-ONNX-int8"
        ).strip()
        
        # Bhashini Configuration (Option B)
        self.bhashini_user_id: str = os.getenv("BHASHINI_USER_ID", "").strip()
        self.bhashini_api_key: str = os.getenv("BHASHINI_API_KEY", "").strip()
        self.bhashini_pipeline_id: str = os.getenv("BHASHINI_PIPELINE_ID", "").strip()
        self.bhashini_inference_key: str = os.getenv("BHASHINI_INFERENCE_KEY", "").strip()
        
        # Max token limit per sentence chunk
        self.max_chunk_tokens: int = int(os.getenv("TRANSLATOR_MAX_CHUNK_TOKENS", "120"))
        
        logger.info(
            "Configuration: engine='%s', model_id='%s', bhashini_ready=%s",
            self.engine, self.model_id, bool(self.bhashini_api_key)
        )

    # =========================================================================
    # 1. INSTANT LANGUAGE DETECTION & SCRIPT IDENTIFICATION
    # =========================================================================
    @staticmethod
    def detect_script(text: str) -> str:
        """
        Detect script via Unicode ranges:
        - Assamese / Bengali (\\u0980-\\u09FF) -> 'asm_Beng'
        - Devanagari / Hindi (\\u0900-\\u097F) -> 'hin_Deva'
        - Latin / English / other -> 'eng_Latn' (triggers 0 ms fast bypass)
        """
        if not text:
            return "eng_Latn"

        beng_count = 0
        deva_count = 0
        latin_count = 0

        for ch in text:
            cp = ord(ch)
            if 0x0980 <= cp <= 0x09FF:
                beng_count += 1
            elif 0x0900 <= cp <= 0x097F:
                deva_count += 1
            elif ('A' <= ch <= 'Z') or ('a' <= ch <= 'z'):
                latin_count += 1

        # If any Indic script is prominently used, classify accordingly
        if beng_count > 0 and beng_count >= deva_count:
            return "asm_Beng"
        if deva_count > 0:
            return "hin_Deva"
        return "eng_Latn"

    # =========================================================================
    # 2. PRE-TRANSLATION HYGIENE (CRITICAL FOR SPOKEN ASSAMESE)
    # =========================================================================
    @staticmethod
    def clean_text_for_translation(text: str) -> str:
        """
        Pre-translation hygiene:
        - Normalize Unicode (NFC)
        - Convert Assamese / Bengali Dari (।) to period
        - Strip stray zero-width characters (ZWJ, ZWNJ, BOM)
        - Collapse repeated speech-recognition stutters and whitespace
        - Standardize colloquial Assamese spoken words to semantic roots
        """
        if not text:
            return ""

        # Step 1: Normalize Unicode (NFC)
        text = unicodedata.normalize("NFC", text)

        # Step 2: Strip stray zero-width characters
        for zwc in ("\u200b", "\u200c", "\u200d", "\ufeff", "\u00a0"):
            text = text.replace(zwc, " ")

        # Step 3: Collapse repeated speech stutters (e.g., 'মই মই' -> 'মই', 'বৰ বৰ' -> 'বৰ')
        text = re.sub(r"\b(\w+)(?:\s+\1\b)+", r"\1", text, flags=re.UNICODE)

        # Step 4: Assamese spoken colloquial idioms / symptom mappings
        colloquial_map = {
            "ভাগৰুৱা": "ক্লান্ত",                   # bhagoruwa -> klanto (tired)
            "ভাগৰ লাগিছে": "ক্লান্ত অনুভৱ কৰিছোঁ",
            "মূৰৰ বিষ": "মাথাৰ বিষ",               # head pain -> headache
            "মূৰ বিষাইছে": "মাথাৰ বিষ হৈছে",
            "মূৰ বিষ": "মাথাৰ বিষ",
            "বিষাইছে": "বিষ হৈছে",                 # hurting
            "মূৰ ঘূৰণি": "মাথা ঘূৰোৱা",            # dizziness
            "পেটৰ কামোৰণি": "পেটৰ বিষ",            # stomach cramps
        }
        for k, v in colloquial_map.items():
            text = text.replace(k, v)

        # Step 5: Collapse extra whitespace
        text = re.sub(r"[ \t]+", " ", text).strip()
        return text

    @staticmethod
    def transliterate_to_devanagari(text: str) -> str:
        """
        Transliterates Assamese/Bengali text to the shared Brahmic Devanagari space
        required by IndicTrans2 internal tokenizer vocabulary.
        Preserves English/Latin characters, digits, and punctuation untouched.
        """
        # Specific Assamese / Bengali composite & unique characters
        text = text.replace("\u09CE", "\u0924\u094D")  # Khanda Ta (ৎ) -> त्
        text = text.replace("\u09F0", "\u0930")        # Assamese Ra (ৰ) -> र
        text = text.replace("\u09F1", "\u0935")        # Assamese Wa (ৱ) -> व
        text = text.replace("\u09DF", "\u092F")        # Yya (য়) -> य
        text = text.replace("\u09DC", "\u0921\u093C")  # Rra (ড়) -> ड़
        text = text.replace("\u09DD", "\u0922\u093C")  # Rrha (ঢ়) -> ढ़

        res: List[str] = []
        for ch in text:
            cp = ord(ch)
            # Bengali block 0x0980-0x09EF maps directly to Devanagari 0x0900-0x096F
            if 0x0980 <= cp <= 0x09EF:
                offset = cp - 0x0980
                if offset <= 0x6F:
                    res.append(chr(0x0900 + offset))
                else:
                    res.append(ch)
            else:
                res.append(ch)
        return "".join(res)

    # =========================================================================
    # 3. SMART SENTENCE CHUNKING (<120 TOKENS)
    # =========================================================================
    @staticmethod
    def chunk_sentences(text: str, max_chars: int = 350) -> List[str]:
        """
        Splits multi-sentence input cleanly at sentence boundaries (।, ., ?, !, \\n),
        keeping chunks under ~120 tokens (~350 characters) to prevent memory spikes
        or model context overflow.
        """
        text = text.strip()
        if not text:
            return []

        # Split along sentence terminators while preserving them
        pattern = re.compile(r"([^।\.!\?\n]+[।\.!\?\n]*)", re.UNICODE)
        raw_parts = [p.strip() for p in pattern.findall(text) if p.strip()]

        if not raw_parts:
            return [text]

        chunks: List[str] = []
        current = ""

        for part in raw_parts:
            if not current:
                current = part
            elif len(current) + len(part) + 1 <= max_chars:
                current += " " + part
            else:
                chunks.append(current)
                current = part

        if current:
            chunks.append(current)

        return chunks

    # =========================================================================
    # 4. PLAIN-ENGLISH POST-PROCESSING
    # =========================================================================
    @staticmethod
    def post_process_english(text: str) -> str:
        """
        Cleans extra spacing around punctuation, normalizes contractions,
        ensures clean sentence capitalization, and returns crisp plain English.
        """
        if not text:
            return ""

        text = text.strip()
        # Fix spacing before punctuation: "word ." -> "word."
        text = re.sub(r"\s+([,\.!?;:])", r"\1", text)
        # Fix contraction spacing: "can 't" -> "can't", "I 'm" -> "I'm"
        text = re.sub(r"\b(\w+)\s+['’]\s*(\w+)\b", r"\1'\2", text)
        # Fix opening quotes/brackets spacing: "( word )" -> "(word)"
        text = re.sub(r"\(\s+", "(", text)
        text = re.sub(r"\s+\)", ")", text)
        # Fix multiple spaces
        text = re.sub(r"\s{2,}", " ", text)

        # Capitalize first letter of each sentence
        sentences = re.split(r"([\.!\?]\s*)", text)
        capitalized = []
        for i in range(0, len(sentences), 2):
            s = sentences[i]
            if s:
                s = s[0].upper() + s[1:]
            capitalized.append(s)
            if i + 1 < len(sentences):
                capitalized.append(sentences[i + 1])

        out = "".join(capitalized).strip()
        return out

    # =========================================================================
    # 5. SINGLETON ONNX CPU INFERENCE SESSION
    # =========================================================================
    def _init_onnx_sessions(self) -> None:
        """
        Loads the INT8 ONNX encoder and decoder models lazily once.
        Strictly CPUExecutionProvider, zero GPU, and capped thread allocations.
        """
        if self._onnx_sessions_loaded:
            return

        import onnxruntime as ort
        from tokenizers import Tokenizer
        from huggingface_hub import snapshot_download

        t0 = time.time()
        logger.info("Initializing Safe INT8 ONNX CPU Session from '%s'...", self.model_id)

        # Download or resolve cached snapshot
        # huggingface_hub automatically uses local cache if files exist
        self._model_local_dir = Path(snapshot_download(
            repo_id=self.model_id,
            allow_patterns=["*.onnx", "*.onnx.data", "*.json"]
        ))

        # Strictly enforce safety lock: CPU execution provider & thread ceiling
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        opts.log_severity_level = 3  # Error only

        providers = ["CPUExecutionProvider"]

        logger.info("Loading encoder_model.onnx with providers=%s...", providers)
        self._enc_session = ort.InferenceSession(
            str(self._model_local_dir / "encoder_model.onnx"),
            sess_options=opts,
            providers=providers
        )

        logger.info("Loading decoder_model.onnx with providers=%s...", providers)
        self._dec_session = ort.InferenceSession(
            str(self._model_local_dir / "decoder_model.onnx"),
            sess_options=opts,
            providers=providers
        )

        logger.info("Loading decoder_with_past_model.onnx with providers=%s...", providers)
        self._dec_past_session = ort.InferenceSession(
            str(self._model_local_dir / "decoder_with_past_model.onnx"),
            sess_options=opts,
            providers=providers
        )

        # Fast JSON tokenizers (pure Rust/C wrappers, zero heavy dependencies)
        self._src_tokenizer = Tokenizer.from_file(str(self._model_local_dir / "tokenizer_src.json"))
        self._tgt_tokenizer = Tokenizer.from_file(str(self._model_local_dir / "tokenizer_tgt.json"))
        self._tokenizer_meta = json.loads(
            (self._model_local_dir / "tokenizer_meta.json").read_text(encoding="utf-8")
        )

        gen_cfg_path = self._model_local_dir / "generation_config.json"
        if gen_cfg_path.exists():
            gen_cfg = json.loads(gen_cfg_path.read_text(encoding="utf-8"))
            self._decoder_start_id = int(gen_cfg.get("decoder_start_token_id", 2))
            self._eos_id = int(gen_cfg.get("eos_token_id", 2))

        self._num_layers = (len(self._dec_session.get_outputs()) - 1) // 4
        self._onnx_sessions_loaded = True
        logger.info("Safe INT8 ONNX CPU sessions ready in %.2fs (num_layers=%d)", time.time() - t0, self._num_layers)

    def _past_feed(self, past_outputs: List[np.ndarray]) -> Dict[str, np.ndarray]:
        """Maps past key-values into ONNX feed dict for decoder_with_past."""
        feed: Dict[str, np.ndarray] = {}
        for i in range(self._num_layers):
            base = i * 4
            feed[f"past_key_values.{i}.decoder.key"] = past_outputs[base]
            feed[f"past_key_values.{i}.decoder.value"] = past_outputs[base + 1]
            feed[f"past_key_values.{i}.encoder.key"] = past_outputs[base + 2]
            feed[f"past_key_values.{i}.encoder.value"] = past_outputs[base + 3]
        return feed

    def _infer_single_sentence_onnx(self, text: str, src_lang: str = "asm_Beng", max_tokens: int = 128) -> str:
        """
        Executes safe greedy decode on a single preprocessed sentence using CPU ONNX.
        """
        self._init_onnx_sessions()

        # Build prompt with Flores-200 language tokens
        prompt = f"{src_lang} eng_Latn {text}"
        encoded = self._src_tokenizer.encode(prompt)

        # Clamp unknown tokens
        src_dict_size = self._tokenizer_meta.get("src_dict_size", 122706)
        unk_id = self._tokenizer_meta.get("unk_id", 3)

        input_ids = np.array(
            [[token_id if token_id < src_dict_size else unk_id for token_id in encoded.ids]],
            dtype=np.int64
        )
        attn_mask = np.array([encoded.attention_mask], dtype=np.int64)

        # 1. Encoder forward pass
        enc_out = self._enc_session.run(
            ["last_hidden_state"],
            {"input_ids": input_ids, "attention_mask": attn_mask}
        )[0]

        # 2. Decoder greedy autoregressive loop with KV cache
        decoder_input_ids = np.array([[self._decoder_start_id]], dtype=np.int64)
        output_ids: List[int] = [self._decoder_start_id]
        past_outputs = None

        for step in range(max_tokens):
            if step == 0:
                dec_out = self._dec_session.run(
                    None,
                    {
                        "input_ids": decoder_input_ids,
                        "encoder_hidden_states": enc_out,
                        "encoder_attention_mask": attn_mask,
                    }
                )
            else:
                dec_out = self._dec_past_session.run(
                    None,
                    {
                        "input_ids": decoder_input_ids,
                        "encoder_attention_mask": attn_mask,
                        **self._past_feed(past_outputs),
                    }
                )

            logits = dec_out[0]
            past_outputs = list(dec_out[1:])
            next_id = int(np.argmax(logits[0, -1, :]))
            output_ids.append(next_id)

            if next_id == self._eos_id:
                break
            decoder_input_ids = np.array([[next_id]], dtype=np.int64)

        # Decode tokens to English text
        tgt_dict_size = self._tokenizer_meta.get("tgt_dict_size", 32296)
        safe_ids = [token_id if token_id < tgt_dict_size else unk_id for token_id in output_ids]
        raw_decoded = self._tgt_tokenizer.decode(safe_ids, skip_special_tokens=True)
        return raw_decoded

    # =========================================================================
    # 6. BHASHINI CLOUD ADAPTER (OPTION B)
    # =========================================================================
    def _translate_via_bhashini(self, text: str, src_lang: str = "as") -> Optional[str]:
        """
        Official Bhashini API adapter (Option B) for 0 MB local load.
        Returns translated English string if successful, or None on failure.
        """
        if not self.bhashini_api_key or not self.bhashini_user_id:
            return None

        import requests
        try:
            # Map Flores code to Bhashini language code
            lang_map = {"asm_Beng": "as", "hin_Deva": "hi", "eng_Latn": "en"}
            bhashini_src = lang_map.get(src_lang, "as")

            url = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
            headers = {
                "User-Agent": "NeuroBuddyy-TranslationBridge/1.0",
                "Content-Type": "application/json",
                "Authorization": self.bhashini_api_key,
            }
            payload = {
                "pipelineTasks": [
                    {
                        "taskType": "translation",
                        "config": {
                            "language": {
                                "sourceLanguage": bhashini_src,
                                "targetLanguage": "en"
                            }
                        }
                    }
                ],
                "inputData": {
                    "input": [{"source": text}]
                }
            }

            resp = requests.post(url, json=payload, headers=headers, timeout=5.0)
            if resp.status_code == 200:
                data = resp.json()
                trans_list = data.get("pipelineResponse", [{}])[0].get("output", [])
                if trans_list and "target" in trans_list[0]:
                    return trans_list[0]["target"]
            logger.warning("Bhashini returned status %d: %s", resp.status_code, resp.text[:120])
        except Exception as e:
            logger.warning("Bhashini API call failed (%s); falling back to Local CPU.", str(e))
        return None

    # =========================================================================
    # 7. PUBLIC HIGH-LEVEL TRANSLATION API WITH LRU CACHE
    # =========================================================================
    @lru_cache(maxsize=512)
    def _cached_translate_chunk(self, chunk: str, src_lang: str) -> str:
        """
        Internal cached translation for a single clean chunk.
        Repeated queries return in <1ms with 0 CPU overhead.
        """
        # Option B: Cloud Bhashini check if configured
        if self.engine in ("bhashini", "cloud"):
            bhashini_out = self._translate_via_bhashini(chunk, src_lang=src_lang)
            if bhashini_out:
                return bhashini_out

        # Option A (Default): Local CPU INT8 ONNX
        transliterated = self.transliterate_to_devanagari(chunk)
        return self._infer_single_sentence_onnx(transliterated, src_lang=src_lang)

    def translate_to_english(
        self,
        raw_text: str,
        forced_lang: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Full 5-stage Translation Pipeline:
        1. Instant Language Detection & English Fast-Bypass
        2. Pre-Translation Hygiene (Unicode NFC, Dari, Zero-Width, Colloquial)
        3. Smart Sentence Chunking
        4. Singleton Execution + LRU Cache
        5. Plain-English Post-Processing

        Returns telemetry dictionary:
        {
            "ok": True,
            "original_text": "...",
            "english_text": "...",
            "detected_lang": "asm_Beng",
            "bypassed": False,
            "latency_ms": 14.2,
            "engine": "local_cpu"
        }
        """
        t0 = time.perf_counter()
        self._call_count += 1
        clean_input = (raw_text or "").strip()

        if not clean_input:
            return {
                "ok": True,
                "original_text": "",
                "english_text": "",
                "detected_lang": "eng_Latn",
                "bypassed": True,
                "latency_ms": 0.0,
                "engine": self.engine,
            }

        # Step 1: Language Detection & English Bypass
        detected = forced_lang or self.detect_script(clean_input)
        if detected == "eng_Latn":
            # 0 ms latency, 0 CPU overhead bypass for English text
            lat_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "original_text": raw_text,
                "english_text": clean_input,
                "detected_lang": "eng_Latn",
                "bypassed": True,
                "latency_ms": round(lat_ms, 2),
                "engine": self.engine,
            }

        # Step 2: Pre-Translation Hygiene
        hygienic_text = self.clean_text_for_translation(clean_input)

        # Step 3: Smart Sentence Chunking (<120 tokens per chunk)
        chunks = self.chunk_sentences(hygienic_text)
        translated_chunks: List[str] = []

        for chunk in chunks:
            # Check if chunk is purely punctuation/empty
            if not chunk or not any(c.isalnum() for c in chunk):
                continue
            translated = self._cached_translate_chunk(chunk, src_lang=detected)
            translated_chunks.append(translated)

        # Re-join chunks
        combined_raw = " ".join(translated_chunks)

        # Step 5: Plain-English Post-Processing
        final_english = self.post_process_english(combined_raw)
        lat_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "ok": True,
            "original_text": raw_text,
            "english_text": final_english,
            "detected_lang": detected,
            "bypassed": False,
            "latency_ms": round(lat_ms, 2),
            "engine": self.engine,
        }

    def get_status(self) -> Dict[str, Any]:
        """Provides non-sensitive telemetry and safety status."""
        import psutil
        process = psutil.Process()
        ram_mb = process.memory_info().rss / (1024 * 1024)

        return {
            "active": True,
            "engine": self.engine,
            "model_id": self.model_id,
            "sessions_loaded": self._onnx_sessions_loaded,
            "providers": ["CPUExecutionProvider"],
            "intra_op_num_threads": 2,
            "inter_op_num_threads": 1,
            "process_ram_mb": round(ram_mb, 2),
            "total_calls": self._call_count,
            "cache_info": self._cached_translate_chunk.cache_info()._asdict(),
        }


# Global Singleton instance
language_bridge = LanguageBridge()
