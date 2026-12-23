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
s = s.replace('versionCode = 5', 'versionCode = 10001')
s = s.replace('versionName = "0.3.0"', 'versionName = "1.0.0.1"')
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

# Keep the UPI support-link test aligned with the current PRIYA branding.
p = project / "app/src/test/java/app/shilex/android/ui/SupportTest.kt"
if p.exists():
    test_source = read(p).replace("Support%20JARVIS", "Support%20PRIYA")
    write(p, test_source)

# Document the scope of this checkpoint honestly.
p = project / "PRIYA_UPGRADE_NOTES.md"
s = read(p)
if "## PRIYA 1.0.0.1 upgrade branch" not in s:
    s += """

## PRIYA 1.0.0.1 upgrade branch

- Version name set to `1.0.0.1` (versionCode `10001`).
- Removed AdMob runtime calls, ad consent initialization, ad metadata, ad display hooks, and the ad-free-pass settings entry.
- Kept the existing assistant, Gemini voice, accessibility, notification, memory, and safety-gate modules intact.
- This is an incremental upgrade checkpoint; it does not claim the planned redesigned UI, unrestricted background wake word, automatic message sending, social posting, or live-game coaching are implemented.
"""
write(p, s)

p = project / "README.md"
s = read(p)
if "## PRIYA 1.0.0.1 upgrade" not in s:
    s = s.replace("## PRIYA identity update",
        "## PRIYA 1.0.0.1 upgrade\n\nThis build disables advertising and removes the ad display and consent flow. Existing phone-assistant safety confirmations remain enabled.\n\n## PRIYA identity update")
write(p, s)

print(f"Applied PRIYA 1.0.0.1 ad-free upgrade to {project}")
