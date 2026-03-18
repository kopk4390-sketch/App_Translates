# PyQt5 UI ONLY — Text to Voice Converter (no TTS logic)
# Run: python app.py

import asyncio
import base64
import hashlib
import html
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from PyQt5 import QtCore, QtGui, QtMultimedia, QtWidgets


NEURAL_VOICE_OPTIONS = {
    "English (US)": [
        {"label": "Jenny (Female)", "name": "en-US-JennyNeural", "gender": "female"},
        {"label": "Aria (Female)", "name": "en-US-AriaNeural", "gender": "female"},
        {"label": "Ana (Female)", "name": "en-US-AnaNeural", "gender": "female"},
        {"label": "Guy (Male)", "name": "en-US-GuyNeural", "gender": "male"},
        {"label": "Davis (Male)", "name": "en-US-DavisNeural", "gender": "male"},
        {"label": "Tony (Male)", "name": "en-US-TonyNeural", "gender": "male"},
    ],
    "English (UK)": [
        {"label": "Sonia (Female)", "name": "en-GB-SoniaNeural", "gender": "female"},
        {"label": "Libby (Female)", "name": "en-GB-LibbyNeural", "gender": "female"},
        {"label": "Maisie (Female)", "name": "en-GB-MaisieNeural", "gender": "female"},
        {"label": "Ryan (Male)", "name": "en-GB-RyanNeural", "gender": "male"},
        {"label": "Thomas (Male)", "name": "en-GB-ThomasNeural", "gender": "male"},
    ],
    "Khmer": [
        {"label": "Sreymom (Female)", "name": "km-KH-SreymomNeural", "gender": "female"},
        {"label": "Piseth (Male)", "name": "km-KH-PisethNeural", "gender": "male"},
    ],
    "French": [
        {"label": "Denise (Female)", "name": "fr-FR-DeniseNeural", "gender": "female"},
        {"label": "Eloise (Female)", "name": "fr-FR-EloiseNeural", "gender": "female"},
        {"label": "Henri (Male)", "name": "fr-FR-HenriNeural", "gender": "male"},
        {"label": "Remy (Male)", "name": "fr-FR-RemyMultilingualNeural", "gender": "male"},
    ],
    "German": [
        {"label": "Katja (Female)", "name": "de-DE-KatjaNeural", "gender": "female"},
        {"label": "Amala (Female)", "name": "de-DE-AmalaNeural", "gender": "female"},
        {"label": "Conrad (Male)", "name": "de-DE-ConradNeural", "gender": "male"},
        {"label": "Killian (Male)", "name": "de-DE-KillianNeural", "gender": "male"},
    ],
    "Spanish": [
        {"label": "Elvira (Female)", "name": "es-ES-ElviraNeural", "gender": "female"},
        {"label": "Abril (Female)", "name": "es-ES-AbrilNeural", "gender": "female"},
        {"label": "Alvaro (Male)", "name": "es-ES-AlvaroNeural", "gender": "male"},
        {"label": "Arnau (Male)", "name": "es-ES-ArnauNeural", "gender": "male"},
    ],
    "Japanese": [
        {"label": "Nanami (Female)", "name": "ja-JP-NanamiNeural", "gender": "female"},
        {"label": "Aoi (Female)", "name": "ja-JP-AoiNeural", "gender": "female"},
        {"label": "Keita (Male)", "name": "ja-JP-KeitaNeural", "gender": "male"},
        {"label": "Daichi (Male)", "name": "ja-JP-DaichiNeural", "gender": "male"},
    ],
}

VOICE_STYLE_PRESETS = {
    "Default": {"voice_gender": None, "rate": 156, "pitch": 0, "volume": 85},
    "សម្លេងស្រី": {"voice_gender": "female", "rate": 148, "pitch": 2, "volume": 84},
    "សម្លេងប្រុស": {"voice_gender": "male", "rate": 146, "pitch": -2, "volume": 86},
}

EMOTION_PRESETS = {
    "ធម្មតា": {"rate_delta": 0, "pitch_delta": 0, "volume_delta": 0},
    "រីករាយ": {"rate_delta": 8, "pitch_delta": 2, "volume_delta": 3},
    "សោកសៅ": {"rate_delta": -12, "pitch_delta": -2, "volume_delta": -4},
    "ខឹង": {"rate_delta": 12, "pitch_delta": -1, "volume_delta": 5},
    "រំភើប": {"rate_delta": 18, "pitch_delta": 3, "volume_delta": 5},
    "ស្ងប់ស្ងាត់": {"rate_delta": -8, "pitch_delta": 0, "volume_delta": -2},
    "រន្ធត់": {"rate_delta": -10, "pitch_delta": -3, "volume_delta": 4},
    "ម៉ឺងម៉ាត់": {"rate_delta": -4, "pitch_delta": -1, "volume_delta": 2},
    "រួសរាយ": {"rate_delta": 6, "pitch_delta": 1, "volume_delta": 2},
    "មនោសញ្ចេតនា": {"rate_delta": -6, "pitch_delta": 2, "volume_delta": 1},
}

LEGACY_STYLE_MAP = {
    "Balanced": "Default",
    "សមតុល្យ": "Default",
    "Soft Female": "សម្លេងស្រី",
    "ស្រីសំឡេងទន់ភ្លន់": "សម្លេងស្រី",
    "Warm Narrator": "សម្លេងស្រី",
    "Deep Male": "សម្លេងប្រុស",
    "ប្រុសសំឡេងជ្រៅ": "សម្លេងប្រុស",
    "Energetic": "សម្លេងប្រុស",
}

KHMER_FONT_FAMILIES = ["Khmer OS Battambang", "Khmer UI", "Leelawadee UI", "Segoe UI"]

PREFERRED_NEURAL_VOICE_LABELS = {
    "female": ["Aria (Female)", "Sonia (Female)", "Sreymom (Female)", "Jenny (Female)"],
    "male": ["Davis (Male)", "Ryan (Male)", "Piseth (Male)", "Guy (Male)"],
}


class GttsWorker(QtCore.QObject):
    finished = QtCore.pyqtSignal(int, str, str, bool, bool)
    error = QtCore.pyqtSignal(int, str, str)

    def __init__(self, request_id, text, language_code, cache_path, output_path="", voice_name="", rate="+0%", volume="+0%", pitch="+0Hz"):
        super().__init__()
        self.request_id = request_id
        self.text = text
        self.language_code = language_code
        self.cache_path = cache_path
        self.output_path = output_path
        self.voice_name = voice_name
        self.rate = rate
        self.volume = volume
        self.pitch = pitch

    @QtCore.pyqtSlot()
    def run(self):
        try:
            import edge_tts

            cache_hit = os.path.exists(self.cache_path)
            if not cache_hit:
                Path(self.cache_path).parent.mkdir(parents=True, exist_ok=True)
                communicate = edge_tts.Communicate(
                    self.text,
                    voice=self.voice_name,
                    rate=self.rate,
                    volume=self.volume,
                    pitch=self.pitch,
                )
                asyncio.run(communicate.save(self.cache_path))

            final_path = self.cache_path
            is_export = bool(self.output_path)
            if is_export:
                Path(self.output_path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(self.cache_path, self.output_path)
                final_path = self.output_path

            self.finished.emit(self.request_id, final_path, self.output_path or self.cache_path, cache_hit, is_export)
        except ImportError:
            self.error.emit(self.request_id, "missing_dependency", "The `edge-tts` package is not installed. Run `pip install edge-tts` and try again.")
        except OSError:
            self.error.emit(self.request_id, "filesystem", "Audio could not be saved. Check the output path, folder permissions, or free disk space and try again.")
        except Exception as exc:
            message = str(exc).strip() or "Neural TTS could not generate audio."
            lowered = message.lower()
            error_kind = "unexpected"
            if "failed to connect" in lowered or "timed out" in lowered or "network" in lowered:
                message = "Neural TTS could not reach the online speech service. Check your internet connection and try again."
                error_kind = "network"
            self.error.emit(self.request_id, error_kind, message)


class MainWindow(QtWidgets.QMainWindow):
    def _pick_font_family(self, candidates):
        available = {family.lower(): family for family in QtGui.QFontDatabase().families()}
        for family in candidates:
            if family.lower() in available:
                return available[family.lower()]
        return candidates[-1]

    def _make_ui_font(self, point_size=10, weight=QtGui.QFont.Normal):
        font = QtGui.QFont(self._khmer_font_family, point_size, weight)
        font.setFamilies(KHMER_FONT_FAMILIES)
        return font

    def __init__(self):
        super().__init__()
        self.setObjectName("MainWindow")
        self.resize(1100, 720)
        self.setMinimumSize(980, 640)
        self.ttsProcess = None
        self.activeJob = None
        self.actionHistoryItems = []
        self.stopRequested = False
        self.systemTtsAvailable = False
        self.systemVoices = []
        self.settings = QtCore.QSettings("Codex", "ConvertToVoice")
        self._restoring_settings = False
        self.mediaPlayer = QtMultimedia.QMediaPlayer(self)
        self.mediaPlayer.stateChanged.connect(self._on_media_state_changed)
        self.mediaPlayer.mediaStatusChanged.connect(self._on_media_status_changed)
        self.mediaPlayer.error.connect(self._on_media_error)
        self.gttsCacheDir = Path(tempfile.gettempdir()) / "convert_to_voice_gtts_cache"
        self.gttsCacheDir.mkdir(parents=True, exist_ok=True)
        self.gttsThread = None
        self.gttsWorker = None
        self.gttsRequestId = 0
        self.activeGttsMode = None
        self.pendingGttsLabel = ""
        self.progressTimer = QtCore.QTimer(self)
        self.progressTimer.setInterval(120)
        self.progressTimer.timeout.connect(self._advance_progress)
        self._khmer_font_family = self._pick_font_family(KHMER_FONT_FAMILIES)

        # ---------- Central ----------
        self.centralwidget = QtWidgets.QWidget(self)
        self.centralwidget.setObjectName("centralwidget")
        self.setCentralWidget(self.centralwidget)

        self.rootLayout = QtWidgets.QVBoxLayout(self.centralwidget)
        self.rootLayout.setContentsMargins(18, 18, 18, 18)
        self.rootLayout.setSpacing(14)

        # ---------- Top Bar ----------
        self.topBar = QtWidgets.QFrame(self.centralwidget)
        self.topBar.setObjectName("topBar")
        self.topBar.setMinimumHeight(72)
        self.topBar.setMaximumHeight(90)

        self.topBarLayout = QtWidgets.QHBoxLayout(self.topBar)
        self.topBarLayout.setContentsMargins(16, 14, 16, 14)
        self.topBarLayout.setSpacing(12)

        self.appIcon = QtWidgets.QLabel(self.topBar)
        self.appIcon.setObjectName("appIcon")
        self.appIcon.setFixedSize(44, 44)
        self.appIcon.setAlignment(QtCore.Qt.AlignCenter)
        self.appIcon.setText("🔊")
        self.appIcon.setFont(self._make_ui_font(18, QtGui.QFont.Bold))

        self.titleWrap = QtWidgets.QVBoxLayout()
        self.titleWrap.setSpacing(2)

        self.titleLabel = QtWidgets.QLabel(self.topBar)
        self.titleLabel.setObjectName("titleLabel")
        self.titleLabel.setText("Convert to Voice")
        self.titleLabel.setFont(self._make_ui_font(18, QtGui.QFont.Bold))

        self.subTitleLabel = QtWidgets.QLabel(self.topBar)
        self.subTitleLabel.setObjectName("subTitleLabel")
        self.subTitleLabel.setText("Windows speech playback and export")
        self.subTitleLabel.setFont(self._make_ui_font(10))
        self.subTitleLabel.setWordWrap(True)
        self.subTitleLabel.hide()

        self.titleWrap.addWidget(self.titleLabel)
        self.titleWrap.addWidget(self.subTitleLabel)

        self.spacerTop = QtWidgets.QSpacerItem(20, 20, QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum)

        self.badge = QtWidgets.QLabel(self.topBar)
        self.badge.setObjectName("badge")
        self.badge.setText("READY")
        self.badge.setAlignment(QtCore.Qt.AlignCenter)
        self.badge.setFixedHeight(28)
        self.badge.setMinimumWidth(86)
        self.badge.setFont(self._make_ui_font(10, QtGui.QFont.Bold))

        self.topBarLayout.addWidget(self.appIcon)
        self.topBarLayout.addLayout(self.titleWrap)
        self.topBarLayout.addItem(self.spacerTop)
        self.topBarLayout.addWidget(self.badge)

        self.rootLayout.addWidget(self.topBar)

        # ---------- Main Split ----------
        self.mainSplit = QtWidgets.QHBoxLayout()
        self.mainSplit.setSpacing(14)

        # LEFT PANEL
        self.leftPanel = QtWidgets.QFrame(self.centralwidget)
        self.leftPanel.setObjectName("leftPanel")
        self.leftLayout = QtWidgets.QVBoxLayout(self.leftPanel)
        self.leftLayout.setContentsMargins(16, 16, 16, 16)
        self.leftLayout.setSpacing(12)

        # Input group
        self.inputGroup = QtWidgets.QFrame(self.leftPanel)
        self.inputGroup.setObjectName("inputGroup")
        self.inputGroupLayout = QtWidgets.QVBoxLayout(self.inputGroup)
        self.inputGroupLayout.setContentsMargins(14, 14, 14, 14)
        self.inputGroupLayout.setSpacing(10)

        self.inputHeader = QtWidgets.QHBoxLayout()
        self.inputHeader.setSpacing(10)

        self.inputTitle = QtWidgets.QLabel(self.inputGroup)
        self.inputTitle.setObjectName("inputTitle")
        self.inputTitle.setText("Input Text")
        self.inputTitle.setFont(self._make_ui_font(12, QtGui.QFont.Bold))

        self.inputCounter = QtWidgets.QLabel(self.inputGroup)
        self.inputCounter.setObjectName("inputCounter")
        self.inputCounter.setText("0 chars")
        self.inputCounter.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.inputCounter.setFont(self._make_ui_font(9))

        self.inputHeader.addWidget(self.inputTitle)
        self.inputHeader.addStretch(1)
        self.inputHeader.addWidget(self.inputCounter)

        self.textEdit = QtWidgets.QTextEdit(self.inputGroup)
        self.textEdit.setObjectName("textEdit")
        self.textEdit.setPlaceholderText("Type or paste your text here...")
        self.textEdit.setTabChangesFocus(False)
        khmer_font = self._make_ui_font(13)
        khmer_font.setPointSize(13)
        self.textEdit.setFont(khmer_font)

        self.inputToolsRow = QtWidgets.QHBoxLayout()
        self.inputToolsRow.setSpacing(10)

        self.btnPaste = QtWidgets.QPushButton(self.inputGroup)
        self.btnPaste.setObjectName("btnPaste")
        self.btnPaste.setText("Paste")

        self.btnClear = QtWidgets.QPushButton(self.inputGroup)
        self.btnClear.setObjectName("btnClear")
        self.btnClear.setText("Clear")

        self.btnLoadTxt = QtWidgets.QPushButton(self.inputGroup)
        self.btnLoadTxt.setObjectName("btnLoadTxt")
        self.btnLoadTxt.setText("Open .TXT")

        self.btnSaveTxt = QtWidgets.QPushButton(self.inputGroup)
        self.btnSaveTxt.setObjectName("btnSaveTxt")
        self.btnSaveTxt.setText("Save .TXT")

        self.inputToolsRow.addWidget(self.btnPaste)
        self.inputToolsRow.addWidget(self.btnClear)
        self.inputToolsRow.addStretch(1)
        self.inputToolsRow.addWidget(self.btnLoadTxt)
        self.inputToolsRow.addWidget(self.btnSaveTxt)

        self.inputGroupLayout.addLayout(self.inputHeader)
        self.inputGroupLayout.addWidget(self.textEdit, 1)
        self.inputGroupLayout.addLayout(self.inputToolsRow)

        # Voice Settings group
        self.voiceGroup = QtWidgets.QFrame(self.leftPanel)
        self.voiceGroup.setObjectName("voiceGroup")
        self.voiceLayout = QtWidgets.QGridLayout(self.voiceGroup)
        self.voiceLayout.setContentsMargins(14, 14, 14, 14)
        self.voiceLayout.setHorizontalSpacing(12)
        self.voiceLayout.setVerticalSpacing(10)

        self.voiceTitle = QtWidgets.QLabel(self.voiceGroup)
        self.voiceTitle.setObjectName("voiceTitle")
        self.voiceTitle.setText("កំណត់សំឡេង")
        self.voiceTitle.setFont(self._make_ui_font(12, QtGui.QFont.Bold))

        self.lblEngine = QtWidgets.QLabel(self.voiceGroup)
        self.lblEngine.setObjectName("lblEngine")
        self.lblEngine.setText("ម៉ាស៊ីនសំឡេង")

        self.cmbEngine = QtWidgets.QComboBox(self.voiceGroup)
        self.cmbEngine.setObjectName("cmbEngine")
        self.cmbEngine.addItems(["System TTS", "Neural TTS"])

        self.lblLanguage = QtWidgets.QLabel(self.voiceGroup)
        self.lblLanguage.setObjectName("lblLanguage")
        self.lblLanguage.setText("ភាសា")

        self.cmbLanguage = QtWidgets.QComboBox(self.voiceGroup)
        self.cmbLanguage.setObjectName("cmbLanguage")
        self.cmbLanguage.addItems(["Auto", "English (US)", "English (UK)", "Khmer", "French", "German", "Spanish", "Japanese"])

        self.lblVoice = QtWidgets.QLabel(self.voiceGroup)
        self.lblVoice.setObjectName("lblVoice")
        self.lblVoice.setText("សំឡេង")

        self.cmbVoice = QtWidgets.QComboBox(self.voiceGroup)
        self.cmbVoice.setObjectName("cmbVoice")
        self.cmbVoice.addItems([voice["label"] for voice in NEURAL_VOICE_OPTIONS["English (US)"]])

        self.lblStyle = QtWidgets.QLabel(self.voiceGroup)
        self.lblStyle.setObjectName("lblStyle")
        self.lblStyle.setText("ស្ទាយសំឡេង")

        self.cmbStyle = QtWidgets.QComboBox(self.voiceGroup)
        self.cmbStyle.setObjectName("cmbStyle")
        self.cmbStyle.addItems(list(VOICE_STYLE_PRESETS.keys()))

        self.lblEmotion = QtWidgets.QLabel(self.voiceGroup)
        self.lblEmotion.setObjectName("lblEmotion")
        self.lblEmotion.setText("អារម្មណ៍")

        self.cmbEmotion = QtWidgets.QComboBox(self.voiceGroup)
        self.cmbEmotion.setObjectName("cmbEmotion")
        self.cmbEmotion.addItems(list(EMOTION_PRESETS.keys()))

        # Sliders (Rate / Pitch / Volume)
        self.lblRate = QtWidgets.QLabel(self.voiceGroup)
        self.lblRate.setObjectName("lblRate")
        self.lblRate.setText("ល្បឿន")

        self.sldRate = QtWidgets.QSlider(self.voiceGroup)
        self.sldRate.setObjectName("sldRate")
        self.sldRate.setOrientation(QtCore.Qt.Horizontal)
        self.sldRate.setRange(50, 250)
        self.sldRate.setValue(160)

        self.spnRate = QtWidgets.QSpinBox(self.voiceGroup)
        self.spnRate.setObjectName("spnRate")
        self.spnRate.setRange(50, 250)
        self.spnRate.setValue(160)

        self.lblPitch = QtWidgets.QLabel(self.voiceGroup)
        self.lblPitch.setObjectName("lblPitch")
        self.lblPitch.setText("សូរសម្លេង")

        self.sldPitch = QtWidgets.QSlider(self.voiceGroup)
        self.sldPitch.setObjectName("sldPitch")
        self.sldPitch.setOrientation(QtCore.Qt.Horizontal)
        self.sldPitch.setRange(-20, 20)
        self.sldPitch.setValue(0)

        self.spnPitch = QtWidgets.QSpinBox(self.voiceGroup)
        self.spnPitch.setObjectName("spnPitch")
        self.spnPitch.setRange(-20, 20)
        self.spnPitch.setValue(0)

        self.lblVolume = QtWidgets.QLabel(self.voiceGroup)
        self.lblVolume.setObjectName("lblVolume")
        self.lblVolume.setText("កម្រិតសំឡេង")

        self.sldVolume = QtWidgets.QSlider(self.voiceGroup)
        self.sldVolume.setObjectName("sldVolume")
        self.sldVolume.setOrientation(QtCore.Qt.Horizontal)
        self.sldVolume.setRange(0, 100)
        self.sldVolume.setValue(85)

        self.spnVolume = QtWidgets.QSpinBox(self.voiceGroup)
        self.spnVolume.setObjectName("spnVolume")
        self.spnVolume.setRange(0, 100)
        self.spnVolume.setValue(85)

        self.chkNormalize = QtWidgets.QCheckBox(self.voiceGroup)
        self.chkNormalize.setObjectName("chkNormalize")
        self.chkNormalize.setText("សម្រួលកម្រិតសំឡេង")
        self.chkNormalize.setChecked(True)
        self.chkNormalize.setEnabled(False)
        self.chkNormalize.setToolTip("មុខងារនេះមិនទាន់អាចប្រើបាននៅកំណែនេះទេ។")

        self.btnResetVoice = QtWidgets.QPushButton(self.voiceGroup)
        self.btnResetVoice.setObjectName("btnResetVoice")
        self.btnResetVoice.setText("កំណត់ឡើងវិញ")

        # Arrange voice settings grid
        self.voiceLayout.addWidget(self.voiceTitle, 0, 0, 1, 4)

        self.voiceLayout.addWidget(self.lblEngine, 1, 0, 1, 1)
        self.voiceLayout.addWidget(self.cmbEngine, 1, 1, 1, 3)

        self.voiceLayout.addWidget(self.lblLanguage, 2, 0, 1, 1)
        self.voiceLayout.addWidget(self.cmbLanguage, 2, 1, 1, 1)
        self.voiceLayout.addWidget(self.lblVoice, 2, 2, 1, 1)
        self.voiceLayout.addWidget(self.cmbVoice, 2, 3, 1, 1)

        self.voiceLayout.addWidget(self.lblStyle, 3, 0, 1, 1)
        self.voiceLayout.addWidget(self.cmbStyle, 3, 1, 1, 1)
        self.voiceLayout.addWidget(self.lblEmotion, 3, 2, 1, 1)
        self.voiceLayout.addWidget(self.cmbEmotion, 3, 3, 1, 1)

        self.voiceLayout.addWidget(self.lblRate, 4, 0, 1, 1)
        self.voiceLayout.addWidget(self.sldRate, 4, 1, 1, 2)
        self.voiceLayout.addWidget(self.spnRate, 4, 3, 1, 1)

        self.voiceLayout.addWidget(self.lblPitch, 5, 0, 1, 1)
        self.voiceLayout.addWidget(self.sldPitch, 5, 1, 1, 2)
        self.voiceLayout.addWidget(self.spnPitch, 5, 3, 1, 1)

        self.voiceLayout.addWidget(self.lblVolume, 6, 0, 1, 1)
        self.voiceLayout.addWidget(self.sldVolume, 6, 1, 1, 2)
        self.voiceLayout.addWidget(self.spnVolume, 6, 3, 1, 1)

        self.voiceLayout.addWidget(self.chkNormalize, 7, 0, 1, 2)
        self.voiceLayout.addWidget(self.btnResetVoice, 7, 3, 1, 1)

        self.leftLayout.addWidget(self.inputGroup, 1)
        self.leftLayout.addWidget(self.voiceGroup, 0)

        # RIGHT PANEL
        self.rightScroll = QtWidgets.QScrollArea(self.centralwidget)
        self.rightScroll.setObjectName("rightScroll")
        self.rightScroll.setWidgetResizable(True)
        self.rightScroll.setFrameShape(QtWidgets.QFrame.NoFrame)

        self.rightPanel = QtWidgets.QFrame()
        self.rightPanel.setObjectName("rightPanel")
        self.rightLayout = QtWidgets.QVBoxLayout(self.rightPanel)
        self.rightLayout.setContentsMargins(16, 16, 16, 16)
        self.rightLayout.setSpacing(12)
        self.rightScroll.setWidget(self.rightPanel)

        # Controls group
        self.controlsGroup = QtWidgets.QFrame(self.rightPanel)
        self.controlsGroup.setObjectName("controlsGroup")
        self.controlsLayout = QtWidgets.QVBoxLayout(self.controlsGroup)
        self.controlsLayout.setContentsMargins(14, 14, 14, 14)
        self.controlsLayout.setSpacing(10)

        self.controlsTitle = QtWidgets.QLabel(self.controlsGroup)
        self.controlsTitle.setObjectName("controlsTitle")
        self.controlsTitle.setText("Playback Controls")
        self.controlsTitle.setFont(self._make_ui_font(12, QtGui.QFont.Bold))

        self.controlsButtonsRow = QtWidgets.QHBoxLayout()
        self.controlsButtonsRow.setSpacing(10)

        self.btnSpeak = QtWidgets.QPushButton(self.controlsGroup)
        self.btnSpeak.setObjectName("btnSpeak")
        self.btnSpeak.setText("Speak")
        self.btnSpeak.setMinimumHeight(44)

        self.btnPause = QtWidgets.QPushButton(self.controlsGroup)
        self.btnPause.setObjectName("btnPause")
        self.btnPause.setText("Pause")
        self.btnPause.setMinimumHeight(44)

        self.btnStop = QtWidgets.QPushButton(self.controlsGroup)
        self.btnStop.setObjectName("btnStop")
        self.btnStop.setText("Stop")
        self.btnStop.setMinimumHeight(44)

        self.controlsButtonsRow.addWidget(self.btnSpeak)
        self.controlsButtonsRow.addWidget(self.btnPause)
        self.controlsButtonsRow.addWidget(self.btnStop)

        self.progressRow = QtWidgets.QHBoxLayout()
        self.progressRow.setSpacing(10)

        self.lblStatus = QtWidgets.QLabel(self.controlsGroup)
        self.lblStatus.setObjectName("lblStatus")
        self.lblStatus.setText("Status: Idle")
        self.lblStatus.setFont(self._make_ui_font(9))

        self.progress = QtWidgets.QProgressBar(self.controlsGroup)
        self.progress.setObjectName("progress")
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(True)
        self.progress.setFormat("%p%")
        self.progress.setAlignment(QtCore.Qt.AlignCenter)
        self.progress.setMinimumHeight(26)

        self.progressRow.addWidget(self.lblStatus, 0)
        self.progressRow.addWidget(self.progress, 1)

        # Export group
        self.exportGroup = QtWidgets.QFrame(self.rightPanel)
        self.exportGroup.setObjectName("exportGroup")
        self.exportLayout = QtWidgets.QGridLayout(self.exportGroup)
        self.exportLayout.setContentsMargins(18, 18, 18, 18)
        self.exportLayout.setHorizontalSpacing(10)
        self.exportLayout.setVerticalSpacing(12)

        self.exportTitle = QtWidgets.QLabel(self.exportGroup)
        self.exportTitle.setObjectName("exportTitle")
        self.exportTitle.setText("Export / Save Audio")
        self.exportTitle.setFont(self._make_ui_font(12, QtGui.QFont.Bold))

        self.exportHint = QtWidgets.QLabel(self.exportGroup)
        self.exportHint.setObjectName("exportHint")
        self.exportHint.setText("Choose a format, select where to save, then export your generated voice.")
        self.exportHint.setWordWrap(True)

        self.lblFormat = QtWidgets.QLabel(self.exportGroup)
        self.lblFormat.setObjectName("lblFormat")
        self.lblFormat.setText("Format")

        self.cmbFormat = QtWidgets.QComboBox(self.exportGroup)
        self.cmbFormat.setObjectName("cmbFormat")
        self.cmbFormat.addItems(["WAV", "MP3"])
        self.cmbFormat.setMinimumHeight(40)

        self.lblOutPath = QtWidgets.QLabel(self.exportGroup)
        self.lblOutPath.setObjectName("lblOutPath")
        self.lblOutPath.setText("Output Path")

        self.txtOutPath = QtWidgets.QLineEdit(self.exportGroup)
        self.txtOutPath.setObjectName("txtOutPath")
        self.txtOutPath.setPlaceholderText("Choose output file...")
        self.txtOutPath.setMinimumHeight(42)

        self.btnBrowse = QtWidgets.QPushButton(self.exportGroup)
        self.btnBrowse.setObjectName("btnBrowse")
        self.btnBrowse.setText("Browse")
        self.btnBrowse.setMinimumHeight(42)
        self.btnBrowse.setMinimumWidth(148)

        self.btnSaveAudio = QtWidgets.QPushButton(self.exportGroup)
        self.btnSaveAudio.setObjectName("btnSaveAudio")
        self.btnSaveAudio.setText("Save Audio")
        self.btnSaveAudio.setMinimumHeight(44)

        self.btnPreview = QtWidgets.QPushButton(self.exportGroup)
        self.btnPreview.setObjectName("btnPreview")
        self.btnPreview.setText("Preview")
        self.btnPreview.setMinimumHeight(44)

        self.chkAutoOpen = QtWidgets.QCheckBox(self.exportGroup)
        self.chkAutoOpen.setObjectName("chkAutoOpen")
        self.chkAutoOpen.setText("Open folder after export")
        self.chkAutoOpen.setChecked(True)

        self.exportLayout.setColumnStretch(0, 1)
        self.exportLayout.setColumnStretch(1, 3)
        self.exportLayout.setColumnStretch(2, 3)
        self.exportLayout.setColumnStretch(3, 2)
        self.exportLayout.addWidget(self.exportTitle, 0, 0, 1, 4)
        self.exportLayout.addWidget(self.exportHint, 1, 0, 1, 4)
        self.exportLayout.addWidget(self.lblFormat, 2, 0, 1, 4)
        self.exportLayout.addWidget(self.cmbFormat, 3, 0, 1, 4)
        self.exportLayout.addWidget(self.lblOutPath, 4, 0, 1, 4)
        self.exportLayout.addWidget(self.txtOutPath, 5, 0, 1, 3)
        self.exportLayout.addWidget(self.btnBrowse, 5, 3, 1, 1)
        self.exportLayout.addWidget(self.chkAutoOpen, 6, 0, 1, 4)
        self.exportLayout.addWidget(self.btnPreview, 7, 0, 1, 2)
        self.exportLayout.addWidget(self.btnSaveAudio, 7, 2, 1, 2)

        # Sample voice group
        self.sampleVoiceGroup = QtWidgets.QFrame(self.rightPanel)
        self.sampleVoiceGroup.setObjectName("sampleVoiceGroup")
        self.sampleVoiceLayout = QtWidgets.QGridLayout(self.sampleVoiceGroup)
        self.sampleVoiceLayout.setContentsMargins(18, 18, 18, 18)
        self.sampleVoiceLayout.setHorizontalSpacing(10)
        self.sampleVoiceLayout.setVerticalSpacing(10)

        self.sampleVoiceTitle = QtWidgets.QLabel(self.sampleVoiceGroup)
        self.sampleVoiceTitle.setObjectName("sampleVoiceTitle")
        self.sampleVoiceTitle.setText("Sample Voice")
        self.sampleVoiceTitle.setFont(self._make_ui_font(12, QtGui.QFont.Bold))

        self.sampleVoiceHint = QtWidgets.QLabel(self.sampleVoiceGroup)
        self.sampleVoiceHint.setObjectName("sampleVoiceHint")
        self.sampleVoiceHint.setText("Upload a clean voice sample. Recommended length: 30 seconds to 3 minutes.")
        self.sampleVoiceHint.setWordWrap(True)

        self.lblSampleVoice = QtWidgets.QLabel(self.sampleVoiceGroup)
        self.lblSampleVoice.setObjectName("lblSampleVoice")
        self.lblSampleVoice.setText("Sample File")

        self.txtSampleVoice = QtWidgets.QLineEdit(self.sampleVoiceGroup)
        self.txtSampleVoice.setObjectName("txtSampleVoice")
        self.txtSampleVoice.setPlaceholderText("Choose a WAV, MP3, M4A, or FLAC sample...")
        self.txtSampleVoice.setMinimumHeight(42)

        self.btnBrowseSampleVoice = QtWidgets.QPushButton(self.sampleVoiceGroup)
        self.btnBrowseSampleVoice.setObjectName("btnBrowseSampleVoice")
        self.btnBrowseSampleVoice.setText("Upload")
        self.btnBrowseSampleVoice.setMinimumHeight(42)
        self.btnBrowseSampleVoice.setMinimumWidth(148)

        self.btnClearSampleVoice = QtWidgets.QPushButton(self.sampleVoiceGroup)
        self.btnClearSampleVoice.setObjectName("btnClearSampleVoice")
        self.btnClearSampleVoice.setText("Clear")
        self.btnClearSampleVoice.setMinimumHeight(42)

        self.lblSampleVoiceStatus = QtWidgets.QLabel(self.sampleVoiceGroup)
        self.lblSampleVoiceStatus.setObjectName("lblSampleVoiceStatus")
        self.lblSampleVoiceStatus.setText("No sample selected yet.")
        self.lblSampleVoiceStatus.setWordWrap(True)

        self.sampleVoiceLayout.setColumnStretch(0, 1)
        self.sampleVoiceLayout.setColumnStretch(1, 3)
        self.sampleVoiceLayout.setColumnStretch(2, 2)
        self.sampleVoiceLayout.addWidget(self.sampleVoiceTitle, 0, 0, 1, 3)
        self.sampleVoiceLayout.addWidget(self.sampleVoiceHint, 1, 0, 1, 3)
        self.sampleVoiceLayout.addWidget(self.lblSampleVoice, 2, 0, 1, 3)
        self.sampleVoiceLayout.addWidget(self.txtSampleVoice, 3, 0, 1, 2)
        self.sampleVoiceLayout.addWidget(self.btnBrowseSampleVoice, 3, 2, 1, 1)
        self.sampleVoiceLayout.addWidget(self.btnClearSampleVoice, 4, 0, 1, 1)
        self.sampleVoiceLayout.addWidget(self.lblSampleVoiceStatus, 4, 1, 1, 2)

        # Quick Actions group
        self.quickGroup = QtWidgets.QFrame(self.rightPanel)
        self.quickGroup.setObjectName("quickGroup")
        self.quickLayout = QtWidgets.QVBoxLayout(self.quickGroup)
        self.quickLayout.setContentsMargins(14, 14, 14, 14)
        self.quickLayout.setSpacing(10)

        self.quickTitle = QtWidgets.QLabel(self.quickGroup)
        self.quickTitle.setObjectName("quickTitle")
        self.quickTitle.setText("Quick Actions")
        self.quickTitle.setFont(self._make_ui_font(12, QtGui.QFont.Bold))

        self.quickGrid = QtWidgets.QGridLayout()
        self.quickGrid.setHorizontalSpacing(10)
        self.quickGrid.setVerticalSpacing(10)

        self.btnSampleText = QtWidgets.QPushButton(self.quickGroup)
        self.btnSampleText.setObjectName("btnSampleText")
        self.btnSampleText.setText("Insert Sample")

        self.btnHistory = QtWidgets.QPushButton(self.quickGroup)
        self.btnHistory.setObjectName("btnHistory")
        self.btnHistory.setText("History")

        self.btnSettings = QtWidgets.QPushButton(self.quickGroup)
        self.btnSettings.setObjectName("btnSettings")
        self.btnSettings.setText("Settings")

        self.btnAbout = QtWidgets.QPushButton(self.quickGroup)
        self.btnAbout.setObjectName("btnAbout")
        self.btnAbout.setText("About")

        self.quickGrid.addWidget(self.btnSampleText, 0, 0, 1, 1)
        self.quickGrid.addWidget(self.btnHistory, 0, 1, 1, 1)
        self.quickGrid.addWidget(self.btnSettings, 1, 0, 1, 1)
        self.quickGrid.addWidget(self.btnAbout, 1, 1, 1, 1)

        self.quickLayout.addWidget(self.quickTitle)
        self.quickLayout.addLayout(self.quickGrid)

        # Right panel composition
        self.controlsLayout.addWidget(self.controlsTitle)
        self.controlsLayout.addLayout(self.controlsButtonsRow)
        self.controlsLayout.addLayout(self.progressRow)

        self.rightLayout.addWidget(self.controlsGroup, 0)
        self.rightLayout.addWidget(self.exportGroup, 0)
        self.rightLayout.addWidget(self.sampleVoiceGroup, 0)
        self.rightLayout.addWidget(self.quickGroup, 0)
        self.rightLayout.addStretch(1)

        # Add panels to split
        self.mainSplit.addWidget(self.leftPanel, 3)
        self.mainSplit.addWidget(self.rightScroll, 2)

        self.rootLayout.addLayout(self.mainSplit, 1)

        # ---------- Footer ----------
        self.footer = QtWidgets.QFrame(self.centralwidget)
        self.footer.setObjectName("footer")
        self.footer.setMinimumHeight(44)

        self.footerLayout = QtWidgets.QHBoxLayout(self.footer)
        self.footerLayout.setContentsMargins(14, 10, 14, 10)
        self.footerLayout.setSpacing(10)

        self.lblHint = QtWidgets.QLabel(self.footer)
        self.lblHint.setObjectName("lblHint")
        self.lblHint.setText("Tip: System TTS works offline for Speak, Preview, and WAV export.")
        self.lblHint.setFont(self._make_ui_font(9))

        self.footerLayout.addWidget(self.lblHint)
        self.footerLayout.addStretch(1)

        self.rootLayout.addWidget(self.footer)

        # ---------- Menu ----------
        self._build_menu()

        # ---------- Runtime setup ----------
        self._configure_runtime_ui()

        # ---------- Wiring ----------
        self._wire_ui_only()

        # ---------- Styles ----------
        self._apply_styles()

    def _build_menu(self):
        self.menubar = QtWidgets.QMenuBar(self)
        self.menubar.setObjectName("menubar")
        self.setMenuBar(self.menubar)

        self.menuFile = QtWidgets.QMenu("File", self.menubar)
        self.menuTools = QtWidgets.QMenu("Tools", self.menubar)
        self.menuHelp = QtWidgets.QMenu("Help", self.menubar)

        self.actionOpenTxt = QtWidgets.QAction("Open TXT...", self)
        self.actionSaveTxt = QtWidgets.QAction("Save TXT...", self)
        self.actionExportAudio = QtWidgets.QAction("Export Audio...", self)
        self.actionExit = QtWidgets.QAction("Exit", self)

        self.actionSettings = QtWidgets.QAction("Settings", self)
        self.actionHistory = QtWidgets.QAction("History", self)

        self.actionAbout = QtWidgets.QAction("About", self)

        self.menuFile.addAction(self.actionOpenTxt)
        self.menuFile.addAction(self.actionSaveTxt)
        self.menuFile.addSeparator()
        self.menuFile.addAction(self.actionExportAudio)
        self.menuFile.addSeparator()
        self.menuFile.addAction(self.actionExit)

        self.menuTools.addAction(self.actionSettings)
        self.menuTools.addAction(self.actionHistory)

        self.menuHelp.addAction(self.actionAbout)

        self.menubar.addMenu(self.menuFile)
        self.menubar.addMenu(self.menuTools)
        self.menubar.addMenu(self.menuHelp)

    def _configure_runtime_ui(self):
        self._load_installed_voices()
        self._restore_settings()
        self._sync_output_path()
        self._update_runtime_controls()
        self._update_engine_hint()
        self._set_idle_state("Ready")

    def _wire_ui_only(self):
        self.sldRate.valueChanged.connect(self.spnRate.setValue)
        self.spnRate.valueChanged.connect(self.sldRate.setValue)
        self.sldPitch.valueChanged.connect(self.spnPitch.setValue)
        self.spnPitch.valueChanged.connect(self.sldPitch.setValue)
        self.sldVolume.valueChanged.connect(self.spnVolume.setValue)
        self.spnVolume.valueChanged.connect(self.sldVolume.setValue)

        self.textEdit.textChanged.connect(self._update_counter)
        self.textEdit.textChanged.connect(self._refresh_voice_choices)
        self.btnResetVoice.clicked.connect(self._reset_voice_controls)
        self.btnPaste.clicked.connect(self._paste_text)
        self.btnLoadTxt.clicked.connect(self._open_text_file)
        self.btnSaveTxt.clicked.connect(self._save_text_file)
        self.btnBrowse.clicked.connect(self._browse_output_path)
        self.btnBrowseSampleVoice.clicked.connect(self._browse_sample_voice)
        self.btnSpeak.clicked.connect(self._speak_text)
        self.btnPreview.clicked.connect(self._preview_text)
        self.btnStop.clicked.connect(self._stop_tts)
        self.btnPause.clicked.connect(self._pause_tts)
        self.btnSaveAudio.clicked.connect(self._save_audio)
        self.btnClearSampleVoice.clicked.connect(self._clear_sample_voice)
        self.btnClear.clicked.connect(self.textEdit.clear)
        self.btnSampleText.clicked.connect(self._insert_sample_text)
        self.btnSettings.clicked.connect(self._show_settings)
        self.btnHistory.clicked.connect(self._show_history)
        self.btnAbout.clicked.connect(self._show_about)
        self.cmbFormat.currentTextChanged.connect(self._sync_output_path)
        self.cmbFormat.currentTextChanged.connect(self._sync_engine_for_format)
        self.cmbEngine.currentTextChanged.connect(self._refresh_voice_choices)
        self.cmbEngine.currentTextChanged.connect(self._update_engine_hint)
        self.cmbEngine.currentTextChanged.connect(self._update_runtime_controls)
        self.cmbFormat.currentTextChanged.connect(self._update_runtime_controls)
        self.cmbLanguage.currentTextChanged.connect(self._update_engine_hint)
        self.cmbLanguage.currentTextChanged.connect(self._refresh_voice_choices)
        self.cmbStyle.currentTextChanged.connect(self._apply_voice_style)
        self.cmbEmotion.currentTextChanged.connect(self._apply_voice_style)
        self.cmbLanguage.currentTextChanged.connect(self._save_settings)
        self.cmbEngine.currentTextChanged.connect(self._save_settings)
        self.cmbFormat.currentTextChanged.connect(self._save_settings)
        self.cmbVoice.currentTextChanged.connect(self._save_settings)
        self.cmbStyle.currentTextChanged.connect(self._save_settings)
        self.cmbEmotion.currentTextChanged.connect(self._save_settings)
        self.txtOutPath.textChanged.connect(self._save_settings)
        self.txtSampleVoice.textChanged.connect(self._save_settings)
        self.txtSampleVoice.textChanged.connect(self._update_sample_voice_status)
        self.chkAutoOpen.toggled.connect(self._save_settings)
        self.spnRate.valueChanged.connect(self._save_settings)
        self.spnPitch.valueChanged.connect(self._save_settings)
        self.spnVolume.valueChanged.connect(self._save_settings)

        self.actionOpenTxt.triggered.connect(self.btnLoadTxt.click)
        self.actionSaveTxt.triggered.connect(self.btnSaveTxt.click)
        self.actionExportAudio.triggered.connect(self.btnSaveAudio.click)
        self.actionSettings.triggered.connect(self.btnSettings.click)
        self.actionHistory.triggered.connect(self.btnHistory.click)
        self.actionAbout.triggered.connect(self.btnAbout.click)
        self.actionExit.triggered.connect(self.close)

    def _paste_text(self):
        self.textEdit.insertPlainText(QtWidgets.QApplication.clipboard().text())

    def _open_text_file(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open Text File", "", "Text Files (*.txt);;All Files (*)")
        if not path:
            return
        try:
            self.textEdit.setPlainText(Path(path).read_text(encoding="utf-8"))
            self._add_history(f"Opened text file: {path}")
            self._set_idle_state(f"Loaded {Path(path).name}")
        except UnicodeDecodeError:
            self.textEdit.setPlainText(Path(path).read_text(encoding="utf-8", errors="ignore"))
            self._add_history(f"Opened text file with ignored decode errors: {path}")
            self._set_idle_state(f"Loaded {Path(path).name}")
        except Exception as exc:
            self._show_error("Open Failed", str(exc))

    def _save_text_file(self):
        suggested = str(Path.cwd() / "voice-text.txt")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save Text File", suggested, "Text Files (*.txt);;All Files (*)")
        if not path:
            return
        try:
            Path(path).write_text(self.textEdit.toPlainText(), encoding="utf-8")
            self._add_history(f"Saved text file: {path}")
            self._set_idle_state(f"Saved {Path(path).name}")
        except Exception as exc:
            self._show_error("Save Failed", str(exc))

    def _browse_output_path(self):
        selected_format = self.cmbFormat.currentText().lower()
        default_path = self._default_output_path(selected_format)
        if selected_format == "wav":
            file_filter = "WAV Audio (*.wav)"
        else:
            file_filter = "MP3 Audio (*.mp3)"
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Choose Output File", default_path, f"{file_filter};;All Files (*)")
        if path:
            self.txtOutPath.setText(self._with_extension(path, selected_format))

    def _browse_sample_voice(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Choose Sample Voice",
            "",
            "Audio Files (*.wav *.mp3 *.m4a *.flac);;WAV Audio (*.wav);;MP3 Audio (*.mp3);;All Files (*)",
        )
        if not path:
            return
        self.txtSampleVoice.setText(path)
        self._add_history(f"Selected sample voice: {path}")
        self._set_idle_state(f"Loaded sample {Path(path).name}")

    def _clear_sample_voice(self):
        if not self.txtSampleVoice.text().strip():
            return
        cleared_name = Path(self.txtSampleVoice.text().strip()).name
        self.txtSampleVoice.clear()
        self._add_history(f"Cleared sample voice: {cleared_name}")
        self._set_idle_state("Sample voice cleared")

    def _speak_text(self):
        if not self._ensure_text():
            return
        text = self.textEdit.toPlainText()
        if self.cmbEngine.currentText() == "Neural TTS" or self._prefer_gtts_for_text(text):
            if self.cmbEngine.currentText() != "Neural TTS":
                self._add_history("Speak auto-switched to Neural TTS for better Khmer voice quality")
            self._speak_with_gtts(text, "Speaking")
            return
        if not self._ensure_system_tts():
            return
        self._start_powershell_job(self._build_system_tts_script(text), "Speaking")

    def _preview_text(self):
        text = self.textEdit.toPlainText().strip()
        if not text:
            self._show_error("Missing Text", "Please enter some text before previewing.")
            return
        preview_text = text[:250]
        if len(text) > 250:
            preview_text += "..."
        if self.cmbEngine.currentText() == "Neural TTS" or self._prefer_gtts_for_text(preview_text):
            if self.cmbEngine.currentText() != "Neural TTS":
                self._add_history("Preview auto-switched to Neural TTS for better Khmer voice quality")
            self._speak_with_gtts(preview_text, "Previewing")
            return
        if not self._ensure_system_tts():
            return
        self._start_powershell_job(self._build_system_tts_script(preview_text), "Previewing")

    def _pause_tts(self):
        if self.cmbEngine.currentText() == "Neural TTS" and self.mediaPlayer.state() == QtMultimedia.QMediaPlayer.PlayingState:
            self.mediaPlayer.pause()
            self._set_idle_state("Paused")
            self._add_history("Paused Neural TTS playback")
            return
        self._show_info(
            "Pause Not Available",
            "Windows System TTS in this app supports Speak, Stop, and Save. Pause/Resume is not available in this version.",
        )

    def _stop_tts(self):
        if self.mediaPlayer.state() != QtMultimedia.QMediaPlayer.StoppedState:
            self.mediaPlayer.stop()
            self._set_idle_state("Stopped")
            self._add_history("Stopped Neural TTS playback")
        if self.gttsThread and self.gttsThread.isRunning():
            self.gttsRequestId += 1
            self._cleanup_gtts_worker()
            self._set_idle_state("Stopped")
            self._add_history("Stopped active Neural TTS job")
        if self.ttsProcess and self.ttsProcess.state() != QtCore.QProcess.NotRunning:
            self.stopRequested = True
            self.ttsProcess.kill()
            self.ttsProcess.waitForFinished(2000)
            self._set_idle_state("Stopped")
            self._add_history("Stopped active speech job")

    def _save_audio(self):
        if not self._ensure_text():
            return
        output_format = self.cmbFormat.currentText().lower()
        output_path = self.txtOutPath.text().strip() or self._default_output_path(output_format)
        output_path = self._with_extension(output_path, output_format)
        self.txtOutPath.setText(output_path)

        if output_format == "wav":
            if not self._ensure_system_tts():
                return
            self._start_powershell_job(self._build_system_tts_script(self.textEdit.toPlainText(), output_path=output_path), "Saving audio")
            return

        if self.cmbEngine.currentText() != "Neural TTS":
            self._add_history("MP3 export auto-switched to Neural TTS")
        self._export_mp3_with_gtts(output_path)

    def _insert_sample_text(self):
        self.textEdit.setPlainText(
            "Hello, this is a real text to voice test. You can change the rate, volume, and voice settings, then export the result as audio."
        )
        self._set_idle_state("Sample text inserted")

    def _show_settings(self):
        self._show_info(
            "Settings",
            "WAV export and offline playback use System TTS.\n\nMP3 export uses Neural TTS automatically and usually needs internet access.\n\nThe Sample Voice panel stores a voice reference file for future voice-cloning support. For best results, use a clean recording between 30 seconds and 3 minutes.",
        )

    def _show_history(self):
        history_text = "\n".join(self.actionHistoryItems[-12:]) if self.actionHistoryItems else "No actions yet."
        self._show_info("Recent Activity", history_text)

    def _show_about(self):
        self._show_info(
            "About",
            "Convert to Voice\n\nThis build supports Windows System TTS for offline WAV and Neural TTS for more natural MP3 playback/export.\n\nIt also lets you upload a sample voice file so the app is ready for a future voice-cloning workflow.",
        )

    def _ensure_text(self):
        if self.textEdit.toPlainText().strip():
            return True
        self._show_error("Missing Text", "Please enter some text first.")
        return False

    def _default_output_path(self, extension):
        return str(Path.cwd() / f"voice-output.{extension}")

    def _with_extension(self, path, extension):
        return str(Path(path).with_suffix(f".{extension}"))

    def _sync_output_path(self):
        current_path = self.txtOutPath.text().strip()
        selected_format = self.cmbFormat.currentText().lower()
        if current_path:
            self.txtOutPath.setText(self._with_extension(current_path, selected_format))
        else:
            self.txtOutPath.setText(self._default_output_path(selected_format))

    def _sync_engine_for_format(self):
        if self._restoring_settings:
            return

    def _restore_settings(self):
        self._restoring_settings = True
        try:
            saved_format = self.settings.value("format", "WAV")
            saved_engine = self.settings.value("engine", "Neural TTS")
            saved_language = self.settings.value("language", "Auto")
            saved_voice = self.settings.value("voice", "Default")
            saved_style = self.settings.value("style", "Default")
            saved_emotion = self.settings.value("emotion", "ធម្មតា")
            saved_output_path = self.settings.value("output_path", "")
            saved_sample_voice = self.settings.value("sample_voice_path", "")
            saved_style = LEGACY_STYLE_MAP.get(str(saved_style), str(saved_style))

            self.cmbFormat.setCurrentText(saved_format if saved_format in ["WAV", "MP3"] else "WAV")
            if saved_engine == "gTTS":
                saved_engine = "Neural TTS"
            self.cmbEngine.setCurrentText(saved_engine if saved_engine in ["System TTS", "Neural TTS"] else "System TTS")
            if self.cmbLanguage.findText(saved_language) >= 0:
                self.cmbLanguage.setCurrentText(saved_language)
            if self.cmbVoice.findText(saved_voice) >= 0:
                self.cmbVoice.setCurrentText(saved_voice)
            if self.cmbStyle.findText(saved_style) >= 0:
                self.cmbStyle.setCurrentText(saved_style)
            if self.cmbEmotion.findText(saved_emotion) >= 0:
                self.cmbEmotion.setCurrentText(saved_emotion)
            self.spnRate.setValue(int(self.settings.value("rate", 160)))
            self.spnPitch.setValue(int(self.settings.value("pitch", 0)))
            self.spnVolume.setValue(int(self.settings.value("volume", 85)))
            self.chkAutoOpen.setChecked(str(self.settings.value("auto_open", "true")).lower() in ["1", "true", "yes"])
            if saved_output_path:
                self.txtOutPath.setText(str(saved_output_path))
            if saved_sample_voice:
                self.txtSampleVoice.setText(str(saved_sample_voice))
        finally:
            self._restoring_settings = False

        self._sync_engine_for_format()
        self._apply_voice_style()
        self._update_sample_voice_status()

    def _save_settings(self):
        if self._restoring_settings:
            return
        self.settings.setValue("format", self.cmbFormat.currentText())
        self.settings.setValue("engine", self.cmbEngine.currentText())
        self.settings.setValue("language", self.cmbLanguage.currentText())
        self.settings.setValue("voice", self.cmbVoice.currentText())
        self.settings.setValue("style", self.cmbStyle.currentText())
        self.settings.setValue("emotion", self.cmbEmotion.currentText())
        self.settings.setValue("rate", self.spnRate.value())
        self.settings.setValue("pitch", self.spnPitch.value())
        self.settings.setValue("volume", self.spnVolume.value())
        self.settings.setValue("output_path", self.txtOutPath.text().strip())
        self.settings.setValue("sample_voice_path", self.txtSampleVoice.text().strip())
        self.settings.setValue("auto_open", self.chkAutoOpen.isChecked())

    def _format_sample_duration(self, seconds):
        total_seconds = max(0, int(round(seconds)))
        minutes, remaining_seconds = divmod(total_seconds, 60)
        return f"{minutes}:{remaining_seconds:02d}"

    def _read_wav_duration(self, path):
        with wave.open(path, "rb") as wav_file:
            frame_rate = wav_file.getframerate()
            frame_count = wav_file.getnframes()
            if frame_rate <= 0:
                return None
            return frame_count / float(frame_rate)

    def _sample_voice_summary(self, path):
        sample_path = Path(path)
        if not sample_path.exists():
            return "Sample file not found. Please choose a valid audio file."

        suffix = sample_path.suffix.lower()
        if suffix == ".wav":
            try:
                duration_seconds = self._read_wav_duration(str(sample_path))
            except Exception:
                duration_seconds = None
            if duration_seconds is not None:
                duration_label = self._format_sample_duration(duration_seconds)
                recommendation = "Recommended length" if 30 <= duration_seconds <= 180 else "Outside recommended 30s-3m range"
                return f"{sample_path.name} loaded. WAV duration: {duration_label}. {recommendation}."

        return f"{sample_path.name} loaded. Recommended sample length is 30 seconds to 3 minutes."

    def _update_sample_voice_status(self):
        sample_path = self.txtSampleVoice.text().strip()
        if not sample_path:
            self.lblSampleVoiceStatus.setText("No sample selected yet.")
            return
        self.lblSampleVoiceStatus.setText(self._sample_voice_summary(sample_path))

    def _update_engine_hint(self):
        engine = self.cmbEngine.currentText()
        output_format = self.cmbFormat.currentText().lower()
        if engine == "Neural TTS":
            if output_format == "mp3":
                self.lblHint.setText("Tip: MP3 export is using Neural TTS. Pick Female or Male, then try a Style preset like Warm Narrator or Energetic.")
            else:
                self.lblHint.setText("Tip: Neural TTS can preview and speak with more natural voices. Style presets tune rate, pitch, and volume automatically.")
        elif not self.systemTtsAvailable:
            self.lblHint.setText("Tip: Windows System TTS is not available on this machine right now. Neural TTS may still work for MP3, Speak, and Preview.")
        else:
            self.lblHint.setText("Tip: System TTS uses your selected voice, rate, pitch, and volume. Khmer text in Auto mode will fall back to Neural TTS when Windows has no matching Khmer voice.")

    def _update_runtime_controls(self):
        self.cmbFormat.setToolTip("WAV exports with System TTS. MP3 exports with Neural TTS.")
        self.cmbEngine.setToolTip("Choose the engine for Speak and Preview. WAV export always uses System TTS, and MP3 export always uses Neural TTS.")
        self.cmbEngine.setEnabled(True)
        self.cmbVoice.setEnabled(True)
        self.sldRate.setEnabled(True)
        self.spnRate.setEnabled(True)
        self.sldPitch.setEnabled(True)
        self.spnPitch.setEnabled(True)
        self.sldVolume.setEnabled(True)
        self.spnVolume.setEnabled(True)
        self.btnPause.setEnabled(self.activeJob is not None or self.mediaPlayer.state() == QtMultimedia.QMediaPlayer.PlayingState)
        if self.activeJob is None:
            self.btnSpeak.setEnabled(True)
            self.btnPreview.setEnabled(True)
            self.btnSaveAudio.setEnabled(True)

    def _set_busy_state(self, label):
        self.activeJob = label
        self.lblStatus.setText(f"Status: {label}...")
        self.progress.setRange(0, 100)
        self.progress.setValue(1)
        self.progressTimer.start()
        self.badge.setText("WORKING")
        self.btnSpeak.setEnabled(False)
        self.btnPreview.setEnabled(False)
        self.btnPause.setEnabled(False)
        self.btnSaveAudio.setEnabled(False)

    def _set_idle_state(self, label):
        self.activeJob = None
        status_label = label
        if label == "Ready":
            status_label = f"Ready ({self.cmbEngine.currentText()} / {self.cmbFormat.currentText()})"
        self.progressTimer.stop()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.lblStatus.setText(f"Status: {status_label}")
        self.badge.setText("READY")
        self._update_runtime_controls()

    def _advance_progress(self):
        current = self.progress.value()
        if current < 85:
            self.progress.setValue(current + 3)
        elif current < 95:
            self.progress.setValue(current + 1)

    def _show_error(self, title, message):
        self._set_idle_state("Error")
        self._show_message(QtWidgets.QMessageBox.Warning, title, message)

    def _show_info(self, title, message):
        self._show_message(QtWidgets.QMessageBox.Information, title, message)

    def _show_message(self, icon, title, message):
        box = QtWidgets.QMessageBox(self)
        box.setIcon(icon)
        box.setWindowTitle(title)
        box.setText(message)
        box.setStandardButtons(QtWidgets.QMessageBox.Ok)
        box.setStyleSheet(
            """
            QMessageBox {
                background: #f6f7fb;
            }
            QMessageBox QLabel {
                color: #18212b;
                font-size: 14px;
            }
            QMessageBox QPushButton {
                min-width: 88px;
                padding: 8px 18px;
                border-radius: 10px;
                background: #e7ebf3;
                border: 1px solid #c8d0dd;
                color: #17202a;
            }
            QMessageBox QPushButton:hover {
                background: #dbe2ee;
            }
            QMessageBox QPushButton:pressed {
                background: #cfd8e6;
            }
            """
        )
        box.exec_()

    def _add_history(self, message):
        timestamp = QtCore.QDateTime.currentDateTime().toString("yyyy-MM-dd HH:mm:ss")
        self.actionHistoryItems.append(f"[{timestamp}] {message}")

    def _load_installed_voices(self):
        script = """
        Add-Type -AssemblyName System.Speech
        $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
        $synth.GetInstalledVoices() | ForEach-Object {
            $name = $_.VoiceInfo.Name
            $culture = $_.VoiceInfo.Culture.Name
            Write-Output "$name|$culture"
        }
        """
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                check=True,
                encoding="utf-8",
                errors="ignore",
            )
            voice_lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        except Exception:
            voice_lines = []

        voices = []
        for line in voice_lines:
            if "|" in line:
                name, culture = line.split("|", 1)
            else:
                name, culture = line, ""
            voices.append({"name": name.strip(), "culture": culture.strip()})

        self.systemVoices = voices
        self.systemTtsAvailable = bool(voices)
        self._refresh_voice_choices()

    def _refresh_voice_choices(self):
        current_voice = self.cmbVoice.currentText().strip()
        self.cmbVoice.blockSignals(True)
        self.cmbVoice.clear()

        if self.cmbEngine.currentText() == "Neural TTS":
            voice_items = self._neural_voice_options()
            labels = [voice["label"] for voice in voice_items]
            self.cmbVoice.addItems(labels)
            self.cmbVoice.setCurrentText(current_voice if current_voice in labels else self._default_neural_voice_label())
        else:
            self.cmbVoice.addItem("Default")
            if self.systemVoices:
                self.cmbVoice.addItems([voice["name"] for voice in self.systemVoices])
            if self.cmbVoice.findText(current_voice) >= 0:
                self.cmbVoice.setCurrentText(current_voice)
            else:
                self.cmbVoice.setCurrentText("Default")

        self.cmbVoice.blockSignals(False)

    def _neural_voice_options(self, text=""):
        effective_language = self._effective_language(text)
        return NEURAL_VOICE_OPTIONS.get(effective_language, NEURAL_VOICE_OPTIONS["English (US)"])

    def _default_neural_voice_label(self, gender=None, text=""):
        voice_items = self._neural_voice_options(text)
        if gender:
            preferred_labels = PREFERRED_NEURAL_VOICE_LABELS.get(gender, [])
            for preferred_label in preferred_labels:
                for voice in voice_items:
                    if voice["label"] == preferred_label:
                        return voice["label"]
            for voice in voice_items:
                if voice["gender"] == gender:
                    return voice["label"]
        return voice_items[0]["label"]

    def _find_neural_voice(self, label, text=""):
        for voice in self._neural_voice_options(text):
            if voice["label"] == label:
                return voice
        return None

    def _apply_voice_style(self):
        if self._restoring_settings:
            return

        style_name = self.cmbStyle.currentText()
        emotion_name = self.cmbEmotion.currentText()
        style_preset = VOICE_STYLE_PRESETS.get(style_name)
        emotion_preset = EMOTION_PRESETS.get(emotion_name, EMOTION_PRESETS["ធម្មតា"])
        if not style_preset:
            return

        if self.cmbEngine.currentText() == "Neural TTS" and style_preset["voice_gender"]:
            self.cmbVoice.setCurrentText(self._default_neural_voice_label(style_preset["voice_gender"]))

        self.spnRate.setValue(max(self.spnRate.minimum(), min(self.spnRate.maximum(), style_preset["rate"] + emotion_preset["rate_delta"])))
        self.spnPitch.setValue(max(self.spnPitch.minimum(), min(self.spnPitch.maximum(), style_preset["pitch"] + emotion_preset["pitch_delta"])))
        self.spnVolume.setValue(max(self.spnVolume.minimum(), min(self.spnVolume.maximum(), style_preset["volume"] + emotion_preset["volume_delta"])))

    def _ensure_system_tts(self):
        if self.systemTtsAvailable:
            return True
        self._show_error(
            "System TTS Unavailable",
            "Windows System TTS could not find an installed voice on this machine. Try Neural TTS or install a Windows speech voice first.",
        )
        return False

    def _selected_voice(self):
        voice = self.cmbVoice.currentText().strip()
        if voice and voice != "Default":
            return voice
        language_prefixes = self._selected_language_prefixes()
        for voice_info in self.systemVoices:
            culture = voice_info.get("culture", "").lower()
            if any(culture.startswith(prefix) for prefix in language_prefixes):
                return voice_info["name"]
        return ""

    def _detect_text_language(self, text):
        sample = (text or "").strip()
        if not sample:
            return "English (US)"

        char_counts = {
            "Khmer": 0,
            "Japanese": 0,
            "French": 0,
            "German": 0,
            "Spanish": 0,
            "English (US)": 0,
        }

        for char in sample:
            codepoint = ord(char)
            if 0x1780 <= codepoint <= 0x17FF:
                char_counts["Khmer"] += 1
            elif 0x3040 <= codepoint <= 0x30FF or 0x31F0 <= codepoint <= 0x31FF:
                char_counts["Japanese"] += 1
            elif char in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ":
                char_counts["English (US)"] += 1
            elif char in "àâæçéèêëîïôœùûüÿ":
                char_counts["French"] += 2
            elif char in "äöüß":
                char_counts["German"] += 2
            elif char in "áéíñóúü¿¡":
                char_counts["Spanish"] += 2

        if char_counts["Khmer"]:
            return "Khmer"
        if char_counts["Japanese"]:
            return "Japanese"
        if char_counts["French"] > char_counts["English (US)"] * 0.15:
            return "French"
        if char_counts["German"] > char_counts["English (US)"] * 0.15:
            return "German"
        if char_counts["Spanish"] > char_counts["English (US)"] * 0.15:
            return "Spanish"
        return "English (US)"

    def _effective_language(self, text=""):
        selected = self.cmbLanguage.currentText()
        if selected != "Auto":
            return selected
        return self._detect_text_language(text or self.textEdit.toPlainText())

    def _language_prefixes_for(self, language_name):
        return {
            "Auto": [],
            "English (US)": ["en-us"],
            "English (UK)": ["en-gb", "en-uk"],
            "Khmer": ["km", "km-kh"],
            "French": ["fr"],
            "German": ["de"],
            "Spanish": ["es"],
            "Japanese": ["ja"],
        }.get(language_name, [])

    def _has_system_voice_for_language(self, language_name):
        language_prefixes = self._language_prefixes_for(language_name)
        if not language_prefixes:
            return bool(self.systemVoices)
        return any(
            any(voice_info.get("culture", "").lower().startswith(prefix) for prefix in language_prefixes)
            for voice_info in self.systemVoices
        )

    def _selected_language_prefixes(self):
        return self._language_prefixes_for(self._effective_language())

    def _selected_ssml_language(self):
        return {
            "Auto": "en-US",
            "English (US)": "en-US",
            "English (UK)": "en-GB",
            "Khmer": "km-KH",
            "French": "fr-FR",
            "German": "de-DE",
            "Spanish": "es-ES",
            "Japanese": "ja-JP",
        }.get(self._effective_language(), "en-US")

    def _selected_gtts_language(self):
        return {
            "Auto": "en",
            "English (US)": "en",
            "English (UK)": "en",
            "Khmer": "km",
            "French": "fr",
            "German": "de",
            "Spanish": "es",
            "Japanese": "ja",
        }.get(self._effective_language(), "en")

    def _prefer_gtts_for_text(self, text):
        effective_language = self._effective_language(text)
        return effective_language == "Khmer" and not self._has_system_voice_for_language(effective_language)

    def _selected_neural_voice(self, text=""):
        selected_voice = self.cmbVoice.currentText().strip()
        voice_info = self._find_neural_voice(selected_voice, text)
        if voice_info:
            return voice_info["name"]
        return self._neural_voice_options(text)[0]["name"]

    def _neural_rate(self):
        percentage = round((self.spnRate.value() - 160) * 0.6)
        return f"{percentage:+d}%"

    def _neural_volume(self):
        percentage = round((self.spnVolume.value() - 85) * 1.2)
        return f"{percentage:+d}%"

    def _neural_pitch(self):
        hz = self.spnPitch.value() * 3
        return f"{hz:+d}Hz"

    def _gtts_cache_path(self, text, language_code):
        cache_key = hashlib.sha1(
            f"{language_code}\n{self._selected_neural_voice(text)}\n{self._neural_rate()}\n{self._neural_volume()}\n{self._neural_pitch()}\n{text}".encode("utf-8")
        ).hexdigest()
        return str(self.gttsCacheDir / f"{cache_key}.mp3")

    def _cleanup_gtts_worker(self):
        if self.gttsThread:
            self.gttsThread.quit()
            self.gttsThread.wait(2000)
        self.gttsWorker = None
        self.gttsThread = None
        self.activeGttsMode = None

    def _start_gtts_job(self, text, label, output_path=""):
        language_code = self._selected_gtts_language()
        cache_path = self._gtts_cache_path(text, language_code)
        is_export = bool(output_path)
        self.pendingGttsLabel = label
        voice_name = self._selected_neural_voice(text)
        rate = self._neural_rate()
        volume = self._neural_volume()
        pitch = self._neural_pitch()

        if is_export and os.path.exists(cache_path):
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cache_path, output_path)
            self.progress.setValue(100)
            self._add_history(f"Saved MP3 from cache: {output_path}")
            self._set_idle_state("Saved audio")
            if self.chkAutoOpen.isChecked():
                self._open_output_folder(output_path)
            return

        if not is_export and os.path.exists(cache_path):
            self._play_audio_file(cache_path, label, cache_hit=True)
            return

        self._stop_tts()
        self.gttsRequestId += 1
        self.activeGttsMode = "export" if is_export else "playback"
        self._set_busy_state(f"{label} with Neural TTS")
        self.gttsThread = QtCore.QThread(self)
        self.gttsWorker = GttsWorker(
            self.gttsRequestId,
            text,
            language_code,
            cache_path,
            output_path,
            voice_name=voice_name,
            rate=rate,
            volume=volume,
            pitch=pitch,
        )
        self.gttsWorker.moveToThread(self.gttsThread)
        self.gttsThread.started.connect(self.gttsWorker.run)
        self.gttsWorker.finished.connect(self._on_gtts_job_finished)
        self.gttsWorker.error.connect(self._on_gtts_job_error)
        self.gttsWorker.finished.connect(self.gttsThread.quit)
        self.gttsWorker.error.connect(self.gttsThread.quit)
        self.gttsThread.finished.connect(self._cleanup_gtts_worker)
        self.gttsThread.start()

    def _play_audio_file(self, audio_path, label, cache_hit=False):
        media = QtMultimedia.QMediaContent(QtCore.QUrl.fromLocalFile(audio_path))
        self.mediaPlayer.setMedia(media)
        self.mediaPlayer.setVolume(self.spnVolume.value())
        self._set_busy_state(label)
        self.mediaPlayer.play()
        self.btnPause.setEnabled(True)
        history_suffix = " from cache" if cache_hit else ""
        self._add_history(f"{label} started with Neural TTS{history_suffix}")

    def _speak_with_gtts(self, text, label):
        self._start_gtts_job(text, label)

    def _pitch_percent(self):
        return max(-50, min(50, self.spnPitch.value() * 4))

    def _build_ssml(self, text):
        escaped_text = html.escape(text).replace("\r\n", "\n").replace("\n", '<break time="350ms"/>')
        language = self._selected_ssml_language()
        return (
            f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{language}">'
            f'<prosody pitch="{self._pitch_percent():+d}%">{escaped_text}</prosody>'
            f"</speak>"
        )

    def _sapi_rate(self):
        return max(-10, min(10, round((self.spnRate.value() - 150) / 10)))

    def _powershell_args(self, script):
        encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        return ["-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]

    def _build_system_tts_script(self, text, output_path=""):
        ssml_b64 = base64.b64encode(self._build_ssml(text).encode("utf-8")).decode("ascii")
        voice_b64 = base64.b64encode(self._selected_voice().encode("utf-8")).decode("ascii")
        path_b64 = base64.b64encode(output_path.encode("utf-8")).decode("ascii")
        return f"""
        Add-Type -AssemblyName System.Speech
        $ssml = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{ssml_b64}'))
        $voice = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{voice_b64}'))
        $outputPath = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{path_b64}'))
        $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
        $synth.Rate = {self._sapi_rate()}
        $synth.Volume = {self.spnVolume.value()}
        if ($voice) {{
            try {{ $synth.SelectVoice($voice) }} catch {{ }}
        }}
        if ($outputPath) {{
            $directory = Split-Path -Parent $outputPath
            if ($directory -and -not (Test-Path $directory)) {{
                New-Item -ItemType Directory -Path $directory -Force | Out-Null
            }}
            $synth.SetOutputToWaveFile($outputPath)
            $synth.SpeakSsml($ssml)
            $synth.Dispose()
        }} else {{
            $synth.SpeakSsml($ssml)
            $synth.Dispose()
        }}
        """

    def _start_powershell_job(self, script, label):
        self._stop_tts()
        self.stopRequested = False
        self.ttsProcess = QtCore.QProcess(self)
        self.ttsProcess.setProcessChannelMode(QtCore.QProcess.MergedChannels)
        self.ttsProcess.finished.connect(self._on_tts_finished)
        self.ttsProcess.errorOccurred.connect(self._on_tts_error)
        self.ttsProcess.start("powershell", self._powershell_args(script))
        if not self.ttsProcess.waitForStarted(3000):
            self._show_error("PowerShell Error", "Could not start the Windows speech engine.")
            return
        self._set_busy_state(label)
        self._add_history(f"{label} started")

    def _on_tts_finished(self, exit_code, _exit_status):
        output = ""
        if self.ttsProcess:
            output = bytes(self.ttsProcess.readAllStandardOutput()).decode("utf-8", errors="ignore").strip()
        if self.stopRequested:
            self.stopRequested = False
            return
        if exit_code != 0:
            self._show_error("Speech Error", output or "The speech process ended with an error.")
            return

        completed_job = self.activeJob or "Done"
        self._set_idle_state(completed_job)
        self.progress.setValue(100)
        self._add_history(f"{completed_job} finished")
        if completed_job == "Saving audio":
            output_path = self.txtOutPath.text().strip()
            if self.chkAutoOpen.isChecked() and output_path:
                self._open_output_folder(output_path)

    def _on_tts_error(self, _error):
        if self.stopRequested:
            return
        output = ""
        if self.ttsProcess:
            output = bytes(self.ttsProcess.readAllStandardOutput()).decode("utf-8", errors="ignore").strip()
        self._show_error("Speech Error", output or "The speech engine could not complete the request.")

    def _on_media_state_changed(self, state):
        if state == QtMultimedia.QMediaPlayer.PausedState:
            self.lblStatus.setText("Status: Paused")

    def _on_media_status_changed(self, status):
        if status == QtMultimedia.QMediaPlayer.EndOfMedia:
            completed_job = self.activeJob or "Playback"
            self._set_idle_state(f"{completed_job} finished")
            self.progress.setValue(100)
            self._add_history(f"{completed_job} finished")
            self.mediaPlayer.stop()

    def _on_media_error(self, _error):
        error_message = self.mediaPlayer.errorString().strip() or "The audio player could not play the generated Neural TTS file."
        self._show_error("Playback Error", error_message)

    def _on_gtts_job_finished(self, request_id, final_path, source_path, cache_hit, is_export):
        if request_id != self.gttsRequestId:
            return
        if is_export:
            self.progress.setValue(100)
            self._add_history(f"Saved MP3{' from cache' if cache_hit else ''}: {final_path}")
            self._set_idle_state("Saved audio")
            if self.chkAutoOpen.isChecked():
                self._open_output_folder(final_path)
            return

        self._play_audio_file(source_path, self.pendingGttsLabel or "Playback", cache_hit=cache_hit)

    def _on_gtts_job_error(self, request_id, error_kind, message):
        if request_id != self.gttsRequestId:
            return
        title = "Neural TTS Playback Failed" if self.activeGttsMode == "playback" else "MP3 Export Failed"
        if error_kind == "missing_dependency":
            title = "Neural TTS Missing"
        self._show_error(title, message)

    def _export_mp3_with_gtts(self, output_path):
        self._start_gtts_job(self.textEdit.toPlainText(), "Saving audio", output_path=output_path)

    def _open_output_folder(self, output_path):
        folder = str(Path(output_path).resolve().parent)
        if os.path.isdir(folder):
            os.startfile(folder)

    def closeEvent(self, event):
        self._save_settings()
        self._stop_tts()
        super().closeEvent(event)

    def _update_counter(self):
        txt = self.textEdit.toPlainText()
        self.inputCounter.setText(f"{len(txt)} chars")

    def _reset_voice_controls(self):
        self.cmbFormat.setCurrentText("WAV")
        self.cmbLanguage.setCurrentIndex(0)
        self.cmbVoice.setCurrentIndex(0)
        self.cmbStyle.setCurrentText("Default")
        self.cmbEmotion.setCurrentText("ធម្មតា")
        self.txtSampleVoice.clear()
        self.sldRate.setValue(160)
        self.sldPitch.setValue(0)
        self.sldVolume.setValue(85)
        self.chkNormalize.setChecked(True)
        self.chkAutoOpen.setChecked(True)
        self._set_idle_state("បានកំណត់សំឡេងឡើងវិញ")

    def _apply_styles(self):
        # Premium dark glass UI
        self.setWindowTitle("Convert to Voice")

        base = """
        * {
            font-family: "Khmer OS Battambang", "Khmer UI", "Leelawadee UI", "Segoe UI";
            color: rgba(245, 246, 250, 0.94);
        }
        QMainWindow, QWidget#centralwidget {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                        stop:0 rgba(10, 12, 18, 1),
                                        stop:1 rgba(16, 20, 30, 1));
        }

        QScrollArea#rightScroll {
            background: transparent;
            border: none;
        }
        QScrollArea#rightScroll > QWidget > QWidget {
            background: transparent;
        }

        QFrame#topBar, QFrame#leftPanel, QFrame#rightPanel, QFrame#footer,
        QFrame#inputGroup, QFrame#voiceGroup, QFrame#controlsGroup, QFrame#exportGroup, QFrame#sampleVoiceGroup, QFrame#quickGroup {
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.10);
            border-radius: 14px;
        }

        QFrame#exportGroup, QFrame#sampleVoiceGroup {
            background: rgba(255, 255, 255, 0.075);
            border: 1px solid rgba(110, 200, 170, 0.18);
        }

        QLabel#subTitleLabel, QLabel#lblHint, QLabel#inputCounter, QLabel#lblStatus, QLabel#lblSampleVoiceStatus {
            color: rgba(245, 246, 250, 0.70);
        }

        QLabel#exportHint, QLabel#sampleVoiceHint, QLabel#lblFormat, QLabel#lblOutPath, QLabel#lblSampleVoice {
            color: rgba(245, 246, 250, 0.74);
        }

        QLabel#exportHint {
            padding-bottom: 4px;
        }

        QLabel#badge {
            background: rgba(0, 255, 170, 0.10);
            border: 1px solid rgba(0, 255, 170, 0.25);
            border-radius: 10px;
            padding: 4px 10px;
            color: rgba(170, 255, 225, 0.95);
        }

        QLabel#appIcon {
            background: rgba(255, 255, 255, 0.07);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 12px;
        }

        QTextEdit, QPlainTextEdit, QLineEdit, QComboBox, QSpinBox {
            background: rgba(10, 12, 18, 0.65);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 12px;
            padding: 10px 12px;
            selection-background-color: rgba(120, 140, 255, 0.35);
        }

        QTextEdit:focus, QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
            border: 1px solid rgba(120, 140, 255, 0.55);
            background: rgba(10, 12, 18, 0.78);
        }

        QComboBox::drop-down {
            border: none;
            width: 30px;
        }
        QComboBox::down-arrow {
            image: none;
            border: none;
            width: 0;
            height: 0;
        }
        QComboBox QAbstractItemView {
            background: rgba(248, 249, 252, 0.98);
            border: 1px solid rgba(25, 35, 48, 0.14);
            color: rgba(24, 33, 43, 0.96);
            outline: none;
            padding: 4px;
            selection-background-color: rgba(24, 124, 255, 0.96);
            selection-color: rgb(255, 255, 255);
        }
        QComboBox QAbstractItemView::item {
            min-height: 24px;
            padding: 4px 8px;
            color: rgba(24, 33, 43, 0.96);
            background: transparent;
        }
        QComboBox QAbstractItemView::item:selected {
            color: rgb(255, 255, 255);
            background: rgba(24, 124, 255, 0.96);
        }
        QComboBox QAbstractItemView::item:hover {
            color: rgba(24, 33, 43, 0.96);
            background: rgba(210, 225, 250, 0.95);
        }

        QPushButton {
            background: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 12px;
            padding: 9px 12px;
        }
        QPushButton:hover {
            background: rgba(255, 255, 255, 0.12);
            border: 1px solid rgba(255, 255, 255, 0.20);
        }
        QPushButton:pressed {
            background: rgba(120, 140, 255, 0.18);
            border: 1px solid rgba(120, 140, 255, 0.30);
        }

        QPushButton#btnSpeak {
            background: rgba(120, 140, 255, 0.18);
            border: 1px solid rgba(120, 140, 255, 0.35);
        }
        QPushButton#btnSpeak:hover {
            background: rgba(120, 140, 255, 0.26);
        }
        QPushButton#btnSaveAudio {
            background: rgba(0, 255, 170, 0.12);
            border: 1px solid rgba(0, 255, 170, 0.28);
        }
        QPushButton#btnSaveAudio:hover {
            background: rgba(0, 255, 170, 0.18);
        }
        QPushButton#btnBrowse {
            background: rgba(88, 92, 103, 0.82);
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 14px;
            padding: 10px 22px;
            color: rgba(250, 251, 255, 0.96);
        }
        QPushButton#btnBrowse:hover {
            background: rgba(102, 106, 118, 0.92);
            border: 1px solid rgba(255, 255, 255, 0.20);
        }
        QPushButton#btnBrowse:pressed {
            background: rgba(78, 82, 93, 0.98);
            border: 1px solid rgba(255, 255, 255, 0.12);
        }
        QPushButton#btnPreview {
            background: rgba(255, 255, 255, 0.07);
            border: 1px solid rgba(255, 255, 255, 0.12);
        }
        QPushButton#btnPreview:hover {
            background: rgba(255, 255, 255, 0.11);
        }

        QComboBox#cmbFormat {
            background: rgba(12, 15, 22, 0.78);
            border: 1px solid rgba(255, 255, 255, 0.10);
        }

        QLineEdit#txtOutPath {
            background: rgba(12, 15, 22, 0.96);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 14px;
            padding: 11px 16px;
            color: rgba(238, 242, 250, 0.95);
        }
        QLineEdit#txtOutPath:focus {
            background: rgba(16, 20, 28, 0.98);
            border: 1px solid rgba(130, 146, 175, 0.42);
        }
        QLineEdit#txtOutPath::placeholder {
            color: rgba(190, 198, 214, 0.56);
        }

        QCheckBox#chkAutoOpen {
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 10px;
            padding: 8px 10px;
        }

        QCheckBox {
            spacing: 10px;
        }
        QCheckBox::indicator {
            width: 18px;
            height: 18px;
            border-radius: 6px;
            background: rgba(10, 12, 18, 0.65);
            border: 1px solid rgba(255, 255, 255, 0.14);
        }
        QCheckBox::indicator:checked {
            background: rgba(120, 140, 255, 0.35);
            border: 1px solid rgba(120, 140, 255, 0.55);
        }

        QSlider::groove:horizontal {
            height: 6px;
            background: rgba(255, 255, 255, 0.10);
            border-radius: 3px;
        }
        QSlider::handle:horizontal {
            width: 18px;
            margin: -7px 0;
            border-radius: 9px;
            background: rgba(255, 255, 255, 0.20);
            border: 1px solid rgba(255, 255, 255, 0.22);
        }
        QProgressBar {
            background: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 8px;
            color: rgba(245, 246, 250, 0.96);
            text-align: center;
            font-weight: 600;
        }
        QProgressBar::chunk {
            background: rgba(120, 140, 255, 0.45);
            border-radius: 8px;
        }

        QMenuBar {
            background: rgba(255, 255, 255, 0.04);
            border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        }
        QMenuBar::item {
            padding: 8px 10px;
            background: transparent;
        }
        QMenuBar::item:selected {
            background: rgba(255, 255, 255, 0.08);
            border-radius: 10px;
        }
        QMenu {
            background: rgba(18, 22, 32, 0.98);
            border: 1px solid rgba(255, 255, 255, 0.10);
            border-radius: 10px;
            padding: 6px;
        }
        QMenu::item {
            padding: 8px 10px;
            border-radius: 8px;
        }
        QMenu::item:selected {
            background: rgba(120, 140, 255, 0.20);
        }
        """
        self.setStyleSheet(base)


def main():
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Convert to Voice")
    app.setFont(QtGui.QFont("Khmer OS Battambang", 10))
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
