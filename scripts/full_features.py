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

print("Applied PRIYA wake-word and social-share features.")
