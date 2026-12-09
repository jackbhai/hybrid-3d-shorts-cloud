# Viral 4-Beat + Outro Storytelling Formula

Use this storytelling structure to keep viewers watching past the 3-second hook and through the final payoff into the Subscribe outro.

## 1. Timing & Rhythm Targets (`30 fps`)

| Segment | Target Duration | Frame Role | Purpose |
| :--- | :---: | :--- | :--- |
| **Beat 1: Real Hook** | `4.5s – 7.0s` | `frames 1 .. c2-1` | Photorealistic hand holding real object + curiosity question + cyan X-ray wipe right before `c2` |
| **Beat 2: Trigger / Entry** | `5.0s – 8.0s` | `frames c2 .. c3-1` | Instant cut to 3D cutaway showing first mechanical action (`press, insert, turn`) |
| **Beat 3: Macro Mechanism** | `5.5s – 8.5s` | `frames c3 .. c4-1` | Tight close-up revealing exact hidden physics (`quartz click, pin shear line, ratchet cam, pressure equalize`) |
| **Beat 4: Dramatic Payoff** | `4.0s – 7.0s` | `frames c4 .. main_frames` | Smooth hero pullback showing complete effect (`800V arc + flame`, `unlock slide`, `0.5 cm proof`) |
| **Beat 5: 3D Outro + CTA** | `3.53s` (fixed default) | `106 frames` (`mux` concat) | Same Blueprint stage + cursor click + bell ding + crisp `<= 2.5s` CTA line |
| **Total Runtime** | **`23s – 31s`** | `~700 – 930 frames` | Optimal YouTube Shorts retention & replay loop window |

## 2. Script Writing Rules

1. **Hook With Contrast, Not Definitions:**
   - Weak: *"Today we will learn how a piezoelectric lighter generates sparks."*
   - Strong: *"No battery. No flint. So how does one click create an 800-volt flame?"*
   - Hindi/Hinglish Strong: *"Is lighter ke andar na battery hai, na patthar... phir ek click mein aag kaise nikalti hai?"*
2. **One Physical Cause per Beat:** Each beat in `beats[0..3]` describes only what is visibly moving on screen during that exact camera angle so voiceover and animation stay 100% locked.
3. **Micro-Pauses Between Beats:** `synthesize_voice.py` inserts `0.04s` (`--pause-sec 0.04`) between beats and accelerates speech (`--atempo 1.18`) for high-energy Shorts pacing without sounding robotic.
4. **Pronunciation-Safe Spelling:**
   - Write spoken units out in text (`"800 volt"`, `"20 rupees"`, `"0.5 centimeter"`) rather than symbols (`800V`, `₹20`, `0.5cm`) so TTS pronounces numbers reliably in both English (`en`) and Hindi (`hi`).
5. **Short CTA Line (`cta_line`):**
   - Keep Beat 5 CTA to `4–7 words` (`~2.0–2.5s` spoken) so it finishes cleanly inside the `3.53s` outro:
   - English: *"Follow the lab for more secrets."* / *"Subscribe for the next teardown!"*
   - Hindi/Hinglish: *"Aisi hi 3D science ke liye subscribe karein!"*

## 3. Photo Hook Rules (`Beat 1`)

- Generate or supply a **photorealistic `9:16` vertical image (`1080×1920`)** showing a real person naturally holding the exact object in sharp foreground focus against a slightly blurred everyday background (kitchen, workshop, desk, sunlit window).
- Verify clean hand anatomy (`5 fingers`, natural grip) and **zero overlaid text, captions, logos, or watermarks**.
- Keep the object near screen center `(Z ≈ -0.1..+0.4)` so the glowing cyan `XRayScannerBar` sweeps cleanly across it during the last `~22 frames` of Beat 1 before cutting to the 3D cutaway.

## 4. Packaging Checklist (`<name>_upload.md`)

Always generate a companion upload guide alongside the final `.mp4`:
- **Title (`<= 65 chars`):** Front-load curiosity gap + 2–3 high-signal hashtags (`#Shorts #Engineering #HowItWorks`).
- **Description (`3–4 short lines`):** Summarize the mechanical secret revealed in Beat 3, add 5–6 niche hashtags (`#3DAnimation #Science #Mechanics #Shorts`), and invite viewers to suggest the next teardown.
- **Pinned Comment Question:** Ask a binary/curiosity prompt (*"Did you expect 800 volts inside a pocket lighter? Which everyday gadget should we open next?"*).
