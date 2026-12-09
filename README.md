# Hybrid 3D Explainer Shorts — Cloud Renderer ☁️🎬

Ye repo [pandeymynk/hybrid-3d-explainer-shorts](https://github.com/pandeymynk/hybrid-3d-explainer-shorts) skill ko **100% GitHub Actions par** chalaata hai.
Blender rendering, TTS, sab kuch GitHub ke cloud runner par hota hai — **phone ki RAM bilkul use nahi hoti.** Phone se sirf "Run workflow" dabana hai aur bani hui video download karni hai.

Har Short: vertical `1080×1920`, `30 fps` — pehle real photo hook (Beat 1), phir Blender 3D cutaway animation jo awaaz ke beats se frame-by-frame sync hoti hai (Beats 2–4), aur aakhir me animated 3D Subscribe outro.

## Sirf idea bhejo, video milegi

Tumhe kuch setup nahi karna. Flow bas itna hai:

1. **Tum chat me sirf idea bhejte ho** — jaise "ceiling fan regulator kaise kaam karta hai".
2. Muse us idea se naya project scaffold kar deta hai (`scripts/new_project.py` se `shorts/<slug>/` — config, beats, scene) aur `shorts/QUEUE.md` me row add ho jaati hai.
3. **Push hote hi GitHub Actions** cloud me poori video render kar deta hai.
4. Run ke **Artifacts** se ready `.mp4` mil jaati hai — phone se seedha download.

## Cloud flow (sab automatic)

```
Job 1: prep (1 runner)
   config.json (beats)
   ├─► generate_edge_tts.py ─► base_voice.wav (48kHz mono) + edge_beats.json (EXACT cuts)
   ├─► synthesize_voice.py --base-wav ─► voice_with_outro.wav + <name>_beats.json (main_frames)
   ├─► Blender scene.py ─► 5 previews (samples 8, sirf framing check)
   ├─► scene.py --export-blend ─► scene.blend (poora scene EK baar, ready-to-render)
   └─► main_frames ko 13 frame-range chunks me auto-split (matrix)

Job 2: render-chunk (13 runners, EK SAATH parallel)
   └─► har runner scene.blend ko seedha Blender CLI se render karta hai
       (blender -b scene.blend -s/-e <apna range> -a) — scene dobara build NAHI hota
       aur chunk ko bhi 2 hisso me baant kar 2 Blender processes ek saath chalata hai

Job 2b: outro (1 runner, chunks ke SAATH parallel)
   └─► render_subscribe_outro.py ─► outro frames (106) — finish ka intezaar khatm

Job 3: finish (1 runner)
   ├─► saare chunks + outro merge + har frame (1..main_frames) verify
   ├─► mux_short.sh ─► <name>_final.mp4  (1080x1920, 30fps, yuv420p)
   └─► ffmpeg hqdn3d + minterpolate ─► <name>_final_60fps.mp4  (60fps, FINAL deliverable)
                              │
                              └─► Actions Artifact (14 din tak download ready)
```

**v3 — 13 parallel runners:** main render ab ek runner par nahi, **13 runners par ek saath** hota hai — har runner kul frames ka 1/13 hissa banata hai, isliye render time lagbhag **13 guna kam** (÷13). Chunks `main_frames` se khud-ba-khud bante hain, kuch set nahi karna. GitHub Free plan par **20 jobs ek saath** chal sakte hain — 13 us limit ke andar hai, aur public repo me standard runners **free** hain.

## v4 — Speed + Quality (13 runners × 2 processes, 60fps, samples 100)

- **Samples default ab 100** (ultra-high) — scene, previews aur outro, teeno par same input se 100 samples lagte hain; final 60fps encode bhi `preset slow, crf 16` par hota hai. Imaandaar baat: EEVEE me **~64 ke upar samples ka visual fark bahut halka** hota hai — 100 ek quality-max chunav hai. Time samples ke hisaab se badhta hai, par **26 parallel streams** use sambhal lete hain.
- **13 runners** (pehle 12 the) — chunk matrix ab 13 hisso me bant-ta hai.
- **Har runner par 2 Blender processes ek saath:** ubuntu runner ke 4 vCPU ek Blender process pura use nahi kar pata, isliye har runner apna chunk aadha-aadha karke **2 processes parallel** chalata hai. Kul milakar **13 × 2 = 26 render streams** ek saath. Hisab: 959 frames ka chunk ~74 frames ka hota hai, 2 streams par ~37 frames per process — wall-clock aur ghata.
- **PNG fast-save:** frames PNG (lossless) hi bante hain, lekin compression `15` (low) set hai — CPU par frame save karna tez ho jata hai, quality par zero fark.
- **Outro parallel job:** subscribe outro ab finish ke waqt nahi banta — ek alag job chunks ke **saath-saath** render karke artifact ready rakh deta hai, finish bas download karke mux karta hai.
- **60fps deliverable:** render hamesha **30fps** par hota hai (skill ki spec yahi hai). Final step me ffmpeg ka `minterpolate` har frame ke beech motion-interpolated frame bana kar **60fps** version deta hai — playback bilkul smooth, aur Blender ka ek minute bhi extra nahi lagta. Sachi baat: ye beech wale frames **interpolated (ffmpeg ke andaze se bane)** hain, asli rendered 60fps nahi — lekin dekhne me fark karna mushkil hai. Workflow chalate waqt `fps_boost` ko `false` kar do to sirf 30fps file hi deliverable rahegi.

## v5 — Max Speed (blend cache, denoise, zero-compress artifacts)

- **Pre-built `scene.blend` (sabse badi bachat):** pehle har chunk runner pehle poora scene Python se build karta tha (~1–2 min per runner, ×13). Ab prep job scene **ek baar** bana kar `scene.blend` export kar deta hai, aur har runner use seedha Blender CLI (`-s/-e` frame range) se render karta hai — chunk ka startup time lagbhag khatm.
- **Samples 100 → 48 + OIDN denoise:** compositor me ab **Denoise node** (Normal + Diffuse passes ke saath) Glare se pehle lagta hai, aur finish me halka `hqdn3d` temporal denoise bhi hai. Isliye workflow ka samples default ab **48** hai — dikhaai safaai ~100 samples ke barabar, render time **aadhe se kam**. Max quality chahiye to workflow chalate waqt samples input me **100** chun sakte ho, option waisa ka waisa hai.
- **Per-beat samples kyun nahi:** EEVEE me `taa_render_samples` poore scene ke liye ek hi value hoti hai — har beat ke alag samples ke liye alag-alag passes lagte, jo ulta dheema padta. Isliye `--adaptive-samples` ka matlab yaha hai: ek hi pass + denoise se quality sambhalna.
- **Artifact uploads `compression-level: 0`:** PNG frames pehle se compressed hote hain — unhe zip karne me har upload par CPU minute barbaad ho rahe the. Ab artifacts store-only jate hain, upload/download dono tez.
- **Previews samples 8 par:** preview sirf framing/clipping check ke liye hai — full samples par preview banana bekaar ka time tha.
- **FPS waisa ka waisa:** render **30fps** hi hai aur final deliverable interpolation se **60fps** — **24fps NAHI**, user ne saaf mana kiya tha.

## v7 — Visual Bug Fixes + CPU Timeout Fixes (latest)

Pehle cloud runs ke previews me dikhe asli bugs, sab fix:

- **Hook plane ulta pada tha:** `primitive_plane_add` XY plane me leta hai (camera ko sirf patli edge dikhti thi). Ab `HookPlane` 90° khada hai, camera (-Y) ki taraf munh, centre `cam_target` par — photoreal hook (nayi asli photo, 1080×1920) poori screen par sahi-seedha dikhega, scanner bar uske saamne saaf sweep karega.
- **Floor hi deewar ban gaya tha:** `BlueprintFloor` par galti se 90° rotation tha — wo Y=0 par khadi deewar ban kar pen ka barrel aur nameplate dono chhupa rahi thi. Ab floor horizontal (Z=-1.85), asli deewar peeche (Y=2.2), aur `BrandNameplate` pen ke neeche (Z=-1.58) **DarkPlate** backing ke saath — PRANSHU FILMS saaf padhega.
- **Smooth shading + asli diwaar ki motai:** Barrel, GripCone, RefillTube, InkColumn, RefillTip, ClickButton, PlungerShaft, CamBody — sab smooth-shaded; cut barrel par SOLIDIFY 0.035, ab kagaz-patli shell nahi lagegi.
- **CPU timeout ka ilaaj:** motion blur OFF (smoothness 60fps interpolation se aati rahegi), shadows halke (1024, ray 1 / step 6), outro ka raytracing CI par OFF, samples default **12**.
- **Boli hui CTA:** config ki `cta_line` ab `cta_voice.wav` ban kar outro window me mix hoti hai — outro sirf SFX nahi, awaaz ke saath subscribe bolega.

**Do user-decision overrides (jaan-boojh kar badle gaye):** chunks 13 → **20** (GitHub Free ki 20-job concurrency limit ka pura fayda, har chunk ~55-60 frames), aur samples default 100/48 → **12** (llvmpipe CPU par 12 + AgX + smooth shading + compositor crisp hai aur ~3-5x tez; **100 ab bhi Run-workflow me manually chuna ja sakta hai**).

## Repo structure

```
├── SKILL.md / references/ / examples/     # original skill (pandeymynk) — as-is
├── scripts/
│   ├── generate_edge_tts.py               # NEW: Edge-TTS narration + exact beat cuts
│   ├── synthesize_voice.py                # original: outro SFX mix + beats metadata (--base-wav mode)
│   ├── render_subscribe_outro.py          # original: 3D subscribe outro renderer
│   ├── mux_short.sh                       # original: final MP4 mux
│   ├── check_env.sh                       # original env check (local use)
│   └── new_project.py                     # NEW: naya project scaffold karne ke liye
├── shorts/
│   ├── QUEUE.md                           # idea queue (pending / rendering / done)
│   └── sample_click_pen/                  # sample project
│       ├── config.json                    # topic, lang_code, 4 beats, cta_line, brand
│       ├── real_hook.png                  # 1080x1920 opening photo hook
│       └── scene.py                       # Blender cutaway scene (build_model() swap-able)
└── .github/workflows/render-short.yml     # cloud render pipeline
```

## Video kaise banegi — step by step

**Tumhe GitHub par kuch setup nahi karna** — repo push hote hi workflow ready hai. Bas video banane ke liye:

1. Phone browser me repo kholo → **Actions** tab → left side **"Render Short (Cloud Blender)"**.
2. **Run workflow** button → `project` me folder ka naam (default `sample_click_pen`), `samples` = `100` (ultra-high default; fast chahiye to `8`/`12`/`32`) → **Run workflow**.
3. Run chalna shuru — audio banna, Blender previews, main frames, outro, mux — sab cloud par. (Ya phir `shorts/**` me koi push ho to run apne aap bhi start ho jaata hai, sample project ke saath.)
4. Run khatm (green ✓) → run page ke neeche **Artifacts** section → **`short-sample_click_pen`** download karo.
5. Zip ke andar milegi: **final `.mp4`**, 5 preview PNGs, aur beats JSON files. Zip phone me extract karke video seedha gallery/YouTube app se use karo.

## Naya project kaise add karein

Sabse aasan — scaffold script:

```bash
python scripts/new_project.py --slug ceiling_fan \
  --topic "How a ceiling fan regulator controls speed" --lang hi \
  --beat "Beat 1..." --beat "Beat 2..." --beat "Beat 3..." --beat "Beat 4..." \
  --cta "Subscribe for more 3D science!"
```

Phir teen cheezein:

1. `shorts/ceiling_fan/scene.py` me `build_model()` apne object ke mechanism ke hisaab se badlo (sample ka pen model starting point hai).
2. `shorts/ceiling_fan/real_hook.png` ko **asli 1080×1920 photo** se replace karo (sample wali ek placeholder illustration hai — haath me pakda hua asli object best hook deta hai).
3. `shorts/QUEUE.md` me row add karo, commit + push — Actions baaki sab kar dega.

Manual tareeka bhi wahi hai: `shorts/sample_click_pen/` copy karo, `config.json` me topic/beats/brand badlo, scene aur hook photo badlo, push karo.

## Ultra Quality profile (v2)

Scene ab "ultra" profile par render hoti hai — Pixar ke paas-paas wali polish, lekin GitHub ke CPU runner ke budget ke andar:

- **100 TAA samples** default (workflow me 8/12/16/32/64/100 choose kar sakte ho; zyada samples = saaf image, zyada time)
- **Motion blur** (shutter 0.5) — movement soft aur filmic lagta hai, robotic nahi
- **Depth of Field** — Beats 3–4 (macro mechanism shots) me f/2.0 focus cam/spring par, background soft blur; Beats 1–2 deep focus
- **3-point lighting** — bada soft key light (soft shadows), cool blue rim light, warm fill
- **Clearcoat PBR materials** — metal parts par lacquer layer, plastics roughness ~0.35 + halki sheen, gradient world environment se behtar reflections
- **Compositor post FX** — Fog Glow bloom + halka color-balance lift (Blender 5.0 API ke saath guarded, fail ho to render bina FX ke bhi chalega)
- **Animation polish** — saari keyframes Bezier + AUTO_CLAMPED easing, spring ka overshoot-settle (asli click jaisa snap), aur pen par halka idle float taaki koi frame frozen na lage

**Jaankari ke liye — kya OFF hai aur kyun:** EEVEE **raytracing band** hai. GitHub runner par **GPU hota hi nahi** (xvfb/llvmpipe software rendering), wahan raytracing bahut slow aur crash-prone hai — quality samples, lighting, materials aur post FX se aati hai.

**Honest ceiling:** ye ek **stylized-premium** look hai. Pixar ka asal look Cycles ke path-traced rendering se aata hai jo CPU cloud par practical nahi hai — us level ke liye GPU render farm lagega. Is profile me jo mil raha hai wo CPU par milne wala sabse saaf, polished result hai.

## Zaroori notes

- **Public repo = free unlimited Actions minutes** (standard runners par). Isi liye repo public rakho; private repo me minutes limited hote hain.
- **Edge-TTS kyun?** Original skill awaaz ke liye `mlx-audio` (Chatterbox) use karti hai jo **sirf Apple Mac** par chalta hai — GitHub ke Linux runner par nahi. `generate_edge_tts.py` free `edge-tts` se har beat alag banata hai, exact duration measure karta hai, aur `edge_beats.json` me asli cuts deta hai.
- **Exact cuts kahan se aate hain?** `synthesize_voice.py` ka `--base-wav` mode cuts ko uniform split se andaza lagata hai — is liye `scene.py` animation ke liye **`edge_beats.json` ke exact cuts** use karta hai, aur `synthesize_voice.py` se sirf `main_frames` + outro SFX mix liya jaata hai. Outro ke dauraan CTA line awaaz me nahi aati (sirf SFX aata hai) — ye `--base-wav` mode ki limit hai.
- **Blender pinned hai: 5.0.1** (official tarball, workflow me cache hota hai taaki har run me dobara download na ho). Scene me raytracing off hai (upar Ultra Quality section dekho) aur samples default 100 hain.
- **Compatibility note (outro script):** `scripts/render_subscribe_outro.py` original skill ka hai, bina badle rakha hai. Ye `scene.eevee.use_raytracing = True` set karta hai aur engine naam `BLENDER_EEVEE` use karta hai — Blender 5.0 me agar in properties ke naam/values alag hue to outro step fail ho sakta hai. Aisa ho to sirf usi script me chhota compatibility fix lagega; baaki pipeline (TTS, scene, mux) usse alag hai aur chalta rahega. Apni `scene.py` in dono cheezon ko try/except ke saath safely handle karti hai.
- Final `.mp4` git me commit nahi hoti (`build/` gitignore me hai) — video hamesha Actions artifact se milegi, 14 din tak available.

## License

Original skill: MIT (dekho `LICENSE`).
