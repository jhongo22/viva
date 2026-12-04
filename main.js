(() => {
  "use strict";

  if ("scrollRestoration" in history) {
    history.scrollRestoration = "manual";
  }
  if (!window.location.hash) {
    window.scrollTo(0, 0);
  }

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const track = document.getElementById("inicio");
  const hero = document.getElementById("hero");
  const layersEl = document.getElementById("layers");
  const bandEl = document.getElementById("band");
  const titleEl = document.getElementById("hero-title");
  const halfL = document.getElementById("half-l");
  const halfR = document.getElementById("half-r");
  const imgL = halfL ? halfL.querySelector("img") : null;
  const imgR = halfR ? halfR.querySelector("img") : null;
  const worldEl = document.getElementById("world");
  const worldDay = document.getElementById("world-day");
  const worldNight = document.getElementById("world-night");
  const siteNav = document.getElementById("site-nav");
  const scrollCue = document.getElementById("scroll-cue");
  const frameHud = document.getElementById("frame-hud");
  const frameHudLabel = document.getElementById("frame-hud-label");
  const frameHudFill = document.getElementById("frame-hud-fill");

  // 30 fps measured lookup tables
  const S_TABLE = [
    0, 0, 1, 2, 3, 6, 10, 15, 22, 30, 40, 51, 64, 79, 95, 112, 129, 148,
    166.5, 185, 203.5, 222, 240.5, 259, 277.5, 296, 314.5, 333, 351.5
  ].map((v) => v / 664);

  const P_TABLE = [
    0, 0.005, 0.012, 0.019, 0.021, 0.03, 0.043, 0.061, 0.082, 0.109, 0.141, 0.176,
    0.216, 0.261, 0.308, 0.358, 0.41, 0.464, 0.518, 0.573, 0.626, 0.678, 0.727,
    0.773, 0.814, 0.852, 0.885, 0.915, 0.938, 0.958, 0.972, 0.983, 0.992, 0.996, 0.999, 1
  ];

  const NIGHT_TABLE = [
    0, 0.02, 0.04, 0.05, 0.07, 0.09, 0.11, 0.14, 0.18, 0.21, 0.26, 0.3,
    0.36, 0.41, 0.48, 0.54, 0.6, 0.67, 0.74, 0.79, 0.85, 0.91, 0.98, 1
  ];

  const PAN_TABLE = [
    0, 0.25, 0.5, 1.25, 2.5, 4.25, 6.5, 9.5, 13.25, 17.5, 22.5, 28.25,
    34.25, 40.75, 47.75, 55.25, 62.75, 70.5, 78.5, 86.5, 94.25, 101.5, 108.5,
    114.75, 120.75, 125.75, 130.25, 133.75, 136.5, 138.5, 139.5, 139.75
  ].map((v) => v / 139.75);

  const LEDGE_TABLE = [
    1.02, 0.978, 0.95, 0.921, 0.895, 0.871, 0.851, 0.834, 0.818, 0.807, 0.801, 0.799
  ];

  // Eight street vertical slices nudged so no Cartagena sign is split + outer 9% mirror extension on A and H
  const PIECE_DEFS = [
    { id: "A", u0: 0,     u1: 0.145, m0: -0.09, m1: 0.145 },
    { id: "B", u0: 0.145, u1: 0.335, m0: 0.145, m1: 0.335 },
    { id: "C", u0: 0.335, u1: 0.354, m0: 0.335, m1: 0.354 },
    { id: "D", u0: 0.354, u1: 0.378, m0: 0.354, m1: 0.378 },
    { id: "E", u0: 0.378, u1: 0.622, m0: 0.378, m1: 0.622 },
    { id: "F", u0: 0.622, u1: 0.755, m0: 0.622, m1: 0.755 },
    { id: "G", u0: 0.755, u1: 0.835, m0: 0.755, m1: 0.835 },
    { id: "H", u0: 0.835, u1: 1.0,   m0: 0.835, m1: 1.09  }
  ];
  // Draw order: inner pieces first, outer pieces on top
  const DRAW_ORDER = [4, 3, 5, 2, 6, 1, 0, 7];

  const state = {
    W: 0,
    H: 0,
    trackTop: 0,
    trackHeight: 1000,
    dpr: 1,
    ph: 0,
    pw: 0,
    px: 0,
    pieces: PIECE_DEFS.map((d) => ({ ...d, travel: 0, side: 0, lead: 0, centerFrac: 0.5 })),
    introStart: null,
    introDone: reducedMotion,
    ready: false,
    dayImg: null,
    daySrc: "",
    nightSrc: "",
    nightUploaded: false,
    glUpgrading: false,
    glReady: false,
    fallbackMode: false,
    sCur: 0,
    vel: 0,
    lastFrameTime: 0,
    rafId: 0,
    cueShown: false
  };

  function evalLut(lut, idx) {
    if (idx <= 0) return lut[0];
    const last = lut.length - 1;
    if (idx >= last) return lut[last];
    const i0 = Math.floor(idx);
    const f = idx - i0;
    return lut[i0] * (1 - f) + lut[i0 + 1] * f;
  }

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function pickStreetWidth(wCss) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (state.W <= 600) return dpr > 1 ? 1600 : 1280;
    const target = wCss * dpr;
    const opts = [1280, 1600, 1920, 2048];
    for (let i = 0; i < opts.length; i++) {
      if (opts[i] >= target * 0.93) return opts[i];
    }
    return 2048;
  }

  let cachedScrollY = 0;

  function getScrollProgress() {
    const maxScroll = Math.max(1, state.trackHeight - state.H);
    return clamp((cachedScrollY - state.trackTop) / maxScroll, 0, 1);
  }

  function updateNavBar() {
    if (!siteNav) return;
    const pastHero = cachedScrollY > Math.max(60, state.trackHeight - state.H * 0.85);
    siteNav.classList.toggle("is-scrolled", pastHero);
  }

  // ================= WEBGL2 & FALLBACK RENDERERS =================
  let gl = null;
  let glProg = null;
  let glUniforms = null;
  let glCanvas = null;
  let pieceBuffers = [];
  let texFrames = [null, null, null, null];
  let divFallbackPieces = null;

  function yieldTask() {
    return new Promise((res) => window.setTimeout(res, 8));
  }

  async function initWebGL2(frameImgs) {
    glCanvas = document.createElement("canvas");
    glCanvas.setAttribute("aria-hidden", "true");
    gl = glCanvas.getContext("webgl2", {
      alpha: true,
      antialias: true,
      powerPreference: "high-performance"
    });
    if (!gl) {
      glCanvas = null;
      return false;
    }

    const vsSrc = `#version 300 es
      precision highp float;
      in vec2 aUv;
      uniform vec2 uViewport;
      uniform vec3 uPlate; // pw, ph, px
      uniform float uPieceOffset;
      uniform float uPan;
      out vec2 vUv;
      void main() {
        float xf = uPlate.z + aUv.x * uPlate.x;
        float d = (xf - uViewport.x * 0.5) / uViewport.x;
        float r = min(0.32, 0.022 + 1.02 * pow(abs(d), 1.5));
        float x = xf + uPieceOffset;
        float y = aUv.y * uPlate.y - uPan * r * uViewport.y;
        float cx = (x / uViewport.x) * 2.0 - 1.0;
        float cy = 1.0 - (y / uViewport.y) * 2.0;
        gl_Position = vec4(cx, cy, 0.0, 1.0);
        vUv = aUv;
      }
    `;

    const fsSrc = `#version 300 es
      precision highp float;
      in vec2 vUv;
      uniform sampler2D uF0;
      uniform sampler2D uF1;
      uniform sampler2D uF2;
      uniform sampler2D uF3;
      uniform float uProgress;
      out vec4 outColor;
      float mirrorU(float u) {
        if (u < 0.0) return -u;
        if (u > 1.0) return 2.0 - u;
        return u;
      }
      void main() {
        vec2 uv = vec2(mirrorU(vUv.x), vUv.y);
        float s = clamp(uProgress, 0.0, 1.0) * 3.0;
        vec4 c0 = texture(uF0, uv);
        vec4 c1 = texture(uF1, uv);
        vec4 c2 = texture(uF2, uv);
        vec4 c3 = texture(uF3, uv);
        if (s < 1.0) {
          outColor = mix(c0, c1, s);
        } else if (s < 2.0) {
          outColor = mix(c1, c2, s - 1.0);
        } else {
          outColor = mix(c2, c3, s - 2.0);
        }
      }
    `;

    function compile(type, src) {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
        gl.deleteShader(s);
        return null;
      }
      return s;
    }

    const vs = compile(gl.VERTEX_SHADER, vsSrc);
    const fs = compile(gl.FRAGMENT_SHADER, fsSrc);
    if (!vs || !fs) return false;

    glProg = gl.createProgram();
    gl.attachShader(glProg, vs);
    gl.attachShader(glProg, fs);
    gl.linkProgram(glProg);
    if (!gl.getProgramParameter(glProg, gl.LINK_STATUS)) return false;

    glUniforms = {
      aUv: gl.getAttribLocation(glProg, "aUv"),
      uViewport: gl.getUniformLocation(glProg, "uViewport"),
      uPlate: gl.getUniformLocation(glProg, "uPlate"),
      uPieceOffset: gl.getUniformLocation(glProg, "uPieceOffset"),
      uPan: gl.getUniformLocation(glProg, "uPan"),
      uF0: gl.getUniformLocation(glProg, "uF0"),
      uF1: gl.getUniformLocation(glProg, "uF1"),
      uF2: gl.getUniformLocation(glProg, "uF2"),
      uF3: gl.getUniformLocation(glProg, "uF3"),
      uProgress: gl.getUniformLocation(glProg, "uProgress")
    };

    await yieldTask();

    const cols = 48;
    pieceBuffers = state.pieces.map((p) => {
      const verts = new Float32Array((cols + 1) * 4);
      let idx = 0;
      for (let i = 0; i <= cols; i++) {
        const u = p.m0 + (p.m1 - p.m0) * (i / cols);
        verts[idx++] = u;
        verts[idx++] = 0;
        verts[idx++] = u;
        verts[idx++] = 1;
      }
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, verts, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(glUniforms.aUv);
      gl.vertexAttribPointer(glUniforms.aUv, 2, gl.FLOAT, false, 0, 0);
      return { vao, count: (cols + 1) * 2 };
    });

    const anisoExt =
      gl.getExtension("EXT_texture_filter_anisotropic") ||
      gl.getExtension("WEBKIT_EXT_texture_filter_anisotropic") ||
      gl.getExtension("MOZ_EXT_texture_filter_anisotropic");
    const maxAniso = anisoExt
      ? Math.min(8, gl.getParameter(anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT) || 1)
      : 1;

    function makeTex(img) {
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      if (anisoExt && maxAniso > 1) {
        gl.texParameterf(gl.TEXTURE_2D, anisoExt.TEXTURE_MAX_ANISOTROPY_EXT, maxAniso);
      }
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.generateMipmap(gl.TEXTURE_2D);
      return t;
    }

    for (let i = 0; i < 4; i++) {
      await yieldTask();
      texFrames[i] = makeTex(frameImgs[i]);
    }

    state.nightUploaded = true;
    glCanvas.width = Math.round(state.W * state.dpr);
    glCanvas.height = Math.round(state.H * state.dpr);
    gl.viewport(0, 0, glCanvas.width, glCanvas.height);

    state.glReady = true;
    divFallbackPieces = null;
    layersEl.innerHTML = "";
    layersEl.appendChild(glCanvas);
    return true;
  }

  function layoutFallbackPieces() {
    if (!divFallbackPieces) return;
    const { pw, ph, px } = state;
    for (let i = 0; i < divFallbackPieces.length; i++) {
      const item = divFallbackPieces[i];
      if (!item) continue;
      const p = item.piece;
      const left = px + p.u0 * pw;
      const width = (p.u1 - p.u0) * pw + (i < 7 ? 0.75 : 0);
      item.wrap.style.left = left + "px";
      item.wrap.style.width = width + "px";
      item.wrap.style.height = ph + "px";
      item.wrap.style.zIndex = String(DRAW_ORDER.indexOf(i) + 1);
      item.dImg.style.width = pw + "px";
      item.dImg.style.height = ph + "px";
      item.dImg.style.left = (-p.u0 * pw) + "px";
      if (item.nImg) {
        item.nImg.style.width = pw + "px";
        item.nImg.style.height = ph + "px";
        item.nImg.style.left = (-p.u0 * pw) + "px";
      }
    }
  }

  function initDivFallback(daySrc, nightSrc) {
    layersEl.innerHTML = "";
    state.nightSrc = nightSrc;
    state.nightUploaded = false;
    divFallbackPieces = new Array(state.pieces.length);
    const nextStep = () => yieldTask();
    const addPair = (start, end) => {
      const frag = document.createDocumentFragment();
      for (let i = start; i < end; i++) {
        const p = state.pieces[i];
        const wrap = document.createElement("div");
        wrap.className = "piece-fallback";
        const dImg = document.createElement("img");
        dImg.decoding = "async";
        dImg.src = daySrc;
        dImg.alt = "";
        wrap.appendChild(dImg);
        frag.appendChild(wrap);
        divFallbackPieces[i] = { wrap, dImg, nImg: null, piece: p };
      }
      layersEl.appendChild(frag);
    };
    addPair(0, 2);
    return nextStep().then(() => {
      addPair(2, 4);
      return nextStep();
    }).then(() => {
      addPair(4, 6);
      return nextStep();
    }).then(() => {
      addPair(6, state.pieces.length);
      return nextStep();
    }).then(() => {
      layoutFallbackPieces();
    });
  }

  let bandBgLoaded = false;
  function ensureNightTexture() {
    if (!bandBgLoaded && bandEl) {
      bandBgLoaded = true;
      bandEl.classList.add("has-bg");
    }
    if (state.nightUploaded || !state.nightSrc || !divFallbackPieces) return;
    state.nightUploaded = true;
    const { pw, ph } = state;
    for (let i = 0; i < divFallbackPieces.length; i++) {
      const item = divFallbackPieces[i];
      const nImg = document.createElement("img");
      nImg.src = state.nightSrc;
      nImg.alt = "";
      nImg.style.opacity = "0";
      nImg.style.width = pw + "px";
      nImg.style.height = ph + "px";
      nImg.style.left = (-item.piece.u0 * pw) + "px";
      item.wrap.appendChild(nImg);
      item.nImg = nImg;
    }
  }

  function upgradeToWebGL2() {
    if (state.glUpgrading || state.glReady || state.fallbackMode || !state.dayImg || !state.nightSrc) return;
    state.glUpgrading = true;
    ensureNightTexture();
    const glW = state.W <= 600
      ? (state.dpr > 1 ? 1600 : 1280)
      : pickStreetWidth(Math.max(state.W, state.H * 1.26 * 1.506));
    const f0Src = `/img/street-f0-${glW}.webp`;
    Promise.all([
      f0Src === state.daySrc ? Promise.resolve(state.dayImg) : loadImage(f0Src),
      loadImage(`/img/street-f1-${glW}.webp`),
      loadImage(`/img/street-f2-${glW}.webp`),
      loadImage(`/img/street-f3-${glW}.webp`)
    ])
      .then((imgs) => initWebGL2(imgs))
      .then(() => {
        scheduleTick();
      })
      .catch(() => {
        ensureNightTexture();
      });
  }

  function layout(skipCssSync) {
    if (!hero) return;
    // Read hero metrics only; avoid querying document-level track.offsetHeight on initial load
    cachedScrollY = window.scrollY;
    const W = hero.clientWidth || window.innerWidth;
    const H = hero.clientHeight || window.innerHeight;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (skipCssSync) {
      state.trackTop = 0;
      state.trackHeight = 2.6 * H;
    } else if (track) {
      state.trackTop = track.offsetTop;
      state.trackHeight = track.offsetHeight;
    }

    state.W = W;
    state.H = H;
    state.dpr = dpr;

    const ph = Math.max(W / 1.506, 1.26 * H);
    const pw = 1.506 * ph;
    const px = (W - pw) * 0.5;
    state.ph = ph;
    state.pw = pw;
    state.px = px;

    if (!skipCssSync) {
      // Facade geometry (already matched by pure CSS on initial load)
      const fw = W / H >= 1.5 ? W : 1.5 * H;
      const fh = W / H >= 1.5 ? W / 1.5 : H;
      const gap = (8.5 / 664) * W;
      const halfW = W * 0.5 - gap;

      if (halfL && halfR && imgL && imgR) {
        halfL.style.width = halfW + "px";
        halfR.style.width = halfW + "px";

        const topY = (H - fh) * 0.5;
        imgL.style.width = fw + "px";
        imgL.style.height = fh + "px";
        imgL.style.top = topY + "px";
        imgL.style.left = (halfW - fw * 0.5) + "px";

        imgR.style.width = fw + "px";
        imgR.style.height = fh + "px";
        imgR.style.top = topY + "px";
        imgR.style.left = (-fw * 0.5) + "px";
      }

      // Ledge band & NOCHE VIVA title
      if (bandEl && titleEl) {
        bandEl.style.height = ((1 - 0.799 + 0.03) * H) + "px";
        const fSize = Math.min(0.118 * H, 0.105 * W);
        titleEl.style.fontSize = fSize + "px";
        titleEl.style.top = ((1 - 0.799) * H * 0.56 - fSize * 0.5) + "px";
      }
    }

    // Recompute piece travels & leads
    for (let i = 0; i < state.pieces.length; i++) {
      const p = state.pieces[i];
      const x0 = Math.max(0, px + p.u0 * pw);
      const x1 = Math.min(W, px + p.u1 * pw);
      const c = x1 > x0 ? ((x0 + x1) * 0.5) / W : clamp((px + (p.u0 + p.u1) * 0.5 * pw) / W, 0, 1);
      p.centerFrac = c;
      if (p.u0 <= 0.5 && p.u1 >= 0.5) {
        p.travel = 0;
        p.side = 0;
        p.lead = 0;
      } else {
        p.travel = 0.93 * Math.abs(c - 0.5) * W;
        p.side = c < 0.5 ? 1 : -1;
        p.lead = Math.max(0, 0.25 * (0.41 - p.travel / W));
      }
    }

    if (gl && glCanvas) {
      glCanvas.width = Math.round(W * dpr);
      glCanvas.height = Math.round(H * dpr);
      gl.viewport(0, 0, glCanvas.width, glCanvas.height);
    }

    layoutFallbackPieces();
  }

  function renderFrame(now) {
    state.rafId = 0;
    const dt = state.lastFrameTime ? Math.min(0.05, (now - state.lastFrameTime) / 1000) : 0.016;
    state.lastFrameTime = now;

    const W = state.W;
    const H = state.H;

    // 1. Intro choreography
    let T = 0;
    if (!state.introDone && state.ready) {
      if (state.introStart === null) state.introStart = now;
      T = (now - state.introStart) / 1000 - 0.40;
      if (T >= 1.18) {
        state.introDone = true;
      }
    } else if (state.introDone) {
      T = 2.0;
    }

    const sVal = state.introDone ? 1 : (T <= 0 ? 0 : evalLut(S_TABLE, T * 30));
    const slidePx = sVal * W;

    if (layersEl) {
      layersEl.style.opacity = sVal > 0.001 || state.introDone ? "1" : "0";
    }

    if (halfL && halfR) {
      if (state.introDone || slidePx > W * 0.5 + 2) {
        halfL.classList.add("is-hidden");
        halfR.classList.add("is-hidden");
      } else {
        halfL.classList.remove("is-hidden");
        halfR.classList.remove("is-hidden");
        halfL.style.transform = `translate3d(${-slidePx}px, 0, 0)`;
        halfR.style.transform = `translate3d(${slidePx}px, 0, 0)`;
      }
    }

    // 2. Scroll spring
    const targetSp = state.introDone ? getScrollProgress() : 0;
    if (reducedMotion) {
      state.sCur = targetSp;
      state.vel = 0;
    } else {
      const omega = 9;
      const err = targetSp - state.sCur;
      if (Math.abs(err) < 1e-4 && Math.abs(state.vel) < 1e-4) {
        state.sCur = targetSp;
        state.vel = 0;
      } else {
        const accel = omega * omega * err - 2 * omega * state.vel;
        state.vel += accel * dt;
        state.sCur = clamp(state.sCur + state.vel * dt, 0, 1);
      }
    }

    // Scroll cue visibility
    if (scrollCue) {
      if (state.introDone && cachedScrollY < 40 && !state.cueShown) {
        scrollCue.classList.add("is-visible");
        state.cueShown = true;
      } else if (cachedScrollY >= 40) {
        scrollCue.classList.remove("is-visible");
      }
    }

    const k = 113 + state.sCur * 35;
    const nightAmount = evalLut(NIGHT_TABLE, k - 113);
    const pan = evalLut(PAN_TABLE, k - 116);
    const ledgeTop = evalLut(LEDGE_TABLE, k - 137);

    // Update 4-frame scroll HUD
    if (frameHud && frameHudLabel && frameHudFill) {
      const showHud = state.introDone && cachedScrollY > 8 && cachedScrollY < state.trackHeight - state.H * 0.45 && nightAmount < 0.995;
      frameHud.classList.toggle("is-visible", showHud);
      if (showHud) {
        const label =
          nightAmount < 0.22 ? "01 · MEDIODÍA" :
          nightAmount < 0.54 ? "02 · ATARDECER DORADO" :
          nightAmount < 0.84 ? "03 · CREPÚSCULO" :
          "04 · CALLE VIVA";
        frameHudLabel.textContent = label;
        frameHudFill.style.width = `${Math.round(nightAmount * 100)}%`;
      }
    }

    if (nightAmount > 0.001) {
      ensureNightTexture();
    }

    // Ledge band
    if (bandEl) {
      if (!bandBgLoaded && (state.introDone || ledgeTop < 1.015)) {
        bandBgLoaded = true;
        bandEl.classList.add("has-bg");
      }
      bandEl.style.transform = `translate3d(0, ${(ledgeTop * H).toFixed(2)}px, 0)`;
    }

    // 3. Draw street
    if (state.fallbackMode && worldEl && worldDay && worldNight) {
      const dy = -0.2 * pan * H;
      worldDay.style.width = state.pw + "px";
      worldDay.style.height = state.ph + "px";
      worldDay.style.left = state.px + "px";
      worldDay.style.transform = `translate3d(0, ${dy}px, 0)`;

      worldNight.style.width = state.pw + "px";
      worldNight.style.height = state.ph + "px";
      worldNight.style.left = state.px + "px";
      worldNight.style.transform = `translate3d(0, ${dy}px, 0)`;
      worldNight.style.opacity = String(nightAmount);
    } else if (state.glReady && gl && glProg && state.ready) {
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(glProg);

      const texUniforms = [glUniforms.uF0, glUniforms.uF1, glUniforms.uF2, glUniforms.uF3];
      for (let t = 0; t < 4; t++) {
        gl.activeTexture(gl.TEXTURE0 + t);
        gl.bindTexture(gl.TEXTURE_2D, texFrames[t]);
        gl.uniform1i(texUniforms[t], t);
      }

      gl.uniform2f(glUniforms.uViewport, W, H);
      gl.uniform3f(glUniforms.uPlate, state.pw, state.ph, state.px);
      gl.uniform1f(glUniforms.uPan, pan);
      gl.uniform1f(glUniforms.uProgress, nightAmount);

      for (let d = 0; d < DRAW_ORDER.length; d++) {
        const idx = DRAW_ORDER[d];
        const p = state.pieces[idx];
        const prog = state.introDone ? 1 : (T + p.lead <= 0 ? 0 : evalLut(P_TABLE, (T + p.lead) * 30));
        const offset = p.side * (1 - prog) * p.travel;
        gl.uniform1f(glUniforms.uPieceOffset, offset);
        gl.bindVertexArray(pieceBuffers[idx].vao);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, pieceBuffers[idx].count);
      }
    } else if (divFallbackPieces) {
      for (let i = 0; i < divFallbackPieces.length; i++) {
        const item = divFallbackPieces[i];
        const p = item.piece;
        const prog = state.introDone ? 1 : (T + p.lead <= 0 ? 0 : evalLut(P_TABLE, (T + p.lead) * 30));
        const offset = p.side * (1 - prog) * p.travel;
        const dCol = p.centerFrac - 0.5;
        const r = Math.min(0.32, 0.022 + 1.02 * Math.pow(Math.abs(dCol), 1.5));
        const dy = -pan * r * H;
        item.wrap.style.transform = `translate3d(${offset}px, ${dy}px, 0)`;
        if (item.nImg) item.nImg.style.opacity = String(nightAmount);
      }
    }

    const springMoving = Math.abs(targetSp - state.sCur) > 1e-4 || Math.abs(state.vel) > 1e-4;
    if ((!state.introDone && state.ready) || springMoving) {
      scheduleTick();
    } else {
      state.lastFrameTime = 0;
    }
  }

  function scheduleTick() {
    if (!state.rafId) {
      state.rafId = window.requestAnimationFrame(renderFrame);
    }
  }

  // Load street images & fonts
  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const im = new Image();
      im.crossOrigin = "anonymous";
      im.decoding = "async";
      im.onload = () => {
        if (typeof im.decode === "function") {
          im.decode().then(() => resolve(im), () => resolve(im));
        } else {
          resolve(im);
        }
      };
      im.onerror = reject;
      im.src = src;
    });
  }

  function activateFallback(daySrc, nightSrc) {
    if (state.ready) return;
    state.fallbackMode = true;
    state.ready = true;
    state.introDone = true;
    if (halfL) halfL.classList.add("is-hidden");
    if (halfR) halfR.classList.add("is-hidden");
    if (worldDay && daySrc) worldDay.src = daySrc;
    if (worldNight && nightSrc) worldNight.src = nightSrc;
    if (worldEl) worldEl.classList.add("is-active");
    scheduleTick();
  }

  function bootHero() {
    layout(true);
    const cssW = Math.max(state.W, state.H * 1.26 * 1.506);
    const streetW = pickStreetWidth(cssW);
    const daySrc = `/img/street-f0-${streetW}.webp`;
    const nightW = state.W <= 600
      ? (state.dpr > 1 ? 1600 : 1280)
      : Math.max(1280, streetW);
    const nightSrc = `/img/street-f3-${nightW}.webp`;
    state.daySrc = daySrc;
    state.nightSrc = nightSrc;

    // Yield one macrotask before appending outer slices so layout() + DOM slices don't exceed 50ms
    const domBuilt = yieldTask().then(() => initDivFallback(daySrc, nightSrc));

    const timeoutId = window.setTimeout(() => {
      if (!state.ready) activateFallback(daySrc, nightSrc);
    }, 9000);

    const fontsReady = document.fonts ? document.fonts.ready.catch(() => {}) : Promise.resolve();
    const facadeReady = Promise.all([
      imgL && !imgL.complete ? new Promise((res) => { imgL.onload = res; imgL.onerror = res; }) : Promise.resolve(),
      imgR && !imgR.complete ? new Promise((res) => { imgR.onload = res; imgR.onerror = res; }) : Promise.resolve()
    ]);

    Promise.all([loadImage(daySrc), facadeReady, fontsReady, domBuilt])
      .then(([dayImg]) => {
        window.clearTimeout(timeoutId);
        if (state.fallbackMode) return;
        if (track) {
          state.trackTop = track.offsetTop;
          state.trackHeight = track.offsetHeight;
        }
        state.dayImg = dayImg;
        state.ready = true;
        scheduleTick();
        if (cachedScrollY > 2) {
          upgradeToWebGL2();
        } else {
          const onInteract = () => upgradeToWebGL2();
          ["scroll", "wheel", "touchstart", "pointerdown", "keydown"].forEach((ev) => {
            window.addEventListener(ev, onInteract, { once: true, passive: true });
          });
        }
      })
      .catch(() => {
        window.clearTimeout(timeoutId);
        activateFallback(daySrc, nightSrc);
      });
  }

  let resizeTimer = 0;
  window.addEventListener("resize", () => {
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(() => {
      layout();
      scheduleTick();
    }, 120);
  }, { passive: true });

  window.addEventListener("scroll", () => {
    cachedScrollY = window.scrollY;
    if (cachedScrollY > 2) {
      ensureNightTexture();
      upgradeToWebGL2();
    }
    updateNavBar();
    scheduleTick();
  }, { passive: true });

  // ================= LANDING INTERACTIVITY =================
  function initUI() {
  // 1. Música day filter
  const filterBtns = document.querySelectorAll(".filter-btn[data-day]");
  const gigs = document.querySelectorAll("#gig-list .gig[data-day]");
  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const day = btn.getAttribute("data-day");
      filterBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      gigs.forEach((g) => {
        const show = day === "todos" || g.getAttribute("data-day") === day;
        g.hidden = !show;
      });
    });
  });

  // 2. Interactive district map
  const LANDMARKS = [
    {
      title: "1. Portal de la Media Luna",
      desc: "Acceso principal por Carrera 10 en Getsemaní. Punto de encuentro desde las 17:00 h frente al corredor de neones.",
      hours: "Acceso peatonal · Rampa adaptada disponible"
    },
    {
      title: "2. Cantina de Destilados",
      desc: "Barra de caña artesanal, destilados del Caribe y catas guiadas a las 19:00 y 21:30 h.",
      hours: "Mar – Dom · 17:30 – 01:30 (Vie/Sáb 03:00)"
    },
    {
      title: "3. Salón El Mirador & Son",
      desc: "Balcones tallados con programación de gaita, son cubano, jazz caribeño y pista de madera.",
      hours: "Sets en vivo · Desde las 20:30 h"
    },
    {
      title: "4. Terraza Gastronómica",
      desc: "Patio abierto rodeado de veraneras magenta con cocina a la brasa, arroces costeros y coctelería.",
      hours: "Cena · 18:00 – 01:00 h"
    },
    {
      title: "5. Posadas Coloniales",
      desc: "Recepción privada y 12 habitaciones con contraventanas esmeralda y doble aislamiento acústico.",
      hours: "Check-in 15:00 · Conserjería 24 h"
    },
    {
      title: "6. Plazuela del Ritmo & Vinilo",
      desc: "Tramo norte junto a Calle del Guerrero donde cierran las descargas de tambores y tornamesas.",
      hours: "Vie y Sáb · 23:00 – 03:00 h"
    }
  ];

  const mapPins = document.querySelectorAll(".map-pin[data-pin]");
  const pinTabs = document.querySelectorAll(".pin-tab[data-pin]");
  const mapTitle = document.getElementById("map-title");
  const mapDesc = document.getElementById("map-desc");
  const mapHours = document.getElementById("map-hours");
  const districtMap = document.getElementById("district-map");

  function selectLandmark(idx) {
    const info = LANDMARKS[idx];
    if (!info) return;
    mapPins.forEach((p) => {
      const active = Number(p.getAttribute("data-pin")) === idx;
      p.setAttribute("aria-pressed", String(active));
      const c = p.querySelector(".pin-outer");
      if (c) {
        c.setAttribute("fill", active ? "#ff9436" : "#171a22");
        c.setAttribute("stroke", active ? "#f4f2ee" : "#ff9436");
      }
    });
    pinTabs.forEach((t) => t.setAttribute("aria-pressed", String(Number(t.getAttribute("data-pin")) === idx)));
    if (mapTitle) mapTitle.textContent = info.title;
    if (mapDesc) mapDesc.textContent = info.desc;
    if (mapHours) mapHours.textContent = info.hours;
  }

  mapPins.forEach((p) => {
    const idx = Number(p.getAttribute("data-pin"));
    p.addEventListener("click", () => selectLandmark(idx));
    p.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        selectLandmark(idx);
      }
    });
  });
  pinTabs.forEach((t) => {
    t.addEventListener("click", () => selectLandmark(Number(t.getAttribute("data-pin"))));
  });

  let mapZoom = 1;
  const applyZoom = () => {
    if (districtMap) districtMap.style.transform = `scale(${mapZoom.toFixed(2)})`;
  };
  document.getElementById("map-zoom-in")?.addEventListener("click", () => {
    mapZoom = Math.min(1.6, mapZoom + 0.2);
    applyZoom();
  });
  document.getElementById("map-zoom-out")?.addEventListener("click", () => {
    mapZoom = Math.max(1, mapZoom - 0.2);
    applyZoom();
  });
  document.getElementById("map-zoom-reset")?.addEventListener("click", () => {
    mapZoom = 1;
    applyZoom();
  });

  // 3. Pre-select stay in reservation form
  const tipoSelect = document.getElementById("f-tipo");
  document.querySelectorAll(".stay-select[data-stay]").forEach((link) => {
    link.addEventListener("click", () => {
      const val = link.getAttribute("data-stay");
      if (tipoSelect && val) tipoSelect.value = val;
    });
  });

  // 4. Reservation form handler
  const form = document.getElementById("reservation-form");
  const formStatus = document.getElementById("form-status");
  if (form && formStatus) {
    const dateInput = document.getElementById("f-fecha");
    if (dateInput && !dateInput.value) {
      dateInput.value = new Date(Date.now() + 86400000).toISOString().split("T")[0];
    }
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (!form.checkValidity()) {
        form.reportValidity();
        formStatus.textContent = "Por favor completa los campos obligatorios y acepta la política de privacidad.";
        return;
      }
      const nombre = (document.getElementById("f-nombre")?.value || "").trim();
      const tipo = tipoSelect ? tipoSelect.value : "reserva";
      formStatus.textContent = `¡Gracias, ${nombre}! Hemos recibido tu solicitud para «${tipo}». Conserjería confirmará por correo en menos de 2 horas.`;
      form.reset();
      if (dateInput) {
        dateInput.value = new Date(Date.now() + 86400000).toISOString().split("T")[0];
      }
    });
  }

  // 5. Cookie banner (appears gently after hero track so Frame 1 & CALLE VIVA stay unobstructed)
  const cookieBar = document.getElementById("cookie-bar");
  const cookieAccept = document.getElementById("cookie-accept");
  try {
    if (cookieBar && !localStorage.getItem("cv_cookie_ok")) {
      const revealCookie = () => {
        if (cachedScrollY > Math.max(300, state.trackHeight * 0.7)) {
          cookieBar.hidden = false;
          window.removeEventListener("scroll", revealCookie);
        }
      };
      window.addEventListener("scroll", revealCookie, { passive: true });
    }
    cookieAccept?.addEventListener("click", () => {
      localStorage.setItem("cv_cookie_ok", "1");
      if (cookieBar) cookieBar.hidden = true;
    });
  } catch (_) {
    // storage blocked in private mode; ignore silently
  }
  }

  const startHero = () => {
    window.setTimeout(() => {
      cachedScrollY = window.scrollY;
      bootHero();
      updateNavBar();
      initUI();
    }, 80);
  };
  if (document.readyState === "complete") {
    startHero();
  } else {
    window.addEventListener("load", startHero, { once: true });
  }
})();
