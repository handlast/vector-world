"""Zero-asset cinematic procedural SFX engine with 16-channel polyphonic mixing.

Uses 44.1 kHz soft-saturated multi-layer Foley synthesis (NumPy + stdlib wave)
with zero-click envelopes. Automatically uses ``pygame.mixer`` (16 polyphonic
channels, low-latency 512-sample buffer) when available, and gracefully falls
back to priority-gated async Windows ``winsound`` (or silent no-op on CI/Linux).
"""

from __future__ import annotations

import io
import os
import time
import wave
from pathlib import Path

import numpy as np

try:
    import winsound as _winsound
except ImportError:  # pragma: no cover
    _winsound = None


SAMPLE_RATE = 44100
WIN_SOUND_CACHE = Path(__file__).resolve().parent.parent / "tmp" / "sound-fx"


def _encode_wav_bytes(samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Apply anti-click fade-in/out + warm soft saturation and encode 16-bit PCM WAV."""
    sig = np.tanh(samples.astype(np.float32) * 1.18)
    fade_in = min(len(sig) // 5, max(8, int(sample_rate * 0.004)))
    fade_out = min(len(sig) // 3, max(16, int(sample_rate * 0.022)))
    if fade_in > 1:
        sig[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
    if fade_out > 1:
        sig[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
    pcm = (np.clip(sig, -0.96, 0.96) * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _lowpass(x: np.ndarray, taps: int) -> np.ndarray:
    k = np.ones(max(1, taps), dtype=np.float32) / float(max(1, taps))
    return np.convolve(x, k, mode="same")


def _synth_wheel_klang() -> bytes:
    """Resonant bronze Dharma Wheel KLANG: bright FM metallic chime + temple bell body."""
    dur = 0.68
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), dtype=np.float32)
    fm_hi = np.sin(
        2.0 * np.pi * 1240.0 * t
        + 3.1 * np.exp(-16.0 * t) * np.sin(2.0 * np.pi * 2790.0 * t)
    )
    fm_mid = np.sin(
        2.0 * np.pi * 620.0 * t
        + 2.2 * np.exp(-12.0 * t) * np.sin(2.0 * np.pi * 1395.0 * t)
    )
    strike = np.sin(2.0 * np.pi * 3420.0 * t) * np.exp(-55.0 * t)
    body = (
        0.48 * np.sin(2.0 * np.pi * 310.0 * t) * np.exp(-4.0 * t)
        + 0.36 * fm_mid * np.exp(-6.2 * t)
        + 0.24 * fm_hi * np.exp(-9.5 * t)
        + 0.22 * np.sin(2.0 * np.pi * 155.0 * t) * np.exp(-3.4 * t)
        + 0.28 * strike
    )
    return _encode_wav_bytes(body * 0.78)


def _synth_slash() -> bytes:
    """Crisp anime blade whoosh + metallic steel glint (high-clarity 44.1 kHz)."""
    rng = np.random.default_rng(7)
    dur = 0.19
    n = int(SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    air = _lowpass(noise, 4) - _lowpass(noise, 26)
    glint = np.sin(2.0 * np.pi * (2900.0 * np.exp(-18.0 * t) + 780.0) * t) * np.exp(-24.0 * t)
    whoosh = np.sin(2.0 * np.pi * (980.0 * np.exp(-14.0 * t) + 150.0) * t) * np.exp(-15.0 * t)
    env = np.minimum(1.0, t / 0.008) * np.exp(-14.5 * t)
    return _encode_wav_bytes((0.72 * air * env + 0.36 * whoosh + 0.24 * glint) * 0.80)


def _synth_hit() -> bytes:
    """Sharp anime martial-arts impact punch (tight sub kick + crisp snap)."""
    rng = np.random.default_rng(31)
    dur = 0.16
    n = int(SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    kick = np.sin(2.0 * np.pi * (210.0 * np.exp(-26.0 * t) + 46.0) * t) * np.exp(-18.0 * t)
    snap = (_lowpass(rng.standard_normal(n).astype(np.float32), 3) - _lowpass(rng.standard_normal(n).astype(np.float32), 14)) * np.exp(-36.0 * t)
    return _encode_wav_bytes((0.88 * kick + 0.55 * snap) * 0.85)


def _synth_dodge() -> bytes:
    """Fast flash-step air-dash zip."""
    rng = np.random.default_rng(53)
    dur = 0.14
    n = int(SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    zip_air = (_lowpass(noise, 3) - _lowpass(noise, 18)) * np.minimum(1.0, t / 0.01) * np.exp(-22.0 * t)
    sweep = np.sin(2.0 * np.pi * (420.0 + 1850.0 * t / dur) * t) * np.exp(-20.0 * t)
    return _encode_wav_bytes((0.68 * zip_air + 0.32 * sweep) * 0.72)


def _synth_black_flash() -> bytes:
    """Heavy anime Black Flash: spatial-distortion sub drop + crisp crimson-black crackle."""
    rng = np.random.default_rng(19)
    dur = 0.50
    n = int(SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    sub = np.sin(2.0 * np.pi * (165.0 * np.exp(-9.0 * t) + 34.0) * t) * np.exp(-4.8 * t)
    crackle_raw = rng.standard_normal(n).astype(np.float32)
    spark = (
        (_lowpass(crackle_raw, 2) - _lowpass(crackle_raw, 12))
        * (rng.random(n) > 0.62)
        * np.exp(-8.5 * t)
    )
    punch = _lowpass(rng.standard_normal(n).astype(np.float32), 18) * np.exp(-13.0 * t)
    ring = np.sin(2.0 * np.pi * 1980.0 * t) * np.exp(-22.0 * t)
    return _encode_wav_bytes((0.85 * sub + 0.55 * punch + 0.42 * spark + 0.20 * ring) * 0.88)


def _synth_collapse() -> bytes:
    """Seismic skyscraper impact: concrete snap + deep crumbling rumble."""
    rng = np.random.default_rng(42)
    dur = 0.60
    n = int(SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    crack = (_lowpass(noise, 3) - _lowpass(noise, 16)) * np.exp(-28.0 * t)
    rumble = _lowpass(noise, 40) * np.exp(-3.4 * t)
    thump = np.sin(2.0 * np.pi * (95.0 * np.exp(-6.5 * t) + 27.0) * t) * np.exp(-4.0 * t)
    return _encode_wav_bytes((0.78 * thump + 0.92 * rumble + 0.40 * crack) * 0.86)


def _synth_domain() -> bytes:
    """Deep cinematic Domain Expansion pressure wave + ethereal overtone."""
    dur = 0.78
    n = int(SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    env = np.minimum(1.0, t / 0.06) * np.exp(-2.2 * t)
    shimmer = np.sin(2.0 * np.pi * 880.0 * t + 1.5 * np.sin(2.0 * np.pi * 6.0 * t)) * np.exp(-4.5 * t)
    chord = (
        0.54 * np.sin(2.0 * np.pi * 55.0 * t)
        + 0.32 * np.sin(2.0 * np.pi * 82.4 * t)
        + 0.18 * np.sin(2.0 * np.pi * 110.5 * t)
        + 0.14 * shimmer
    ) * env
    return _encode_wav_bytes(chord * 0.80)


def _synth_fuga() -> bytes:
    """Thermobaric Fuga / Hollow Purple roaring plasma detonation."""
    rng = np.random.default_rng(99)
    dur = 0.58
    n = int(SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n, dtype=np.float32)
    noise = rng.standard_normal(n).astype(np.float32)
    roar = _lowpass(noise, 14) * np.minimum(1.0, t / 0.025) * np.exp(-3.6 * t)
    sizzle = (_lowpass(noise, 2) - _lowpass(noise, 10)) * np.exp(-7.5 * t)
    sub = np.sin(2.0 * np.pi * (130.0 * np.exp(-4.8 * t) + 30.0) * t) * np.exp(-3.4 * t)
    return _encode_wav_bytes((0.76 * sub + 0.82 * roar + 0.25 * sizzle) * 0.88)


CLIP_PRIORITY = {
    "dodge": 1,
    "slash": 1,
    "hit": 2,
    "collapse": 2,
    "wheel_klang": 3,
    "domain": 4,
    "fuga": 5,
    "black_flash": 5,
}
CLIP_DURATION = {
    "dodge": 0.14,
    "slash": 0.19,
    "hit": 0.16,
    "collapse": 0.42,
    "wheel_klang": 0.48,
    "domain": 0.55,
    "fuga": 0.45,
    "black_flash": 0.40,
}
CLIP_VOLUME = {
    "dodge": 0.62,
    "slash": 0.72,
    "hit": 0.80,
    "collapse": 0.78,
    "wheel_klang": 0.86,
    "domain": 0.88,
    "fuga": 0.92,
    "black_flash": 0.95,
}


class ProceduralSoundBank:
    """In-memory 44.1 kHz WAV bank with 16-channel pygame.mixer polyphony + winsound fallback."""

    def __init__(self, *, enabled: bool = True, prefer_pygame: bool = True):
        self.enabled = bool(enabled)
        self._prefer_pygame = bool(prefer_pygame)
        self._clips: dict[str, bytes] = {}
        self._pg_sounds: dict[str, object] = {}
        self._pg_mixer = None
        self._mixer_probed = False
        self._last_played: dict[str, float] = {}
        self._busy_until: float = 0.0
        self._busy_priority: int = 0
        self._winsound_paths: dict[str, Path] = {}
        self._preloaded = False

    @property
    def backend_name(self) -> str:
        if not self.enabled:
            return "disabled"
        self._probe_mixer()
        if self._pg_mixer is not None:
            return "pygame_mixer"
        if _winsound is not None:
            return "winsound"
        return "silent"

    def _probe_mixer(self) -> None:
        if self._mixer_probed:
            return
        self._mixer_probed = True
        if not self._prefer_pygame:
            return
        # Never initialize audio drivers in headless/dummy CI unless explicitly configured
        if os.environ.get("SDL_AUDIODRIVER") == "dummy":
            return
        try:
            import pygame  # type: ignore

            mixer = pygame.mixer
            if not mixer.get_init():
                mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=512)
            mixer.set_num_channels(16)
            self._pg_mixer = mixer
        except Exception:
            self._pg_mixer = None

    def ensure_loaded(self):
        if self._clips:
            return
        self._clips = {
            "wheel_klang": _synth_wheel_klang(),
            "slash": _synth_slash(),
            "hit": _synth_hit(),
            "dodge": _synth_dodge(),
            "black_flash": _synth_black_flash(),
            "collapse": _synth_collapse(),
            "domain": _synth_domain(),
            "fuga": _synth_fuga(),
        }

    def preload(self) -> None:
        """Prepare playback once, without emitting audio or consuming cooldowns."""
        if self._preloaded or not self.enabled:
            return
        self.ensure_loaded()
        self._probe_mixer()
        if self._pg_mixer is not None:
            for name in self._clips:
                self._get_pg_sound(name)
        elif _winsound is not None:
            for name, wav in self._clips.items():
                try:
                    self._winsound_path(name, wav)
                except OSError:
                    # A read-only cache should not prevent entering a game.
                    break
        self._preloaded = True

    def _winsound_path(self, name: str, wav: bytes) -> Path:
        path = self._winsound_paths.get(name)
        if path is None or not path.exists():
            WIN_SOUND_CACHE.mkdir(parents=True, exist_ok=True)
            path = WIN_SOUND_CACHE / f"{name}.wav"
            path.write_bytes(wav)
            self._winsound_paths[name] = path
        return path

    def _get_pg_sound(self, name: str):
        if self._pg_mixer is None:
            return None
        snd = self._pg_sounds.get(name)
        if snd is None:
            wav = self._clips.get(name)
            if wav is None:
                return None
            try:
                snd = self._pg_mixer.Sound(file=io.BytesIO(wav))
                snd.set_volume(CLIP_VOLUME.get(name, 0.80))
                self._pg_sounds[name] = snd
            except Exception:
                return None
        return snd

    def clip_names(self) -> tuple[str, ...]:
        self.ensure_loaded()
        return tuple(self._clips.keys())

    def get_wav(self, name: str) -> bytes | None:
        self.ensure_loaded()
        return self._clips.get(name)

    def play(self, name: str, *, cooldown: float = 0.14) -> bool:
        if not self.enabled:
            return False
        self.ensure_loaded()
        wav = self._clips.get(name)
        if wav is None:
            return False
        now = time.monotonic()
        if now - self._last_played.get(name, 0.0) < float(cooldown):
            return False

        self._probe_mixer()
        if self._pg_mixer is not None:
            snd = self._get_pg_sound(name)
            if snd is not None:
                try:
                    ch = self._pg_mixer.find_channel(False)
                    if ch is not None:
                        ch.play(snd)
                    else:
                        snd.play()
                    self._last_played[name] = now
                    return True
                except Exception:
                    pass

        # Fallback: priority-gated single-channel Windows winsound (never cut off higher-priority audio)
        prio = CLIP_PRIORITY.get(name, 1)
        if now < self._busy_until and prio <= self._busy_priority:
            return False
        self._last_played[name] = now
        self._busy_until = now + CLIP_DURATION.get(name, 0.25)
        self._busy_priority = prio
        if _winsound is not None:
            try:
                path = self._winsound_path(name, wav)
                _winsound.PlaySound(
                    str(path),
                    _winsound.SND_FILENAME | _winsound.SND_ASYNC | _winsound.SND_NODEFAULT,
                )
            except (OSError, RuntimeError):
                return False
        return True


DEFAULT_SOUND_BANK = ProceduralSoundBank()


def play(name: str, *, cooldown: float = 0.14) -> bool:
    return DEFAULT_SOUND_BANK.play(name, cooldown=cooldown)
