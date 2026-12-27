#!/usr/bin/env python3
"""Apply the PRIYA 1.0.0.1 ad-free upgrade to the Android source ZIP."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]).resolve()
projects = list(root.rglob("app/build.gradle.kts"))
if len(projects) != 1:
    raise SystemExit(f"Expected one Android app/build.gradle.kts, found {len(projects)}")
app = projects[0].parent
project = app.parent

def read(path):
    return path.read_text(encoding="utf-8")

def write(path, value):
    path.write_text(value, encoding="utf-8")

# Version and ad configuration.
p = app / "build.gradle.kts"
s = read(p)
# Version 1.0.0.2: monotonic version code and visible version label.
s, vc = re.subn(r'versionCode\\s*=\\s*\\d+', 'versionCode = 10002', s, count=1)
s, vn = re.subn(r'versionName\\s*=\\s*"[^"]+"', 'versionName = "1.0.0.2"', s, count=1)
if vc != 1 or vn != 1:
    raise SystemExit("Could not safely update Android version fields")
s, n = re.subn(
    r'\n    // Two distributions of the same app.*?    flavorDimensions \+= "store"',
    '\n    // Ad-free distributions; preserve the existing store variants.\n    flavorDimensions += "store"',
    s, flags=re.S,
)
if n != 1:
    raise SystemExit("Could not safely locate the AdMob Gradle configuration")
s = s.replace('buildConfigField("boolean", "ADS", "true")',
              'buildConfigField("boolean", "ADS", "false")')
s = re.sub(r'\n    // Ads and Google.*?\n    implementation\(libs\.ump\)\n', '\n', s, flags=re.S)
write(p, s)

# Remove all ad display/consent activity hooks.
p = project / "app/src/main/java/app/shilex/android/MainActivity.kt"
s = read(p)
for line in (
    "import androidx.lifecycle.Lifecycle\n",
    "import androidx.lifecycle.repeatOnLifecycle\n",
    "import kotlinx.coroutines.delay\n",
    "import kotlinx.coroutines.flow.combine\n",
    "import kotlinx.coroutines.flow.distinctUntilChanged\n",
):
    s = s.replace(line, "")
s = s.replace("        runCatching { app.shilex.android.store.Store.updateConsent(this) }\n        watchForBreaks()\n", "")
marker = "    /**\n     * A conversation or command"
if marker in s:
    start = s.index(marker)
    end = s.index("    override fun onNewIntent", start)
    s = s[:start] + s[end:]
write(p, s)

# Remove the ad-free purchase entry from Settings.
p = project / "app/src/main/java/app/shilex/android/ui/SettingsScreen.kt"
s = read(p).replace("        PassSection(assistant)\n\n", "")
write(p, s)

# Remove AdMob manifest metadata and ad-specific manifest permissions.
p = project / "app/src/main/AndroidManifest.xml"
s = read(p).replace(' xmlns:tools="http://schemas.android.com/tools"', "")
s = re.sub(
    r'\n    <!-- Ads don.t use a Topics interest profile or attribution reporting\. -->.*?ACCESS_ADSERVICES_ATTRIBUTION" tools:node="remove" />\n',
    "\n", s, flags=re.S,
)
s = re.sub(
    r'\n        <!-- AdMob, both builds.*?android:value="true" />\n',
    "\n", s, flags=re.S,
)
write(p, s)

# Keep the Store wrappers source-compatible, but guarantee they do no ad work.
p = project / "app/src/main/java/app/shilex/android/store/Ads.kt"
write(p, """package app.shilex.android.store

import android.app.Activity
import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier

/** Ad-free compatibility surface. These methods intentionally perform no network or UI work. */
object Ads {
    fun updateConsent(activity: Activity) = Unit
    fun privacyOptionsRequired(context: Context): Boolean = false
    fun showPrivacyOptions(activity: Activity) = Unit

    @Composable
    fun Banner(quiet: Boolean, adFree: Boolean, modifier: Modifier = Modifier) = Unit

    fun naturalBreak(activity: Activity, handsFree: Boolean, adFree: Boolean) = Unit
}
""")

# Apply PRIYA identity and a distinctive red premium visual system.
p = project / "app/src/main/java/app/shilex/android/wake/WakePhrase.kt"
if p.exists():
    t = read(p).replace('const val PHRASE = "Hey Jarvis"', 'const val PHRASE = "Hey Priya"')
    t = t.replace('How people address JARVIS.', 'How people address PRIYA.')
    t = t.replace('The assistant\'s name as people say it before a command ("hey jarvis, go back"). There is no\n * wake word any more:', 'The assistant name recognised in an utterance. Always-on wake listening is not enabled:')
    write(p, t)

p = project / "app/src/main/java/app/shilex/android/ui/Theme.kt"
t = read(p)
t = t.replace('Color(0xFF4CD3EE)', 'Color(0xFFFF4057)').replace('Color(0xFF00222B)', 'Color(0xFFFFFFFF)')
t = t.replace('Color(0xFF0D3440)', 'Color(0xFF42121B)').replace('Color(0xFFB8EEFA)', 'Color(0xFFFFD9DE)')
t = t.replace('Color(0xFF00708A)', 'Color(0xFFD51F3B)').replace('Color(0xFFD4F3FA)', 'Color(0xFFFFE1E6)')
t = t.replace('Color(0xFF00313D)', 'Color(0xFF5A0718)')
write(p, t)

p = project / "app/src/main/java/app/shilex/android/ui/Orb.kt"
t = read(p)
t = t.replace('Color(0xFF8B7CF6)', 'Color(0xFFFF6B7D)').replace('Color(0xFF4F7BFF)', 'Color(0xFFFF2448)')
t = t.replace('Color(0xFFE879C6)', 'Color(0xFFFFA0A9)').replace('Color(0xFF243B8F)', 'Color(0xFF7A1025)')
write(p, t)

# Keep the UPI support-link test aligned with the current PRIYA branding.
p = project / "app/src/test/java/app/shilex/android/ui/SupportTest.kt"
if p.exists():
    test_source = read(p).replace("Support%20JARVIS", "Support%20PRIYA")
    write(p, test_source)

# Document the scope of this checkpoint honestly.
p = project / "PRIYA_UPGRADE_NOTES.md"
s = read(p)
if "## PRIYA 1.0.0.2 upgrade branch" not in s:
    s += """

## PRIYA 1.0.0.2 upgrade branch

- Version name set to `1.0.0.2` (versionCode `10002`).
- Removed AdMob runtime calls, ad consent initialization, ad metadata, ad display hooks, and the ad-free-pass settings entry.
- Kept the existing assistant, Gemini voice, accessibility, notification, memory, and safety-gate modules intact.
- This is an incremental upgrade checkpoint; it does not claim always-on background wake-word listening, unattended message sending, automatic social posting, TouchLink proximity pairing, or live-game coaching are implemented. Android permission and user-confirmation gates remain in place.
"""
write(p, s)

p = project / "README.md"
s = read(p)
if "## PRIYA 1.0.0.1 upgrade" not in s:
    s = s.replace("## PRIYA identity update",
        "## PRIYA 1.0.0.1 upgrade\n\nThis build disables advertising and removes the ad display and consent flow. The Orbit visual palette is updated to PRIYA red and the recognised spoken name is PRIYA. Existing phone-assistant safety confirmations remain enabled.\n\n## PRIYA identity update")
write(p, s)

print(f"Applied PRIYA 1.0.0.1 ad-free upgrade to {project}")
