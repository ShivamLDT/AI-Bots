"""Speech Service - Speech-to-Text and Text-to-Speech Integration"""
import os
import io
import asyncio
import tempfile
from typing import Optional
from loguru import logger
from app.config import settings


class SpeechService:
    """Handles Speech-to-Text and Text-to-Speech operations using OpenAI Whisper API"""
    
    def __init__(self):
        # Initialize OpenAI client for Whisper API
        self._openai_client = None
        self._pyttsx3_engine = None
        
        if settings.openai_api_key:
            try:
                from openai import OpenAI
                # Create client with timeout configuration
                self._openai_client = OpenAI(
                    api_key=settings.openai_api_key,
                    timeout=30.0  # 30 second timeout for API calls
                )
                logger.info("Speech Service initialized - Using OpenAI Whisper API (STT) and pyttsx3 (TTS)")
            except ImportError:
                logger.error("OpenAI package not installed. Install with: pip install openai")
                logger.warning("Falling back to local Whisper (may have poor Hindi support)")
                self._whisper_model = None
        else:
            logger.warning("OpenAI API key not set. Whisper API will not work. Set OPENAI_API_KEY in .env")
            self._whisper_model = None
    
    
    async def transcribe_audio(
        self,
        audio_data: bytes,
        language: str = "en",
        mime_type: str = "audio/webm"
    ) -> str:
        """
        Convert audio to text using OpenAI Whisper API
        
        Args:
            audio_data: Raw audio bytes (supports webm, wav, mp3, m4a, etc.)
            language: Language code (en for English/Hinglish, hi for Hindi)
            mime_type: MIME type of the audio (e.g., audio/webm, audio/wav)
        
        Returns:
            Transcribed text
        """
        try:
            # Prefer OpenAI Whisper API (better Hindi/Hinglish support)
            if self._openai_client:
                return await self._transcribe_openai_whisper_api(audio_data, language, mime_type)
            else:
                # Fallback to local Whisper if API key not set
                logger.warning("OpenAI API key not set, falling back to local Whisper")
                return await self._transcribe_whisper_local(audio_data, language, mime_type)
        except Exception as e:
            logger.error(f"Error in transcribe_audio: {e}")
            raise
    
    async def _transcribe_openai_whisper_api(self, audio_data: bytes, language: str, mime_type: str = "audio/webm") -> str:
        """Transcribe using OpenAI Whisper API (better Hindi/Hinglish support)"""
        try:
            # Map MIME type to file extension
            mime_to_ext = {
                "audio/webm": "webm",
                "audio/wav": "wav",
                "audio/mpeg": "mp3",
                "audio/mp4": "m4a",
                "audio/ogg": "ogg",
                "audio/flac": "flac"
            }
            extension = mime_to_ext.get(mime_type, "webm")
            
            # Save audio to temp file (OpenAI API requires file upload)
            temp_file = tempfile.NamedTemporaryFile(suffix=f".{extension}", delete=False)
            temp_file.write(audio_data)
            temp_path = temp_file.name
            temp_file.close()
            
            try:
                # Run API call in thread pool with timeout (it's a blocking HTTP call)
                loop = asyncio.get_event_loop()
                
                def _transcribe():
                    with open(temp_path, "rb") as audio_file:
                        # STRICT prompt: Use ONLY English/Roman characters, no Devanagari, Urdu, or other scripts
                        prompt_text = (
                            "IMPORTANT: Transcribe this audio using ONLY English letters and Roman characters. "
                            "Do NOT use Devanagari script (हां), Urdu script (ہاں), or any other non-English characters. "
                            "For Hindi/Hinglish words, use Romanized spelling with English letters only. "
                            "Examples of correct format: 'Haan', 'Nahi', 'Theek hai', 'Bilkul', 'Kariyo', 'Bhai', 'Shuru'. "
                            "Wrong formats to avoid: 'हां', 'ہاں', 'ठीक'. "
                            "ONLY output English letters, spaces, and basic punctuation. NO other scripts allowed."
                        )
                        
                        # OpenAI client timeout is already set during initialization
                        transcription = self._openai_client.audio.transcriptions.create(
                            model="whisper-1",
                            file=audio_file,
                            language=None,  # Auto-detect (best for Hinglish!)
                            response_format="text",
                            temperature=0.0,  # More deterministic
                            prompt=prompt_text  # Strict guide: English/Roman characters only
                        )
                    return transcription
                
                # Run with overall timeout of 35 seconds (including file I/O)
                transcript = await asyncio.wait_for(
                    loop.run_in_executor(None, _transcribe),
                    timeout=35.0
                )
                
                # Clean up temp file
                os.unlink(temp_path)
                
                transcript = transcript.strip()
                
                # Convert any Devanagari script to Romanized Hindi if present
                transcript = self._convert_to_romanized(transcript)
                
                logger.info(f"OpenAI Whisper API transcript (Romanized): {transcript}")
                return transcript
                
            except asyncio.TimeoutError:
                logger.error(f"Transcription timeout after 35 seconds for file: {temp_path}")
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                raise Exception("Transcription timeout - audio file may be too long or API is slow. Please try again.")
            except Exception as e:
                # Clean up temp file on error
                logger.error(f"Error during transcription: {type(e).__name__}: {e}")
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                raise
                
        except Exception as e:
            logger.error(f"OpenAI Whisper API error: {e}")
            raise
    
    async def _transcribe_whisper_local(self, audio_data: bytes, language: str, mime_type: str = "audio/webm") -> str:
        """Fallback: Transcribe using local Whisper (if API not available)"""
        try:
            import whisper
            import soundfile as sf
            import numpy as np
            import tempfile
            import subprocess
            import os
            
            if self._whisper_model is None:
                # Load model (base is fast, small is more accurate)
                model_size = settings.whisper_model_size
                logger.info(f"Loading Whisper model: {model_size}")
                self._whisper_model = whisper.load_model(model_size)
            
            # Whisper needs audio in a format it can read
            # For webm, we'll convert to wav using ffmpeg or pydub
            audio_array = None
            sample_rate = None
            temp_input_path = None
            temp_output_path = None
            
            try:
                # Try direct reading first (works for wav)
                if mime_type == "audio/wav":
                    audio_io = io.BytesIO(audio_data)
                    audio_array, sample_rate = sf.read(audio_io)
                else:
                    # For webm or other formats, convert to wav
                    logger.debug(f"Converting {mime_type} to wav")
                    
                    # Save input to temp file
                    suffix = '.webm' if 'webm' in mime_type else '.mp3' if 'mp3' in mime_type else '.wav'
                    temp_input_file = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
                    temp_input_file.write(audio_data)
                    temp_input_path = temp_input_file.name
                    temp_input_file.close()
                    
                    # Create output wav file
                    temp_output_file = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
                    temp_output_path = temp_output_file.name
                    temp_output_file.close()
                    
                    # Convert using ffmpeg (system command)
                    try:
                        subprocess.run([
                            'ffmpeg', '-i', temp_input_path,
                            '-ar', '16000',  # 16kHz sample rate
                            '-ac', '1',      # Mono
                            '-f', 'wav',
                            temp_output_path,
                            '-y',  # Overwrite
                            '-loglevel', 'error'  # Quiet
                        ], check=True, capture_output=True, timeout=10)
                        
                        # Read converted file
                        audio_array, sample_rate = sf.read(temp_output_path)
                        logger.debug(f"Successfully converted {mime_type} to wav")
                        
                    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as e:
                        logger.warning(f"ffmpeg conversion failed: {e}. Trying pydub fallback...")
                        # Fallback: try pydub if available
                        try:
                            from pydub import AudioSegment
                            audio_segment = AudioSegment.from_file(temp_input_path)
                            audio_segment = audio_segment.set_frame_rate(16000).set_channels(1)
                            audio_array = np.array(audio_segment.get_array_of_samples(), dtype=np.float32)
                            audio_array = audio_array / (1 << 15)  # Normalize int16 to float32
                            sample_rate = 16000
                        except ImportError:
                            raise Exception("Need ffmpeg or pydub to convert audio. Install: apt-get install ffmpeg OR pip install pydub")
            
            finally:
                # Cleanup temp files
                for path in [temp_input_path, temp_output_path]:
                    if path and os.path.exists(path):
                        try:
                            os.unlink(path)
                        except:
                            pass
            
            # Convert to mono if stereo
            if len(audio_array.shape) > 1:
                audio_array = audio_array.mean(axis=1)
            
            # Ensure float32 and normalize
            if audio_array.dtype != np.float32:
                audio_array = audio_array.astype(np.float32)
            
            # Normalize to [-1, 1] range if needed
            max_val = np.max(np.abs(audio_array))
            if max_val > 1.0:
                audio_array = audio_array / max_val
            
            # Run in thread pool (Whisper is CPU-intensive)
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                lambda: self._whisper_model.transcribe(
                    audio_array,
                    language="en" if language.startswith("en") else "hi",
                    fp16=False,
                    task="transcribe"
                )
            )
            
            transcript = result["text"].strip()
            logger.info(f"Whisper STT transcript: {transcript}")
            return transcript
            
        except Exception as e:
            logger.error(f"Whisper STT error: {e}")
            raise
    
    # ==================== UTILITY METHODS ====================
    
    def _convert_to_romanized(self, text: str) -> str:
        """
        Convert ANY non-English script (Devanagari, Urdu, Arabic, etc.) to Romanized form.
        Ensures output uses ONLY English/Roman characters.
        """
        import re
        
        # Check for non-English scripts
        # Devanagari: \u0900-\u097F
        # Urdu/Arabic: \u0600-\u06FF, \u0750-\u077F, \u08A0-\u08FF, \uFB50-\uFDFF, \uFE70-\uFEFF
        # Other Indic scripts: \u0980-\u09FF (Bengali), etc.
        
        devanagari_pattern = r'[\u0900-\u097F]+'
        urdu_arabic_pattern = r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+'
        other_indic_pattern = r'[\u0980-\u09FF\u0A00-\u0A7F\u0A80-\u0AFF]+'  # Bengali, Gurmukhi, etc.
        
        has_non_english = bool(re.search(devanagari_pattern + '|' + urdu_arabic_pattern + '|' + other_indic_pattern, text))
        
        if not has_non_english:
            # Already in Romanized form or English - just clean up
            return self._clean_text(text)
        
        logger.warning(f"Detected non-English script in transcript, converting to Romanized: {text[:50]}")
        
        # Common word mappings (Devanagari, Urdu to Romanized)
        # Order matters: longer phrases first, then shorter words
        transliteration_map = {
            # Urdu/Persian Arabic script (check first)
            'ہاں بھائی بلکل کیا ہے': 'Haan bhai bilkul kya hai',
            'ہاں بھائی': 'Haan bhai',
            'ہاں': 'Haan', 'ہا': 'Haa',
            'نہیں': 'Nahi', 'نہی': 'Nahi', 'نا': 'Na',
            'بھائی': 'Bhai', 'بھای': 'Bhai',
            'بلکل': 'Bilkul', 'بالکل': 'Bilkul',
            'کیا ہے': 'Kya hai', 'کیا': 'Kya',
            'ہے': 'Hai',
            # Devanagari Hindi - longer phrases first
            'हाबाई': 'Haan bhai',
            'करते हैं': 'Karte hain', 'करते': 'Karte',
            'पाइगर': 'Tiger', 'ताओंस': 'Towns',
            'हां': 'Haan', 'हाँ': 'Haan', 'हा': 'Haa',
            'नहीं': 'Nahi', 'नही': 'Nahi', 'ना': 'Na',
            'ठीक': 'Theek', 'टीक': 'Teek',
            'है': 'Hai', 'हैं': 'Hain', 'हैंं': 'Hain',
            'बिल्कुल': 'Bilkul', 'बिलकुल': 'Bilkul',
            'भाई': 'Bhai', 'भायी': 'Bhayi',
            'करियो': 'Kariyo', 'करो': 'Karo',
            'शुरू': 'Shuru', 'शुरु': 'Shuru',
            'स्टार्ट': 'Start',
        }
        
        # Try word-level replacement first
        result = text
        for script_text, romanized in transliteration_map.items():
            result = result.replace(script_text, romanized)
        
        # If still has non-English scripts, try transliteration library
        if re.search(devanagari_pattern + '|' + urdu_arabic_pattern + '|' + other_indic_pattern, result):
            try:
                from indic_transliteration import sanscript
                from indic_transliteration.sanscript import transliterate
                
                # Convert Devanagari and other Indic scripts
                if re.search(devanagari_pattern, result):
                    result = transliterate(result, sanscript.DEVANAGARI, sanscript.IAST)
                    # Convert IAST to simpler Romanized form
                    result = result.replace('ā', 'aa').replace('ī', 'ee').replace('ū', 'oo')
                    result = result.replace('ś', 'sh').replace('ṣ', 'sh').replace('ñ', 'n')
                    result = result.replace('ṛ', 'ri').replace('ṝ', 'rii').replace('ḷ', 'li')
                
                # Note: Urdu/Arabic script transliteration is more complex
                # For now, we'll remove remaining Arabic/Urdu characters and log warning
                if re.search(urdu_arabic_pattern, result):
                    logger.warning("Urdu/Arabic script detected - removing. Consider adding Urdu transliteration.")
                    result = re.sub(urdu_arabic_pattern, '[transcribed]', result)
                    
            except ImportError:
                logger.warning("indic-transliteration not available. Install with: pip install indic-transliteration")
                # Fallback: remove non-English characters and warn
                result = re.sub(devanagari_pattern + '|' + urdu_arabic_pattern + '|' + other_indic_pattern, '[?]', result)
                logger.error(f"Could not transliterate. Removed non-English script: {result[:100]}")
        
        # Final cleanup: remove any remaining non-ASCII characters (except basic punctuation)
        result = self._clean_text(result)
        
        return result
    
    def _clean_text(self, text: str) -> str:
        """Clean text to keep only English letters, numbers, spaces, and basic punctuation"""
        import re
        # Keep: English letters (a-z, A-Z), numbers (0-9), spaces, and basic punctuation (. , ? ! - ' : ;)
        # Remove everything else including Devanagari punctuation (।), Urdu punctuation, etc.
        cleaned = re.sub(r'[^a-zA-Z0-9\s.,?!\-\':;]', '', text)
        # Replace Devanagari danda (।) with period if present
        cleaned = cleaned.replace('।', '.')
        # Replace multiple spaces with single space
        cleaned = re.sub(r'\s+', ' ', cleaned)
        # Remove leading/trailing spaces
        cleaned = cleaned.strip()
        return cleaned
    
    # ==================== TEXT-TO-SPEECH ====================
    
    async def generate_speech(self, text: str) -> bytes:
        """
        Convert text to speech audio using pyttsx3
        
        Args:
            text: Text to convert
        
        Returns:
            Audio data as bytes (WAV format)
        """
        try:
            return await self._generate_speech_pyttsx3(text)
        except Exception as e:
            logger.error(f"Error in generate_speech: {e}")
            raise
    
    async def _generate_speech_pyttsx3(self, text: str) -> bytes:
        """Generate speech using pyttsx3 (offline)"""
        try:
            import pyttsx3
            import tempfile
            import os
            
            # Check if espeak is available (required for pyttsx3 on Linux)
            try:
                import subprocess
                subprocess.run(['which', 'espeak'], check=True, capture_output=True)
            except (subprocess.CalledProcessError, FileNotFoundError):
                raise Exception(
                    "espeak not found. Install it with: sudo apt-get install espeak espeak-data libespeak1\n"
                    "Or use a different TTS provider. TTS will be disabled."
                )
            
            # Create temporary file
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
                temp_path = temp_file.name
            
            # Run in thread pool (pyttsx3 is blocking)
            loop = asyncio.get_event_loop()
            
            def _generate():
                if self._pyttsx3_engine is None:
                    try:
                        self._pyttsx3_engine = pyttsx3.init()
                    except Exception as e:
                        if 'libespeak' in str(e).lower() or 'espeak' in str(e).lower():
                            raise Exception(
                                "espeak library not installed. Install with:\n"
                                "  sudo apt-get install espeak espeak-data libespeak1\n"
                                f"Original error: {e}"
                            )
                        raise
                
                # Configure voice
                self._pyttsx3_engine.setProperty('rate', 150)  # Speed
                self._pyttsx3_engine.setProperty('volume', 0.9)  # Volume
                
                # Try to set Indian English voice if available
                voices = self._pyttsx3_engine.getProperty('voices')
                for voice in voices:
                    if 'india' in voice.name.lower() or 'english' in voice.name.lower():
                        self._pyttsx3_engine.setProperty('voice', voice.id)
                        break
                
                # Save to file
                self._pyttsx3_engine.save_to_file(text, temp_path)
                self._pyttsx3_engine.runAndWait()
            
            await loop.run_in_executor(None, _generate)
            
            # Read audio file
            with open(temp_path, 'rb') as f:
                audio_data = f.read()
            
            # Clean up
            os.unlink(temp_path)
            
            logger.info(f"pyttsx3 TTS generated {len(audio_data)} bytes")
            return audio_data
            
        except Exception as e:
            logger.error(f"pyttsx3 TTS error: {e}")
            raise
    
    # ==================== UTILITY METHODS ====================
    
    def get_available_providers(self) -> dict:
        """Get list of available speech providers"""
        return {
            "stt": {
                "openai_whisper_api": self._openai_client is not None,
                "local_whisper": True,  # Fallback available
            },
            "tts": {
                "pyttsx3": True,  # Requires espeak
            }
        }


# Global speech service instance
speech_service = SpeechService()

