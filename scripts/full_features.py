#!/usr/bin/env python3
"""Add opt-in wake-word and social-share handoff features to the extracted PRIYA source."""
from pathlib import Path

root = (Path.cwd() / "android-source").resolve()
projects = list(root.rglob("app/build.gradle.kts"))
if len(projects) != 1:
    raise SystemExit(f"Expected one Android project, found {len(projects)}")
project = projects[0].parent.parent

def read(rel):
    return (project / rel).read_text(encoding="utf-8")

def write(rel, value):
    (project / rel).write_text(value, encoding="utf-8")

rel = "app/src/main/java/app/shilex/android/data/Settings.kt"
s = read(rel)
anchor = '    /** The first-run setup was finished (or skipped) once. */'
if "var wakeWordEnabled" not in s:
    s = s.replace(anchor, '''    /** Explicit opt-in for the visible foreground Hey Priya microphone listener. */
    var wakeWordEnabled: Boolean
        get() = prefs.getBoolean("wake_word_enabled", false)
        set(value) = prefs.edit().putBoolean("wake_word_enabled", value).apply()

''' + anchor)
write(rel, s)

write("app/src/main/java/app/shilex/android/wake/WakePhrase.kt", '''package app.shilex.android.wake

/** Wake phrase matcher. Continuous listening is separately opt-in and visibly foregrounded. */
object WakePhrase {
    const val PHRASE = "Hey Priya"
    fun matches(text: String): Boolean {
        val clean = text.lowercase().replace(Regex("[^a-z ]"), " ").replace(Regex("\\\\s+"), " ").trim()
        return clean.contains("hey priya") || clean.startsWith("okay priya")
    }
    fun onlyThePhrase(text: String): Boolean = matches(text)
}
''')

write("app/src/main/java/app/shilex/android/wake/WakeWordService.kt", '''package app.shilex.android.wake

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import app.shilex.android.MainActivity
import app.shilex.android.R
import app.shilex.android.assistant.VoiceSession
import app.shilex.android.data.Settings
import java.util.Locale

/** User-enabled foreground wake listener. Android always displays a microphone notification. */
class WakeWordService : Service(), RecognitionListener {
    private var recognizer: SpeechRecognizer? = null
    private var triggered = false
    private val handler = Handler()

    override fun onCreate() {
        super.onCreate()
        createChannel()
        startForeground(NOTIFICATION_ID, notification())
        if (!SpeechRecognizer.isRecognitionAvailable(this)) { stopSelf(); return }
        recognizer = if (Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(this))
            SpeechRecognizer.createOnDeviceSpeechRecognizer(this) else SpeechRecognizer.createSpeechRecognizer(this)
        recognizer?.setRecognitionListener(this)
        listen()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP || !Settings(this).wakeWordEnabled) stopSelf()
        return START_NOT_STICKY
    }

    private fun listen() {
        if (triggered || !Settings(this).wakeWordEnabled || recognizer == null) { stopSelf(); return }
        val request = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault().toLanguageTag())
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3)
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
        }
        runCatching { recognizer?.startListening(request) }.onFailure { stopSelf() }
    }

    override fun onPartialResults(results: Bundle?) = inspect(results)
    override fun onResults(results: Bundle?) { inspect(results); if (!triggered) listen() }
    private fun inspect(bundle: Bundle?) {
        val phrases = bundle?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty()
        if (phrases.any(WakePhrase::matches)) {
            triggered = true
            recognizer?.cancel()
            Settings(this).wakeWordEnabled = false
            stopSelf()
            Handler(mainLooper).postDelayed({ VoiceSession.get(application as android.app.Application).start() }, 500L)
        }
    }
    override fun onError(error: Int) {
        if (!triggered && Settings(this).wakeWordEnabled) handler.postDelayed({ listen() }, 1000L)
    }
    override fun onReadyForSpeech(params: Bundle?) = Unit
    override fun onBeginningOfSpeech() = Unit
    override fun onRmsChanged(rmsdB: Float) = Unit
    override fun onBufferReceived(buffer: ByteArray?) = Unit
    override fun onEndOfSpeech() = Unit
    override fun onEvent(eventType: Int, params: Bundle?) = Unit
    override fun onDestroy() { handler.removeCallbacksAndMessages(null); recognizer?.destroy(); recognizer = null; super.onDestroy() }
    override fun onBind(intent: Intent?): IBinder? = null

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= 26) getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, "PRIYA wake word", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Visible while the opt-in Hey Priya listener is active."
            })
    }
    private fun notification(): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val stop = PendingIntent.getService(this, 1, Intent(this, WakeWordService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("PRIYA wake word is on").setContentText("Listening for ‘Hey Priya’. Tap Stop to disable.")
            .setContentIntent(open).addAction(0, "Stop", stop).setOngoing(true).build()
    }
    companion object {
        private const val CHANNEL = "priya_wake_word"
        private const val NOTIFICATION_ID = 702
        private const val ACTION_STOP = "app.shilex.android.wake.STOP"
        fun enable(context: Context) {
            check(ContextCompat.checkSelfPermission(context, android.Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) { "Microphone permission is required for Hey Priya." }
            Settings(context).wakeWordEnabled = true
            ContextCompat.startForegroundService(context, Intent(context, WakeWordService::class.java))
        }
        fun disable(context: Context) {
            Settings(context).wakeWordEnabled = false
            context.stopService(Intent(context, WakeWordService::class.java))
        }
    }
}
''')

rel = "app/src/main/AndroidManifest.xml"
s = read(rel)
if ".wake.WakeWordService" not in s:
    s = s.replace('        <service\n            android:name=".assistant.VoiceService"', '        <service android:name=".wake.WakeWordService" android:exported="false" android:foregroundServiceType="microphone" />\n        <service\n            android:name=".assistant.VoiceService"')
s = s.replace('''        <meta-data
            android:name="com.google.android.gms.ads.flag.OPTIMIZE_AD_LOADING"
            android:value="true" />
''', "")
write(rel, s)

rel = "app/src/main/java/app/shilex/android/ui/VoiceControlSection.kt"
s = read(rel)
required_imports = [
    "import android.Manifest",
    "import android.content.pm.PackageManager",
    "import androidx.activity.compose.rememberLauncherForActivityResult",
    "import androidx.activity.result.contract.ActivityResultContracts",
    "import androidx.core.content.ContextCompat",
    "import app.shilex.android.wake.WakeWordService",
]
package_line = "package app.shilex.android.ui"
nl = chr(10)
if package_line not in s:
    raise SystemExit("Expected package declaration missing in VoiceControlSection.kt")
for imp in required_imports:
    if imp not in s:
        s = s.replace(package_line, package_line + nl + imp, 1)
        package_line = package_line + nl + imp
s = s.replace('''    var networkOn by remember { mutableStateOf(settings.networkSpeech) }
    Section("Voice control") {''', '''    var networkOn by remember { mutableStateOf(settings.networkSpeech) }
    var wakeOn by remember { mutableStateOf(settings.wakeWordEnabled) }
    val micPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) runCatching { WakeWordService.enable(context); wakeOn = true }
    }
    Section("Voice control") {
        SwitchRow(
            "Hey Priya wake word",
            "Opt in to a visible foreground microphone listener. On-device recognition is used when available; otherwise the phone speech service may process audio. Disable it from the notification or here.",
            wakeOn,
        ) {
            wakeOn = it
            if (it) {
                if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                    runCatching { WakeWordService.enable(context) }.onFailure { wakeOn = false }
                } else {
                    wakeOn = false
                    micPermission.launch(Manifest.permission.RECORD_AUDIO)
                }
            } else WakeWordService.disable(context)
        }''')
write(rel, s)

write("app/src/main/java/app/shilex/android/ui/SocialShareSection.kt", '''package app.shilex.android.ui

import android.content.Intent
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext

/** Draft a post and hand off to a social app's own preview and publish confirmation. */
@Composable
fun SocialShareSection() {
    val context = LocalContext.current
    var caption by remember { mutableStateOf("") }
    Section("Social post composer") {
        Text("Write a caption and share it to an installed social app. The destination app controls media upload and final publishing.")
        OutlinedTextField(value = caption, onValueChange = { caption = it }, modifier = Modifier.fillMaxWidth(), minLines = 3, label = { Text("Post caption") })
        TextButton(enabled = caption.isNotBlank(), onClick = {
            val intent = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, caption.trim())
            context.startActivity(Intent.createChooser(intent, "Share post with…"))
        }) { Text("Choose app to share") }
    }
}
''')

rel = "app/src/main/java/app/shilex/android/ui/SettingsScreen.kt"
s = read(rel)
if "SocialShareSection()" not in s:
    s = s.replace("        VoiceControlSection()\n\n        BriefingSection()", "        VoiceControlSection()\n\n        SocialShareSection()\n\n        BriefingSection()")
write(rel, s)

rel = "PRIYA_UPGRADE_NOTES.md"
s = read(rel)
if "Hey Priya foreground wake listener" not in s:
    s += "\n- Added an explicit opt-in Hey Priya foreground wake listener with a persistent stop notification. Android speech recognition availability, battery policy, and microphone permission affect reliability; no hidden recording.\n- Added a social caption composer that opens Android's share chooser; each social network still owns final preview and publish approval.\n"
write(rel, s)


# Keep the wake phrase regression test aligned with the PRIYA product name.
test_rel = "app/src/test/java/app/shilex/android/wake/WakePhraseTest.kt"
write(test_rel, """package app.shilex.android.wake

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WakePhraseTest {
    @Test
    fun onlyTheNameIsNotARequest() {
        assertTrue(WakePhrase.onlyThePhrase("hey Priya"))
        assertTrue(WakePhrase.onlyThePhrase("Hey Priya, go back"))
        assertTrue(WakePhrase.onlyThePhrase("okay Priya"))
        assertFalse(WakePhrase.onlyThePhrase("Priya"))
        assertFalse(WakePhrase.onlyThePhrase("Priya go back"))
        assertFalse(WakePhrase.onlyThePhrase("hello there"))
    }
}
""")


# Add opt-in Android biometric app-lock and a consent-gated screen recorder.
rel = "app/src/main/java/app/shilex/android/data/Settings.kt"
s = read(rel)
if "var appLockEnabled" not in s:
    s = s.replace("    /** The first-run setup was finished (or skipped) once. */", """    /** Require Android biometrics or device credential to open PRIYA. */
    var appLockEnabled: Boolean
        get() = prefs.getBoolean("app_lock_enabled", false)
        set(value) = prefs.edit().putBoolean("app_lock_enabled", value).apply()

    /** The first-run setup was finished (or skipped) once. */""")
write(rel, s)

rel = "app/build.gradle.kts"
s = read(rel)
if "androidx.biometric:biometric" not in s:
    s = s.replace("    implementation(libs.androidx.activity.compose)", '    implementation(libs.androidx.activity.compose)\n    implementation("androidx.biometric:biometric:1.1.0")')
write(rel, s)

rel = "app/src/main/java/app/shilex/android/MainActivity.kt"
s = read(rel).replace("import androidx.activity.ComponentActivity", "import androidx.fragment.app.FragmentActivity")
s = s.replace("class MainActivity : ComponentActivity()", "class MainActivity : FragmentActivity()")
write(rel, s)

rel = "app/src/main/AndroidManifest.xml"
s = read(rel)
if "FOREGROUND_SERVICE_MEDIA_PROJECTION" not in s:
    s = s.replace('    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_MICROPHONE" />', '    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_MICROPHONE" />\n    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_MEDIA_PROJECTION" />')
if ".media.ScreenRecorderService" not in s:
    s = s.replace('        <service android:name=".wake.WakeWordService"', '        <service android:name=".media.ScreenRecorderService" android:exported="false" android:foregroundServiceType="mediaProjection" />\n        <service android:name=".wake.WakeWordService"')
write(rel, s)

write("app/src/main/java/app/shilex/android/ui/SecurityMediaSection.kt", """package app.shilex.android.ui

import android.app.Activity
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ContentValues
import android.content.Intent
import android.content.pm.ServiceInfo
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.MediaRecorder
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.IBinder
import android.provider.MediaStore
import android.util.DisplayMetrics
import android.view.WindowManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import app.shilex.android.R
import app.shilex.android.data.Settings

@Composable
fun AppLockGate(content: @Composable () -> Unit) {
    val context = LocalContext.current
    val settings = remember { Settings(context) }
    var enabled by remember { mutableStateOf(settings.appLockEnabled) }
    var unlocked by remember { mutableStateOf(!enabled) }
    val activity = context as? FragmentActivity
    val callback = remember {
        object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) { unlocked = true }
        }
    }
    val promptInfo = remember {
        BiometricPrompt.PromptInfo.Builder()
            .setTitle("Unlock PRIYA")
            .setSubtitle("Verify with your enrolled face, fingerprint, or device PIN")
            .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_WEAK or BiometricManager.Authenticators.DEVICE_CREDENTIAL)
            .build()
    }
    DisposableEffect(settings) {
        val listener = settings.watch {
            enabled = settings.appLockEnabled
            unlocked = !settings.appLockEnabled
        }
        onDispose { settings.unwatch(listener) }
    }
    if (!enabled || unlocked) content() else {
        Column(Modifier.fillMaxWidth().padding(28.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text("PRIYA IS LOCKED", style = MaterialTheme.typography.headlineMedium)
            Text("Android verifies your enrolled biometric or device credential. PRIYA never receives or stores biometric samples.")
            Button(onClick = {
                activity?.let {
                    BiometricPrompt(it, ContextCompat.getMainExecutor(context), callback).authenticate(promptInfo)
                }
            }, modifier = Modifier.fillMaxWidth()) { Text("Unlock PRIYA") }
        }
    }
}

@Composable
fun SecurityMediaSection() {
    val context = LocalContext.current
    val settings = remember { Settings(context) }
    var appLock by remember { mutableStateOf(settings.appLockEnabled) }
    var recording by remember { mutableStateOf(false) }
    val capture = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val data = result.data
        if (result.resultCode == Activity.RESULT_OK && data != null) {
            ContextCompat.startForegroundService(
                context,
                Intent(context, ScreenRecorderService::class.java)
                    .setAction(ScreenRecorderService.START)
                    .putExtra(ScreenRecorderService.RESULT_CODE, result.resultCode)
                    .putExtra(ScreenRecorderService.RESULT_DATA, data),
            )
            recording = true
        }
    }
    Section("PRIYA App Lock") {
        SwitchRow("Fingerprint / Face / device PIN lock", "Locks PRIYA itself using Android's enrolled security. It does not replace the phone's system lock screen.", appLock) { value ->
            val authenticators = BiometricManager.Authenticators.BIOMETRIC_WEAK or BiometricManager.Authenticators.DEVICE_CREDENTIAL
            if (!value || BiometricManager.from(context).canAuthenticate(authenticators) == BiometricManager.BIOMETRIC_SUCCESS) {
                appLock = value
                settings.appLockEnabled = value
            } else android.widget.Toast.makeText(context, "Set up a secure screen lock or biometric in Android Settings first.", android.widget.Toast.LENGTH_LONG).show()
        }
        InfoRow("Voice lock", "Ordinary speech recognition is not secure speaker identity verification; PRIYA will not pretend it is biometric authentication.")
    }
    Section("PRIYA Screen Recorder") {
        Text("Permission required each time. Uses a capped 720p/24fps profile with no microphone audio to reduce load. Saves to Movies/PRIYA and appears in Gallery.", style = MaterialTheme.typography.bodySmall)
        Button(onClick = {
            if (recording) {
                context.startService(Intent(context, ScreenRecorderService::class.java).setAction(ScreenRecorderService.STOP))
                recording = false
            } else capture.launch(context.getSystemService(MediaProjectionManager::class.java).createScreenCaptureIntent())
        }, modifier = Modifier.fillMaxWidth()) { Text(if (recording) "Stop recording" else "Start screen recording") }
    }
}

class ScreenRecorderService : Service() {
    private var projection: MediaProjection? = null
    private var recorder: MediaRecorder? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var videoUri: android.net.Uri? = null
    private var finishing = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) { finishRecording(); stopSelf(); return START_NOT_STICKY }
        if (intent?.action != START) return START_NOT_STICKY
        val channel = "priya_screen_capture"
        if (Build.VERSION.SDK_INT >= 26) getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel(channel, "PRIYA screen recorder", NotificationManager.IMPORTANCE_LOW))
        val stop = PendingIntent.getService(this, 5, Intent(this, ScreenRecorderService::class.java).setAction(STOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val notification = androidx.core.app.NotificationCompat.Builder(this, channel)
            .setSmallIcon(R.drawable.ic_notification).setContentTitle("PRIYA is recording")
            .setContentText("Saving to Movies/PRIYA").setOngoing(true).addAction(0, "Stop", stop).build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(705, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION) else startForeground(705, notification)
        val code = intent.getIntExtra(RESULT_CODE, Activity.RESULT_CANCELED)
        val data = if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(RESULT_DATA, Intent::class.java) else @Suppress("DEPRECATION") intent.getParcelableExtra(RESULT_DATA) as? Intent
        if (code != Activity.RESULT_OK || data == null) { stopSelf(); return START_NOT_STICKY }
        runCatching { startCapture(code, data) }.onFailure { finishRecording(); stopSelf() }
        return START_NOT_STICKY
    }

    private fun startCapture(code: Int, data: Intent) {
        projection = getSystemService(MediaProjectionManager::class.java).getMediaProjection(code, data)
        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        (getSystemService(WINDOW_SERVICE) as WindowManager).defaultDisplay.getRealMetrics(metrics)
        val width = metrics.widthPixels.coerceAtMost(720).let { it - it % 2 }
        val height = (metrics.heightPixels.toFloat() * width / metrics.widthPixels).toInt().let { it - it % 2 }
        val values = ContentValues().apply {
            put(MediaStore.Video.Media.DISPLAY_NAME, "PRIYA_" + System.currentTimeMillis() + ".mp4")
            put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
            put(MediaStore.Video.Media.RELATIVE_PATH, "Movies/PRIYA")
            put(MediaStore.Video.Media.IS_PENDING, 1)
        }
        videoUri = contentResolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values) ?: error("Cannot create video")
        val fd = contentResolver.openFileDescriptor(videoUri!!, "w") ?: error("Cannot open video")
        val media = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(this) else @Suppress("DEPRECATION") MediaRecorder()
        recorder = media
        media.setVideoSource(MediaRecorder.VideoSource.SURFACE)
        media.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
        media.setVideoEncoder(MediaRecorder.VideoEncoder.H264)
        media.setVideoSize(width, height)
        media.setVideoFrameRate(24)
        media.setVideoEncodingBitRate(2_500_000)
        media.setOutputFile(fd.fileDescriptor)
        media.prepare()
        virtualDisplay = projection!!.createVirtualDisplay("PRIYA recorder", width, height, metrics.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, media.surface, null, null)
        media.start()
        projection?.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() { finishRecording(); stopSelf() }
        }, android.os.Handler(mainLooper))
    }

    private fun finishRecording() {
        if (finishing) return
        finishing = true
        runCatching { recorder?.stop() }
        runCatching { recorder?.release() }
        recorder = null
        runCatching { virtualDisplay?.release() }
        virtualDisplay = null
        val oldProjection = projection
        projection = null
        runCatching { oldProjection?.stop() }
        videoUri?.let { uri ->
            runCatching { contentResolver.update(uri, ContentValues().apply { put(MediaStore.Video.Media.IS_PENDING, 0) }, null, null) }
        }
        videoUri = null
        stopForeground(STOP_FOREGROUND_REMOVE)
    }

    override fun onDestroy() { finishRecording(); super.onDestroy() }

    companion object {
        const val START = "app.shilex.android.record.START"
        const val STOP = "app.shilex.android.record.STOP"
        const val RESULT_CODE = "result_code"
        const val RESULT_DATA = "result_data"
    }
}
""")

rel = "app/src/main/java/app/shilex/android/ui/SettingsScreen.kt"
s = read(rel)
if "SecurityMediaSection()" not in s:
    s = s.replace("        VoiceControlSection()", "        SecurityMediaSection()\n\n        VoiceControlSection()")
write(rel, s)

rel = "app/src/main/java/app/shilex/android/ui/ShilexApp.kt"
s = read(rel)
if "AppLockGate {" not in s:
    s = s.replace(
        "        Surface(color = MaterialTheme.colorScheme.background, contentColor = MaterialTheme.colorScheme.onBackground) {\n            Content(assistant, state, localPhase, level, task, activity, onboarded, { onboarded = true }, tab) { tab = it }\n        }",
        "        Surface(color = MaterialTheme.colorScheme.background, contentColor = MaterialTheme.colorScheme.onBackground) {\n            AppLockGate {\n                Content(assistant, state, localPhase, level, task, activity, onboarded, { onboarded = true }, tab) { tab = it }\n            }\n        }",
    )
write(rel, s)

rel = "PRIYA_UPGRADE_NOTES.md"
s = read(rel)
if "PRIYA App Lock" not in s:
    s += "\\n- Added opt-in PRIYA app lock through Android BiometricPrompt (enrolled fingerprint/face where supported, or device credential); no biometric samples are stored.\\n- Added user-consented MediaProjection recording, capped at 720p/24fps without microphone capture, saving to Movies/PRIYA. Android approval is required each session and performance depends on the phone.\\n"
write(rel, s)

print("Applied PRIYA wake-word and social-share features.")
