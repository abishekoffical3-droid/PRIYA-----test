# PRIYA Android 10/10 Product & Engineering Blueprint

## Product goal
PRIYA is an Android-first, voice-led personal assistant that understands the current screen, explains what it sees, guides the user step by step, and performs permitted actions across installed apps. It must be useful on a real Android phone, not merely in a demo. Windows support is explicitly out of scope for this phase.

The target is a 10/10 product quality bar, not a claim that every Android operation can be automated. Every capability must be implemented, tested on a physical device, and documented before being marked complete.

## Product principles
- The assistant's visible identity is PRIYA. Do not expose the underlying model/provider name in UI, spoken responses, logs shown to users, onboarding, or settings. Store the provider credential under the neutral name BRAIN_API_KEY.
- A cloud reasoning provider is the primary brain behind a provider-neutral BrainClient interface. Never hardcode credentials in the APK; use secure backend mediation or Android Keystore-protected user configuration.
- A local brain complements the cloud brain: offline command intents, local retrieval, user-approved memory, cached skills, and compact on-device models where device capability permits.
- Screen understanding is explicit, transparent, and controllable. Never silently capture or transmit the screen.
- Confirm sensitive or irreversible actions. Never bypass Android security controls, other apps' privacy protections, lock screens, or permission prompts.
- Voice interaction should feel warm, emotionally perceptive, calm, lightly playful, and use a slightly husky/cool voice where a supported TTS voice is available. Do not imitate a real person.

## Android-only capability architecture
1. Voice & conversation
   - Push-to-talk and a foreground, user-enabled listening mode.
   - Speech recognition, interruption handling, TTS, language selection, and clear listening/mic state.
   - Natural Nepali, Romanized Nepali, and English command understanding.
   - A short, helpful spoken confirmation before sensitive actions.

2. Screen understanding and live guidance
   - AccessibilityService reads accessible UI node text, labels, roles, bounds, and enabled/clickable/scrollable state from the foreground app, only after the user enables the service.
   - Guided mode explains what is on screen, identifies controls, and offers "tap", "scroll", "open", "back", and "type" actions.
   - Accessibility actions use node IDs/bounds and verify the resulting UI state after each action.
   - Optional screenshot/OCR mode uses MediaProjection only after Android's explicit per-session consent; display a persistent indicator and never upload frames by default.
   - Do not claim every app is readable: secure windows, custom canvases, DRM, and apps that block accessibility may expose little or no content.

3. Action and automation engine
   - Typed, allow-listed tools with preconditions, permissions, action risk, timeout, and post-action verification.
   - App launch and navigation through package manager and Android intents.
   - UI automation through AccessibilityService, with safe retries and clear recovery when a target cannot be found.
   - Calls: use supported Telecom/Intent flows and CALL_PHONE permission where legally and technically available; confirm recipient before placing a call.
   - Messaging: prefer notification inline-reply (RemoteInput) when the target app exposes it; otherwise guide the user to the conversation and draft text. Automatic sending is permitted only when the app/API and Android permissions support it and the user has configured that behavior. Confirm new recipients and sensitive content.
   - Alarms/timers: use AlarmClock intents or supported APIs; request exact-alarm access only when needed and explain the system setting.
   - Wi-Fi, Bluetooth, airplane mode and other protected settings: use public Settings panels/intents and user-mediated system UI where direct toggling is restricted. Never use root, hidden APIs, or accessibility to evade security restrictions.
   - Contacts: resolve ambiguous names and confirm the selected contact before calling or messaging.
   - File, notification, calendar, and app actions must be permission-scoped and auditable.

4. Local intelligence and memory
   - Local command router for common offline tasks.
   - Encrypted, user-controlled memory with inspect/edit/delete controls.
   - Retrieval over user-approved notes, files, help content, and tutorials.
   - Skills are versioned, permission-scoped, testable modules; learning adds reviewed memory/skills, not arbitrary self-modifying code.
   - Optional quantized on-device model selected by device RAM/storage/thermal capability; degrade gracefully on low-end phones.
   - Sync only user-approved memory through the authenticated backend.

5. Voice-driven website builder
   - Conversation collects purpose, audience, pages, style, content, language, domain, and desired integrations.
   - Build a preview first; user approves before publishing, purchasing a domain, or connecting payments.
   - Use backend build workers and connected development/deployment services; never compile a full production website on the phone itself.
   - Provide preview URL, change requests, deployment status, and rollback history.

6. Reliability, privacy, and security
   - Runtime permission onboarding with plain-language reasons and a permission health screen.
   - No secrets in source control, APK assets, analytics, or logs.
   - Supabase RLS for user-owned data; no service-role key in mobile code.
   - Minimize screen content retention; redact message text and personal data from analytics.
   - Accessibility and screen capture can be paused instantly and show clear status.
   - Per-tool audit trail, confirmation policy, rate limits, cancellation, and undo where possible.

## Delivery milestones
### M0 — Source audit and baseline
- Inspect the exact source ZIP, Gradle modules, manifests, services, API integration, auth, tests, and existing feature behavior.
- Record baseline build/test status and install the baseline APK on a physical Android device.
- Fix existing blockers before adding major functionality.

### M1 — Foundation and safety
- Define BrainClient/provider adapter, BRAIN_API_KEY secret flow, local command router, tool registry, risk tiers, and permission health UI.
- Add tests for permission denial, cancellation, network loss, and invalid tool arguments.

### M2 — Screen reader and guide
- Implement AccessibilityService with explicit onboarding and persistent enabled status.
- Build screen summary, control discovery, tap/scroll/back/type actions, and post-action verification.
- Add optional consent-based MediaProjection/OCR fallback.
- Validate with Settings, launcher, dialer, messaging apps, browser, and apps that expose limited accessibility nodes.

### M3 — Core phone actions
- Add app launch, contacts lookup, calls, notification replies, alarm/timer, and supported system settings panels.
- Create an app compatibility matrix; do not promise universal auto-reply or protected settings toggles.
- Add recipient/content confirmation and action history.

### M4 — Local learning
- Add encrypted memory, user-approved knowledge import, retrieval, skill library, offline commands, and optional local model runtime.
- Test offline behavior and resource use on low-end Android hardware.

### M5 — Website builder
- Add guided voice intake, generation workflow, preview, approval, deployment, and rollback.
- Keep provider credentials server-side and ask approval before publish/billing actions.

### M6 — Release quality
- Automated unit/instrumentation tests, lint, dependency/security scan, signed release build, crash monitoring, battery/performance checks, accessibility testing, and physical-device acceptance.
- Publish a release only after all critical acceptance tests pass.

## Definition of done
A feature is complete only when:
- It builds in CI and has automated tests.
- Its permission and failure states are handled.
- It is tested on a physical Android device and a named Android version.
- The UI and spoken assistant never misrepresent an action as successful before verification.
- It respects Android platform restrictions and user consent.
- The README and in-app capability list describe the actual supported behavior.

## Physical-device acceptance checklist
- Read and explain an ordinary accessible screen.
- Find a named visible control and explain its location.
- Tap and scroll, then verify the new screen state.
- Launch an installed app by voice.
- Draft and, where supported, send a notification inline reply after the configured confirmation policy.
- Resolve contact ambiguity and confirm before a call.
- Create an alarm through the supported system flow.
- Open protected Wi-Fi/Bluetooth/airplane settings panels without claiming unsupported direct control.
- Continue with local commands when offline.
- Pause screen access/listening immediately and verify indicators.
- Build a website preview from a voice conversation and require approval before publishing.

## Explicit non-goals for this Android phase
- Windows desktop control.
- Root access, hidden APIs, permission bypasses, covert screen recording, or silent surveillance.
- Guaranteed control of every third-party app or protected Android setting.
- Unattended sending of arbitrary messages to every messaging app.


## M7 — PRIYA TouchLink (two-phone proximity sharing)

Goal: when PRIYA is open on two nearby Android phones, show a polished, synchronized pairing animation and let both users explicitly approve a share.

- Discovery/transport: evaluate Google Nearby Connections first (BLE/Wi-Fi aware transport where supported); use NFC only as an optional tap/intent signal, not as the sole cross-device transport.
- UX: both phones show an animated pulse/ring, particles and connection beam; haptic feedback is optional and user-controlled. Show peer identity and requested content before transfer.
- Consent: no automatic transfer. Both sides approve the session and each item; show progress, cancel, and completion states. Never expose contacts/files without explicit selection.
- Reliability: foreground-only first release, runtime permissions, Bluetooth/Wi-Fi state handling, timeout/retry, duplicate-peer handling, and graceful fallback to QR/manual pairing.
- Acceptance: test on at least two physical Android devices from different vendors/API levels; verify discovery, secure connection, decline/cancel, interrupted transfer, retry, and no transfer without dual consent.
- NFC limitation: physical back-to-back contact is not a reliable universal trigger on all Android devices. Do not claim it works on every phone; use supported proximity discovery and provide an explicit on-screen fallback.
