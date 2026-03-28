"""
ARIA voice stack: microphone capture + Google STT + pyttsx3 TTS.
Used by avatar_center_widget.AriaAvatarCenter only.
"""

from __future__ import annotations

import os
import re
import threading

from PyQt6.QtCore import QObject, QThread, pyqtSignal


class VoiceState:
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"


class MicWorker(QThread):
    heard = pyqtSignal(str)
    failed = pyqtSignal(str)
    status = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        import speech_recognition as sr

        self._cancel.clear()

        r = sr.Recognizer()
        r.energy_threshold = 300
        r.dynamic_energy_threshold = True
        r.pause_threshold = 0.8
        r.non_speaking_duration = 0.5
        if hasattr(r, "phrase_threshold"):
            setattr(r, "phrase_threshold", 0.3)

        names = sr.Microphone.list_microphone_names()
        print("[MIC] Available microphones:")
        for i, name in enumerate(names):
            print(f"  [{i}] {name}")

        env_idx = (os.environ.get("ARIA_MIC_DEVICE_INDEX") or "").strip()
        mic_index: int | None = None
        if env_idx.isdigit():
            mic_index = int(env_idx)
            print(f"[MIC] Using ARIA_MIC_DEVICE_INDEX={mic_index}")

        def open_mic(idx: int | None):
            if idx is None:
                return sr.Microphone()
            return sr.Microphone(device_index=idx)

        if self._cancel.is_set():
            self.failed.emit("Listening cancelled.")
            return

        audio = None
        last_os_err: OSError | None = None

        try_indices: list[int | None] = [mic_index]
        if mic_index is None:
            try_indices = [None] + list(range(min(len(names), 8)))

        for idx in try_indices:
            if self._cancel.is_set():
                self.failed.emit("Listening cancelled.")
                return
            try:
                self.status.emit("CALIBRATING...")
                with open_mic(idx) as source:
                    r.adjust_for_ambient_noise(source, duration=min(1.0, 0.85))
                    self.status.emit("LISTENING... SPEAK NOW")
                    print("[MIC] Listening...")
                    try:
                        audio = r.listen(source, timeout=8, phrase_time_limit=15)
                    except sr.WaitTimeoutError:
                        self.failed.emit("No speech detected. Try again.")
                        return
                break
            except OSError as e:
                last_os_err = e
                print(f"[MIC] Open mic index={idx!r} failed: {e}")
                continue

        if audio is None:
            msg = f"Microphone error: {last_os_err}" if last_os_err else "Could not open microphone."
            self.failed.emit(msg)
            return

        if self._cancel.is_set():
            self.failed.emit("Listening cancelled.")
            return

        self.status.emit("PROCESSING SPEECH...")
        print("[MIC] Audio captured, sending to Google...")

        try:
            try:
                for lang in ("en-IN", "en-US", "hi-IN"):
                    try:
                        text = r.recognize_google(audio, language=lang).strip()
                        if text:
                            print(f"[MIC] Google ({lang}) heard: {text}")
                            self.heard.emit(text)
                            return
                    except sr.UnknownValueError:
                        continue
                try:
                    text = r.recognize_google(audio).strip()
                    if text:
                        print(f"[MIC] Google (default) heard: {text}")
                        self.heard.emit(text)
                        return
                except sr.UnknownValueError:
                    self.failed.emit("Could not understand. Please speak clearly.")
                    return
            except sr.RequestError as e:
                print(f"[MIC] Google API error: {e}")
                try:
                    text = r.recognize_sphinx(audio).strip()
                    print(f"[MIC] Sphinx heard: {text}")
                    self.heard.emit(text)
                    return
                except Exception:
                    self.failed.emit("Speech service unavailable. Check internet.")
                    return
        except Exception as ex:
            print(f"[MIC] Unexpected error: {ex}")
            self.failed.emit(f"Error: {ex}")


class SpeakWorker(QThread):
    started_speaking = pyqtSignal()
    finished_speaking = pyqtSignal()

    def __init__(self, text: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.text = text
        self._stop_flag = False
        self._engine = None

    def run(self) -> None:
        preview = self.text[:50].replace("\n", " ")
        print(f"[TTS] Speaking: {preview}...")
        self.started_speaking.emit()

        try:
            import pyttsx3

            engine = pyttsx3.init()
            self._engine = engine
            engine.setProperty("rate", 160)
            engine.setProperty("volume", 1.0)

            voices = engine.getProperty("voices")
            print(f"[TTS] Available voices: {[getattr(v, 'name', str(v)) for v in voices]}")

            female_voice = None
            for voice in voices:
                name_lower = getattr(voice, "name", "").lower()
                if any(
                    w in name_lower
                    for w in ("zira", "female", "woman", "aria", "susan", "hazel", "helen")
                ):
                    female_voice = voice.id
                    print(f"[TTS] Using female voice: {voice.name}")
                    break

            if female_voice:
                engine.setProperty("voice", female_voice)
            elif len(voices) > 1:
                engine.setProperty("voice", voices[1].id)
                print(f"[TTS] Using voice[1]: {voices[1].name}")
            else:
                print(f"[TTS] Using default voice: {voices[0].name}")

            if not self._stop_flag:
                engine.say(self.text)
                engine.runAndWait()

            try:
                engine.stop()
            except Exception:
                pass
            print("[TTS] Finished speaking")
        except Exception as e:
            print(f"[TTS] Error: {e}")
        finally:
            self._engine = None
            self.finished_speaking.emit()

    def stop(self) -> None:
        self._stop_flag = True
        try:
            if self._engine is not None:
                self._engine.stop()
        except Exception:
            pass


class VoiceManager(QObject):
    on_heard = pyqtSignal(str)
    on_failed = pyqtSignal(str)
    on_status_change = pyqtSignal(str)
    on_speaking_start = pyqtSignal()
    on_speaking_end = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.state = VoiceState.IDLE
        self.mic_worker: MicWorker | None = None
        self.speak_worker: SpeakWorker | None = None

    def start_listening(self) -> None:
        if self.state == VoiceState.SPEAKING:
            self.stop_speaking()

        if self.state == VoiceState.LISTENING:
            print("[VM] Already listening")
            return

        self.cancel_listening()

        print(f"[VM] Starting mic, current state: {self.state}")
        self.state = VoiceState.LISTENING
        self.on_status_change.emit("LISTENING")

        self.mic_worker = MicWorker(self)
        self.mic_worker.heard.connect(self._on_heard)
        self.mic_worker.failed.connect(self._on_failed)
        self.mic_worker.status.connect(self.on_status_change)
        self.mic_worker.finished.connect(self._mic_cleanup)
        self.mic_worker.start()

    def cancel_listening(self) -> None:
        if self.mic_worker is None:
            return
        if self.mic_worker.isRunning():
            print("[VM] Cancelling mic worker")
            self.mic_worker.cancel()
            self.mic_worker.wait(4000)
        self.mic_worker = None

    def reset_idle(self) -> None:
        """If UI/Groq aborts while VoiceManager thinks we're still busy, resync state."""
        self.state = VoiceState.IDLE
        self.on_status_change.emit("READY")

    def speak(self, text: str) -> None:
        self.stop_speaking()

        clean = self._clean_for_speech(text)
        if not clean:
            self.state = VoiceState.IDLE
            self.on_status_change.emit("READY")
            return

        print("[VM] Starting speech")
        self.state = VoiceState.SPEAKING
        self.on_status_change.emit("CLICK TO INTERRUPT")

        self.speak_worker = SpeakWorker(clean, self)
        self.speak_worker.started_speaking.connect(lambda: self.on_speaking_start.emit())
        self.speak_worker.finished_speaking.connect(self._speak_done)
        self.speak_worker.start()

    def stop_speaking(self) -> None:
        if self.speak_worker is not None and self.speak_worker.isRunning():
            print("[VM] Stopping current speech")
            self.speak_worker.stop()
            self.speak_worker.wait(2000)
        self.speak_worker = None

    def _on_heard(self, text: str) -> None:
        print(f"[VM] Heard: {text}")
        self.state = VoiceState.PROCESSING
        self.on_status_change.emit("PROCESSING")
        self.on_heard.emit(text)

    def _on_failed(self, error: str) -> None:
        print(f"[VM] Failed: {error}")
        self.state = VoiceState.IDLE
        self.on_status_change.emit("READY")
        self.on_failed.emit(error)

    def _speak_done(self) -> None:
        w = self.sender()
        if w is not None and w is not self.speak_worker:
            return
        print("[VM] Speech done")
        self.state = VoiceState.IDLE
        self.on_status_change.emit("READY")
        self.on_speaking_end.emit()
        self.speak_worker = None

    def _mic_cleanup(self) -> None:
        th = self.sender()
        if th is not None and th is not self.mic_worker:
            return
        self.mic_worker = None
        if self.state == VoiceState.LISTENING:
            self.state = VoiceState.IDLE
            self.on_status_change.emit("READY")

    @staticmethod
    def _clean_for_speech(text: str) -> str:
        text = re.sub(
            r"SITUATION:|LAW:|ACTION:|HELPLINE:|BOTTOM LINE:|ASSESSMENT:|IPC SECTION:"
            r"|IMMEDIATE STEPS:|WHO TO CONTACT:|CITIZEN POWER:",
            "",
            text,
            flags=re.I,
        )
        text = re.sub(r"\*\*.*?\*\*", "", text)
        text = re.sub(r"\n+", ". ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text


def test_microphone() -> None:
    print("=== MICROPHONE TEST ===")
    import speech_recognition as sr

    mics = sr.Microphone.list_microphone_names()
    print(f"Found {len(mics)} microphones:")
    for i, m in enumerate(mics):
        print(f"  [{i}] {m}")
    print("Default will be used (index=None) unless ARIA_MIC_DEVICE_INDEX is set.")
    print("======================")


def test_tts() -> None:
    print("=== TTS TEST ===")
    import pyttsx3

    e = pyttsx3.init()
    voices = e.getProperty("voices")
    print(f"Found {len(voices)} voices:")
    for v in voices:
        print(f"  {getattr(v, 'name', v)} | {getattr(v, 'id', v)}")
    e.say("ARIA voice test successful")
    e.runAndWait()
    try:
        e.stop()
    except Exception:
        pass
    print("TTS test complete")
    print("================")


if __name__ == "__main__":
    test_microphone()
    test_tts()
