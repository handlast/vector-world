"""The first collapse should only play audio, never generate the bank."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import sound_fx
from web_bridge import ArenaBridge


class CollapseSoundPreloadTest(unittest.TestCase):
    def test_arena_boot_warms_once_without_playing_or_changing_cooldown(self):
        bank = sound_fx.ProceduralSoundBank(prefer_pygame=False)
        with patch.object(sound_fx, "DEFAULT_SOUND_BANK", bank), \
                patch.object(sound_fx, "_winsound", None), \
                patch.object(sound_fx, "_synth_collapse", wraps=sound_fx._synth_collapse) as synth:
            arena = ArenaBridge("shibuya_scramble", materials1024=True)
            self.addCleanup(arena.close)
            synth.assert_called_once()
            self.assertEqual(set(bank._clips), set(sound_fx.CLIP_PRIORITY))
            self.assertFalse(bank._last_played)
            with patch.object(sound_fx.np, "convolve", side_effect=AssertionError("late synthesis")):
                self.assertTrue(sound_fx.play("collapse"))
                self.assertFalse(sound_fx.play("collapse"))
                arena.reset()
            synth.assert_called_once()

    def test_muted_bank_never_opens_audio_or_synthesizes(self):
        bank = sound_fx.ProceduralSoundBank(enabled=False)
        bank.preload()
        self.assertFalse(bank.play("collapse"))
        self.assertFalse(bank._mixer_probed)
        self.assertFalse(bank._clips)

    def test_pygame_reuses_decoded_clip_and_plays_only_on_contact(self):
        bank = sound_fx.ProceduralSoundBank(prefer_pygame=False)
        mixer = bank._pg_mixer = Mock()
        bank.preload()
        self.assertEqual(mixer.Sound.call_count, len(bank._clips))
        channel = mixer.find_channel.return_value
        channel.play.assert_not_called()
        self.assertTrue(bank.play("collapse"))
        channel.play.assert_called_once_with(bank._pg_sounds["collapse"])
        self.assertEqual(mixer.Sound.call_count, len(bank._clips))

    def test_windows_fallback_prepares_matching_wav_before_first_play(self):
        bank = sound_fx.ProceduralSoundBank(prefer_pygame=False)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(sound_fx, "WIN_SOUND_CACHE", Path(tmp)), \
                patch.object(sound_fx, "_winsound") as win:
            win.SND_FILENAME, win.SND_ASYNC, win.SND_NODEFAULT = 1, 2, 4
            bank.preload()
            win.PlaySound.assert_not_called()
            path = Path(tmp) / "collapse.wav"
            self.assertEqual(path.read_bytes(), sound_fx._synth_collapse())
            with patch.object(Path, "write_bytes", side_effect=AssertionError("late write")):
                self.assertTrue(bank.play("collapse"))
            win.PlaySound.assert_called_once_with(str(path), 7)
