import os
import pygame
import save_manager


class AudioManager:
    """
    Centralized Combat, Environment & UI Audio Manager:
    - Loads all 29 SFX from `assets/audio/` with calibrated volumes and per-SFX
      anti-overlap throttling (min_interval_ms) to prevent clipping/distortion.
    - Plays SF6-style 3-layer Perfect Parry SFX unaffected by game time_scale.
    - Manages looping Boss BGM (`sans_theme.ogg` / `.mp3` / `.wav`) with smooth fadeout.
    """

    # (volume, min_interval_ms)
    SFX_CONFIG = {
        # Combat & Parry
        "slash": (0.45, 70),
        "down_slash": (0.50, 70),
        "hit": (0.56, 60),
        "block": (0.65, 80),
        "perfect_parry": (0.92, 120),
        # Player Movement & Damage
        "footstep": (0.28, 230),
        "jump": (0.42, 90),
        "drop_down": (0.45, 110),
        "land": (0.45, 110),
        "dash": (0.56, 120),
        "heal_flask": (0.72, 200),
        "pogo_bounce": (0.68, 90),
        "player_hurt": (0.62, 120),
        "player_death": (0.78, 400),
        # Slimer
        "slime_hop": (0.36, 220),
        "slime_hit": (0.52, 80),
        "slime_death": (0.64, 100),
        # Sans
        "encounter": (0.62, 200),
        "sans_blip": (0.52, 55),
        "bone_shoot": (0.42, 90),
        "blaster_charge": (0.50, 180),
        "blaster_fire": (0.68, 180),
        "blue_soul_slam": (0.66, 200),
        "sans_dodge": (0.58, 120),
        # Vergil
        "sheathe": (0.74, 150),
        "vergil_teleport": (0.58, 140),
        "yamato_slash": (0.60, 90),
        "mirage_blade": (0.46, 85),
        "jce_shatter": (0.86, 250),
        # UI & World
        "prompt_pop": (0.32, 320),
        "checkpoint_heal": (0.68, 250),
        "portal_warp": (0.68, 300),
        "level_clear": (0.72, 350),
    }

    # Registered BGM tracks: canonical_key -> (candidate_filename_stems, default_base_vol)
    BGM_TRACKS = {
        "menu_theme": (("menu_theme",), 0.35),
        "tutorial_theme": (("tutorial_theme",), 0.30),
        "world_theme": (("world_theme",), 0.56),
        "basement_theme": (("basement_theme",), 0.22),  # 地下室：Crystal Cave - cynicmusic (CC0)
        "bgm_rift_enforcer": (("rift_enforcer_theme",), 0.38),
        "sans_theme": (("sans_theme",), 0.32),
        "vergil_theme": (("vergil_theme",), 0.40),
        "bgm_mohg": (("mohg_theme", "Mohg-Lord-of-Blood"), 0.42),
        "bgm_final_battle": (
            ("hopes_and_dreams", "Hopes-And-Dreams-UNDERTALE-Soundtrack-Toby-Fox"),
            0.44,
        ),
    }
    BGM_ALIASES = {
        "rift_enforcer_theme": "bgm_rift_enforcer",
        "mohg_theme": "bgm_mohg",
        "Mohg-Lord-of-Blood": "bgm_mohg",
        "hopes_and_dreams": "bgm_final_battle",
        "Hopes-And-Dreams-UNDERTALE-Soundtrack-Toby-Fox": "bgm_final_battle",
        "bgm_sans": "sans_theme",
        "bgm_vergil": "vergil_theme",
    }

    def __init__(self, audio_dir="assets/audio"):
        self.audio_dir = audio_dir
        self.enabled = False
        self.sounds = {}
        self._last_play_ms = {}
        self._warned_missing_bgm = set()
        self.current_bgm = None
        self._current_bgm_base_vol = 0.40

        # Independent Volume Channels (0.0 .. 1.0), persisted in saves/settings.json
        loaded = save_manager.load_settings()
        self.master_volume = loaded["master"]
        self.bgm_volume = loaded["bgm"]
        self.sfx_volume = loaded["sfx"]

        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            pygame.mixer.set_num_channels(24)
            self.enabled = True
            self._load_all_sfx()
        except Exception as exc:
            print(f"[AudioManager] Mixer unavailable ({exc}); running muted.")
            self.enabled = False

    def get_channel_volume(self, channel: str) -> float:
        if channel == "master":
            return self.master_volume
        if channel == "bgm":
            return self.bgm_volume
        if channel == "sfx":
            return self.sfx_volume
        return 1.0

    def set_channel_volume(self, channel: str, value: float):
        clamped = round(max(0.0, min(1.0, float(value))), 2)
        if channel == "master":
            self.master_volume = clamped
        elif channel == "bgm":
            self.bgm_volume = clamped
        elif channel == "sfx":
            self.sfx_volume = clamped
        self.apply_volumes()

    def save_settings(self):
        """Persist Master / BGM / SFX volumes to saves/settings.json."""
        save_manager.write_settings(self.master_volume, self.bgm_volume, self.sfx_volume)

    def apply_volumes(self):
        """Immediately apply Master * BGM / Master * SFX multipliers to live audio."""
        if not self.enabled:
            return
        sfx_mult = self.master_volume * self.sfx_volume
        for name, snd in self.sounds.items():
            base_vol = self.SFX_CONFIG.get(name, (0.5, 50))[0]
            snd.set_volume(max(0.0, min(1.0, base_vol * sfx_mult)))
        try:
            bgm_vol = max(
                0.0, min(1.0, self._current_bgm_base_vol * self.master_volume * self.bgm_volume)
            )
            pygame.mixer.music.set_volume(bgm_vol)
        except pygame.error as exc:
            print(f"[AudioManager] Warning: failed setting BGM volume: {exc}")

    def _load_all_sfx(self):
        for name, (vol, _) in self.SFX_CONFIG.items():
            for ext in (".wav", ".ogg"):
                path = os.path.join(self.audio_dir, f"{name}{ext}")
                if os.path.exists(path):
                    try:
                        snd = pygame.mixer.Sound(path)
                        snd.set_volume(vol * self.master_volume * self.sfx_volume)
                        self.sounds[name] = snd
                        break
                    except Exception as exc:
                        print(f"[AudioManager] Failed loading {path}: {exc}")

    def play_sfx(self, name: str):
        if not self.enabled:
            return
        snd = self.sounds.get(name)
        if snd is None:
            return
        now_ms = pygame.time.get_ticks()
        _, min_interval = self.SFX_CONFIG.get(name, (0.5, 50))
        last_ms = self._last_play_ms.get(name, -9999)
        if now_ms - last_ms < min_interval:
            return
        self._last_play_ms[name] = now_ms
        try:
            snd.play()
        except pygame.error as exc:
            print(f"[AudioManager] Warning: failed playing SFX '{name}': {exc}")

    def _canonical_bgm_key(self, track_name: str) -> str:
        key = str(track_name or "").strip()
        return self.BGM_ALIASES.get(key, key)

    def _resolve_bgm_path(self, track_name: str):
        canonical = self._canonical_bgm_key(track_name)
        stems = self.BGM_TRACKS.get(canonical, ((canonical,), 0.40))[0]
        for stem in stems:
            for ext in (".ogg", ".mp3", ".wav"):
                path = os.path.join(self.audio_dir, f"{stem}{ext}")
                if os.path.exists(path):
                    return path
        return None

    def play_bgm(self, track_name="sans_theme", volume=None, loops=-1):
        """Start looping BGM if not already playing this track (missing-file safe)."""
        canonical = self._canonical_bgm_key(track_name)
        if not self.enabled:
            return False
        if self.current_bgm == canonical and pygame.mixer.music.get_busy():
            return True
        path = self._resolve_bgm_path(canonical)
        if path is None:
            if canonical not in self._warned_missing_bgm:
                self._warned_missing_bgm.add(canonical)
                stems = self.BGM_TRACKS.get(canonical, ((canonical,), 0.40))[0]
                expected = os.path.join(self.audio_dir, f"{stems[0]}.ogg")
                print(
                    f"[AudioManager] BGM '{canonical}' not found; place audio file at "
                    f"'{expected}' (supports .ogg/.mp3/.wav). Continuing silently."
                )
            return False
        try:
            default_vol = self.BGM_TRACKS.get(canonical, ((canonical,), 0.40))[1]
            base_vol = float(default_vol if volume is None else volume)
            self._current_bgm_base_vol = base_vol
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(
                max(0.0, min(1.0, self._current_bgm_base_vol * self.master_volume * self.bgm_volume))
            )
            pygame.mixer.music.play(loops=loops)
            self.current_bgm = canonical
            print(f"[AudioManager] Playing BGM: {path} (base_vol={base_vol:.2f})")
            return True
        except Exception as exc:
            if canonical not in self._warned_missing_bgm:
                self._warned_missing_bgm.add(canonical)
                extra = ""
                try:
                    with open(path, "rb") as _f:
                        if b"ftyp" in _f.read(16):
                            extra = " (File has M4A/MP4 container bytes; please transcode to real OGG Vorbis / MP3 / WAV, not just rename extension.)"
                except OSError:
                    pass
                print(f"[AudioManager] Failed playing BGM '{canonical}' ({path}): {exc}{extra}. Continuing silently.")
            return False

    def set_current_bgm_base_volume(self, base_vol: float):
        """Smoothly adjust current BGM's base volume (e.g. Rift Enforcer Half-HP Overdrive boost) without restarting."""
        if not self.enabled or self.current_bgm is None:
            return
        self._current_bgm_base_vol = max(0.0, min(1.0, float(base_vol)))
        try:
            pygame.mixer.music.set_volume(
                max(0.0, min(1.0, self._current_bgm_base_vol * self.master_volume * self.bgm_volume))
            )
        except pygame.error as exc:
            print(f"[AudioManager] Warning: failed updating BGM base volume: {exc}")

    def stop_bgm(self, fadeout_ms=900):
        """Smoothly fade out and stop any active BGM."""
        if not self.enabled:
            return
        if self.current_bgm is not None or pygame.mixer.music.get_busy():
            try:
                if fadeout_ms > 0:
                    pygame.mixer.music.fadeout(fadeout_ms)
                else:
                    pygame.mixer.music.stop()
            except pygame.error as exc:
                print(f"[AudioManager] Warning: failed stopping BGM: {exc}")
        self.current_bgm = None


_AUDIO_INSTANCE = None


def get_audio() -> AudioManager:
    global _AUDIO_INSTANCE
    if _AUDIO_INSTANCE is None:
        _AUDIO_INSTANCE = AudioManager()
    return _AUDIO_INSTANCE
