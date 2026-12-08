/* chars3d.js — 3D characters for Đại Chiến Đố Vui (ES module).
 *
 * ONE WebGLRenderer draws every player's character onto the single full-window
 * canvas #gl using scissor/viewport regions, one region per `.char3d[data-pid]`
 * placeholder in the scoreboard (the classic "multiple scenes, one canvas"
 * three.js pattern) — cheap enough to idle at 60 fps next to the claude.exe pool.
 *
 * Contract with index.html (which never *requires* this module):
 *   window.HQ3D.ok                     true once WebGL is really running
 *   window.HQ3D.sync(list)             list: [{pid, hero, archetype, palette,
 *                                        active, mood}] — build/update/remove chars
 *   window.HQ3D.mood(pid, name, opts)  transient emotion (gain/loss/taunt/…)
 * On success it adds class "has3d" to <body> (hides the emoji fallbacks).
 * Any failure (no WebGL, context lost, reduced motion) leaves the emoji UI alone.
 *
 * Archetypes (characters.json): caped_hero, knight, mascot, scholar  (heroes)
 *                               dark_lord, witch, monster, vampire, dark_scholar  (villains)
 *   scholar / dark_scholar = a professional figure (lab coat, glasses, book/flask) so a
 *   doctor or scientist does not render as a caped superhero.
 * Palette per character: {primary: body/suit, secondary: cape/trim/hat, accent: glow}.
 * Optional `parts` per character (swappable accessories) → head / hold / body / ears / extra;
 *   combinatorial low-poly attachments so same-archetype characters look distinct. See
 *   PART_DEFAULTS + applyParts below and AGENTS.md §12 for the enums.
 *
 * Moods: idle, thinking, near, worried, determined, victory, defeat (persistent)
 *        gain, gain_big, loss, loss_big, taunt (transient, ~2-3 s)
 * Villains flavour gain = evil laugh, loss = rage stomp (hero: cheer / slump).
 */
// three.js r180: prefer the vendored copy (works offline); if web/vendor/ is
// missing or incomplete (three.module.js imports ./three.core.js), fall back
// to the identical release on jsDelivr. If both fail, the import rejects and
// the page keeps its emoji fallback, same as a no-WebGL machine.
const THREE = await import("./vendor/three.module.js").catch(() =>
  import("https://cdn.jsdelivr.net/npm/three@0.180.0/build/three.module.js"));

const HQ3D = { ok: false, sync(){}, mood(){} };
window.HQ3D = HQ3D;

let renderer = null;
try {
  if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) {
    throw new Error("prefers-reduced-motion");
  }
  const canvas = document.getElementById("gl");
  if (!canvas) throw new Error("no #gl canvas");
  renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true,
                                       powerPreference: "low-power" });
  renderer.setClearColor(0x000000, 0);
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    HQ3D.ok = false;
    document.body.classList.remove("has3d");   // emoji fallback comes back
  }, false);
} catch (e) {
  console.warn("HQ3D: 3D disabled –", e && e.message);
  renderer = null;
}

if (renderer) boot();

function boot() {
  const HERO_SKIN = 0xffd9b3;
  const px = (h) => new THREE.Color(h);

  // ---------------------------------------------------------------- shared geometry
  const G = {
    sph: new THREE.SphereGeometry(1, 14, 10),
    box: new THREE.BoxGeometry(1, 1, 1),
    cyl: new THREE.CylinderGeometry(1, 1, 1, 12),
    cone: new THREE.ConeGeometry(1, 1, 12),
    spike: new THREE.ConeGeometry(1, 1, 5),
    torus: new THREE.TorusGeometry(1, 0.14, 8, 18),
    disc: new THREE.CylinderGeometry(1, 1, 0.14, 18),
  };

  function mesh(parent, geo, color, o = {}) {
    const mat = o.glow ? new THREE.MeshBasicMaterial({ color })
                       : new THREE.MeshLambertMaterial({ color });
    const m = new THREE.Mesh(G[geo], mat);
    m.position.set(o.x || 0, o.y || 0, o.z || 0);
    m.rotation.set(o.rx || 0, o.ry || 0, o.rz || 0);
    m.scale.set(o.sx || o.s || 1, o.sy || o.s || 1, o.sz || o.s || 1);
    parent.add(m);
    return m;
  }
  function pivot(parent, x, y, z) {
    const g = new THREE.Group();
    g.position.set(x, y, z);
    parent.add(g);
    return g;
  }
  function eyes(head, headR, color, glow) {
    const zz = headR * 0.82, out = [];
    for (const sx of [-1, 1]) {
      if (glow) {
        out.push(mesh(head, "sph", color, { x: sx * headR * 0.38, y: headR * 0.1, z: zz, s: headR * 0.17, glow: true }));
      } else {
        const w = mesh(head, "sph", 0xffffff, { x: sx * headR * 0.38, y: headR * 0.1, z: zz, s: headR * 0.2 });
        mesh(w, "sph", 0x1d1b3a, { z: 0.62, s: 0.5 });
        out.push(w);
      }
    }
    return out;
  }
  // arms/legs hang from pivots so rotating the pivot swings the limb naturally
  function limb(parent, x, y, len, r, color) {
    const p = pivot(parent, x, y, 0);
    mesh(p, "cyl", color, { y: -len / 2, sx: r, sy: len, sz: r });
    mesh(p, "sph", color, { y: -len, s: r * 1.25 });
    return p;
  }

  // ---------------------------------------------------------------- archetype builders
  // Each returns {root, body, head, armL, armR, legL, legR, cape?, hat?, tail?}
  function humanoidBase(root, pal, skin, headR = 0.36) {
    const body = mesh(root, "sph", pal.primary, { y: 1.0, sx: 0.5, sy: 0.48, sz: 0.42 });
    const legL = limb(root, -0.2, 0.62, 0.6, 0.13, pal.primary);
    const legR = limb(root, 0.2, 0.62, 0.6, 0.13, pal.primary);
    const armL = limb(root, -0.52, 1.28, 0.55, 0.11, pal.primary);
    const armR = limb(root, 0.52, 1.28, 0.55, 0.11, pal.primary);
    const head = mesh(root, "sph", skin, { y: 1.42 + headR, s: headR });
    return { root, body, head, armL, armR, legL, legR, headR, handY: -0.55 };
  }

  // A professional figure (lab coat / robe, hair). Reads as a scientist/scholar for BOTH
  // heroes (bright palette, `scholar`) and villains (dark palette + glowing eyes,
  // `dark_scholar`). The GLASSES and the HELD ITEM (book/flask/…) come from the optional
  // parts layer (see PART_DEFAULTS + applyParts), so a doctor, a mad physicist, a prodigy
  // student and a dark scholar all read differently while sharing this body. Reuses the
  // humanoid limbs so every mood in the state machine (idle/gain/loss/…) just works.
  function scholarModel(root, pal, dark) {
    const skin = dark ? 0xcdbfd6 : HERO_SKIN;
    const P = humanoidBase(root, pal, skin, 0.36);
    mesh(root, "cone", pal.primary, { y: 0.8, sx: 0.5, sy: 1.05, sz: 0.42 });            // lab coat / robe skirt
    mesh(P.body, "box", pal.secondary, { z: 0.66, y: 0.2, sx: 0.56, sy: 0.34, sz: 0.16 });// collar / lapel
    mesh(P.body, "box", pal.accent, { z: 0.84, y: -0.06, sx: 0.12, sy: 0.5, sz: 0.05 });  // tie / coat placket
    mesh(P.head, "sph", pal.secondary, { y: 0.34, z: -0.06, s: 0.96, sy: 0.62 });         // hair cap
    eyes(P.head, 1, dark ? pal.accent : 0x1d1b3a, !!dark);
    return P;
  }

  const BUILD = {
    scholar(root, pal) { return scholarModel(root, pal, false); },
    dark_scholar(root, pal) { return scholarModel(root, pal, true); },
    caped_hero(root, pal) {
      const P = humanoidBase(root, pal, HERO_SKIN, 0.38);
      mesh(P.head, "box", pal.secondary, { y: 0.1, z: 0.05, sx: 1.9, sy: 0.42, sz: 1.6 });  // mask band
      eyes(P.head, 1, 0x1d1b3a, false);
      mesh(P.body, "sph", pal.accent, { z: 0.85, y: 0.15, sx: 0.4, sy: 0.4, sz: 0.25 });   // chest emblem
      mesh(root, "torus", pal.secondary, { y: 0.72, rx: Math.PI / 2, s: 0.34 });            // belt
      const cape = pivot(root, 0, 1.5, -0.3);
      mesh(cape, "box", pal.secondary, { y: -0.55, sx: 0.85, sy: 1.1, sz: 0.06 });
      P.cape = cape;
      return P;
    },
    knight(root, pal) {
      const P = humanoidBase(root, pal, HERO_SKIN, 0.36);
      const helm = mesh(P.head, "sph", pal.secondary, { y: 0.22, s: 1.12, sz: 1.05 });      // helmet
      mesh(helm, "cone", pal.accent, { y: 0.95, sx: 0.22, sy: 0.6, sz: 0.22 });             // crest
      eyes(P.head, 1, 0x1d1b3a, false);
      mesh(P.body, "box", pal.secondary, { z: 0.8, y: 0.1, sx: 0.5, sy: 0.55, sz: 0.12 }); // chest plate
      for (const sx of [-1, 1]) mesh(root, "sph", pal.secondary, { x: sx * 0.52, y: 1.32, s: 0.17 });
      mesh(P.armL, "disc", pal.secondary, { y: -0.45, z: 0.12, rx: Math.PI / 2, s: 0.32, sy: 1 }); // shield
      const sw = pivot(P.armR, 0, -0.55, 0);                                                // sword
      mesh(sw, "box", 0xd9dee8, { y: 0.45, sx: 0.09, sy: 0.75, sz: 0.03 });
      mesh(sw, "box", pal.accent, { y: 0.1, sx: 0.24, sy: 0.07, sz: 0.06 });
      P.weapon = sw;
      return P;
    },
    mascot(root, pal) {
      const body = mesh(root, "sph", pal.primary, { y: 0.62, sx: 0.55, sy: 0.5, sz: 0.5 });
      mesh(body, "sph", pal.secondary, { z: 0.7, y: -0.05, sx: 0.55, sy: 0.6, sz: 0.4 });   // belly
      const legL = limb(root, -0.22, 0.3, 0.3, 0.13, pal.primary);
      const legR = limb(root, 0.22, 0.3, 0.3, 0.13, pal.primary);
      const armL = limb(root, -0.52, 0.82, 0.4, 0.12, pal.primary);
      const armR = limb(root, 0.52, 0.82, 0.4, 0.12, pal.primary);
      const head = mesh(root, "sph", pal.primary, { y: 1.55, s: 0.55 });
      for (const sx of [-1, 1]) mesh(head, "sph", pal.secondary, { x: sx * 0.62, y: 0.78, s: 0.32 }); // ears
      mesh(head, "sph", pal.accent, { y: -0.18, z: 0.88, sx: 0.3, sy: 0.22, sz: 0.2 });     // snout
      eyes(head, 1, 0x1d1b3a, false);
      const tail = pivot(root, 0, 0.5, -0.32);
      mesh(tail, "cone", pal.secondary, { y: 0.1, z: -0.15, rx: -1.1, sx: 0.12, sy: 0.4, sz: 0.12 });
      return { root, body, head, armL, armR, legL, legR, tail, headR: 0.55 };
    },
    dark_lord(root, pal) {
      const body = mesh(root, "cone", pal.primary, { y: 0.75, sx: 0.62, sy: 1.5, sz: 0.55 }); // flared cloak
      for (const sx of [-1, 1]) mesh(root, "sph", pal.secondary, { x: sx * 0.5, y: 1.42, s: 0.22 }); // pauldrons
      const armL = limb(root, -0.58, 1.38, 0.5, 0.11, pal.secondary);
      const armR = limb(root, 0.58, 1.38, 0.5, 0.11, pal.secondary);
      const head = mesh(root, "sph", pal.secondary, { y: 1.85, s: 0.34 });
      for (const sx of [-1, 1]) mesh(head, "cone", pal.accent, { x: sx * 0.62, y: 0.85, rz: sx * -0.5, sx: 0.22, sy: 0.9, sz: 0.22 }); // horns
      eyes(head, 1, pal.accent, true);
      const cape = pivot(root, 0, 1.62, -0.3);
      mesh(cape, "box", pal.secondary, { y: -0.72, sx: 1.0, sy: 1.45, sz: 0.06 });
      return { root, body, head, armL, armR, legL: null, legR: null, cape, headR: 0.34 };
    },
    witch(root, pal) {
      const body = mesh(root, "cone", pal.primary, { y: 0.7, sx: 0.55, sy: 1.4, sz: 0.5 }); // robe
      const armL = limb(root, -0.5, 1.3, 0.48, 0.1, pal.primary);
      const armR = limb(root, 0.5, 1.3, 0.48, 0.1, pal.primary);
      const head = mesh(root, "sph", 0xcfe3a8, { y: 1.72, s: 0.33 });
      eyes(head, 1, 0x1d1b3a, false);
      const hat = pivot(root, 0, 1.9, 0);
      mesh(hat, "disc", pal.secondary, { y: 0.02, s: 0.5, sy: 1 });                          // brim
      mesh(hat, "cone", pal.secondary, { y: 0.33, rz: 0.12, sx: 0.28, sy: 0.6, sz: 0.28 }); // point
      const st = pivot(armR, 0, -0.48, 0.1);                                                 // staff
      mesh(st, "cyl", 0x6b4a2b, { y: 0.5, sx: 0.05, sy: 1.5, sz: 0.05 });
      const orb = mesh(st, "sph", pal.accent, { y: 1.3, s: 0.16, glow: true });
      return { root, body, head, armL, armR, legL: null, legR: null, hat, orb, headR: 0.33 };
    },
    monster(root, pal) {
      const body = mesh(root, "sph", pal.primary, { y: 0.85, sx: 0.62, sy: 0.68, sz: 0.55 });
      mesh(body, "sph", pal.secondary, { z: 0.65, sx: 0.6, sy: 0.65, sz: 0.45 });            // belly
      const legL = limb(root, -0.3, 0.42, 0.42, 0.17, pal.primary);
      const legR = limb(root, 0.3, 0.42, 0.42, 0.17, pal.primary);
      const armL = limb(root, -0.62, 1.15, 0.55, 0.15, pal.primary);
      const armR = limb(root, 0.62, 1.15, 0.55, 0.15, pal.primary);
      for (const a of [armL, armR]) for (const i of [-1, 0, 1])                              // claws
        mesh(a, "spike", pal.accent, { x: i * 0.09, y: -0.62, rx: Math.PI, sx: 0.05, sy: 0.16, sz: 0.05 });
      const head = mesh(root, "sph", pal.primary, { y: 1.62, z: 0.1, s: 0.44 });
      mesh(head, "box", pal.secondary, { y: -0.35, z: 0.5, sx: 1.1, sy: 0.35, sz: 0.8 });    // jaw
      for (const sx of [-1, 1]) mesh(head, "spike", pal.accent, { x: sx * 0.5, y: 0.8, rz: sx * -0.4, sx: 0.2, sy: 0.7, sz: 0.2 });
      eyes(head, 1, pal.accent, true);
      for (let i = 0; i < 3; i++)                                                             // back spikes
        mesh(root, "spike", pal.accent, { y: 1.45 - i * 0.32, z: -0.42 - i * 0.06, rx: -0.7, sx: 0.12, sy: 0.3, sz: 0.08 });
      const tail = pivot(root, 0, 0.55, -0.45);
      mesh(tail, "cone", pal.primary, { y: -0.1, z: -0.35, rx: -1.9, sx: 0.16, sy: 0.7, sz: 0.16 });
      return { root, body, head, armL, armR, legL, legR, tail, headR: 0.44 };
    },
    vampire(root, pal) {
      const body = mesh(root, "cyl", pal.primary, { y: 1.0, sx: 0.26, sy: 0.85, sz: 0.22 });
      const legL = limb(root, -0.14, 0.58, 0.56, 0.09, 0x23262f);
      const legR = limb(root, 0.14, 0.58, 0.56, 0.09, 0x23262f);
      const armL = limb(root, -0.36, 1.32, 0.52, 0.08, pal.primary);
      const armR = limb(root, 0.36, 1.32, 0.52, 0.08, pal.primary);
      const head = mesh(root, "sph", 0xe9e2f2, { y: 1.75, s: 0.32 });
      mesh(head, "cone", 0x17131f, { y: 0.75, z: -0.1, rx: 0.35, sx: 0.9, sy: 0.55, sz: 0.9 }); // widow's-peak hair
      eyes(head, 1, pal.accent, true);
      for (const sx of [-1, 1])                                                               // high collar
        mesh(root, "box", pal.secondary, { x: sx * 0.3, y: 1.62, z: -0.18, rz: sx * -0.35, sx: 0.1, sy: 0.55, sz: 0.28 });
      const cape = pivot(root, 0, 1.55, -0.24);
      mesh(cape, "box", pal.secondary, { y: -0.62, sx: 0.85, sy: 1.25, sz: 0.05 });
      return { root, body, head, armL, armR, legL, legR, cape, headR: 0.32 };
    },
  };

  // ---------------------------------------------------------------- accessory / variation parts
  // Optional, combinatorial low-poly attachments so characters that share an archetype still
  // look clearly different (see AGENTS.md §12 for the enums). Chosen per character in
  // characters.json (`parts`). Attached to the archetype's head / right hand / body / back
  // GROUPS, so they follow every emotion animation automatically. Missing parts fall back to
  // PART_DEFAULTS[archetype] (only scholar/dark_scholar need a default look; every other
  // archetype already draws its own head-gear + weapons, so its default is "nothing extra").
  //
  // Head parts live in HEAD-LOCAL units (head sphere radius ~1, like eyes()); they inherit the
  // head's own scale. Hold parts hang from a pivot at the right hand. Extra parts sit on the back.
  const PART_DEFAULTS = {
    scholar: { head: "round_glasses", hold: "book" },
    dark_scholar: { head: "hood", hold: "flask" },
  };

  const HEAD_PARTS = {
    glasses(head, pal) {
      for (const sx of [-1, 1]) mesh(head, "box", pal.accent, { x: sx * 0.36, y: 0.1, z: 0.85, sx: 0.32, sy: 0.28, sz: 0.05 });
      mesh(head, "box", pal.accent, { y: 0.1, z: 0.85, sx: 0.34, sy: 0.06, sz: 0.05 });
    },
    round_glasses(head, pal) {
      for (const sx of [-1, 1]) mesh(head, "torus", pal.accent, { x: sx * 0.37, y: 0.1, z: 0.82, s: 0.22, sz: 0.5 });
      mesh(head, "box", pal.accent, { y: 0.1, z: 0.82, sx: 0.3, sy: 0.05, sz: 0.05 });
    },
    cap(head, pal) {
      mesh(head, "sph", pal.secondary, { y: 0.5, z: -0.05, s: 1.03, sy: 0.72 });                 // dome
      mesh(head, "box", pal.secondary, { y: 0.38, z: 0.9, sx: 0.9, sy: 0.12, sz: 0.7 });         // brim
    },
    wizard_hat(head, pal) {
      mesh(head, "disc", pal.secondary, { y: 0.95, s: 1.3, sy: 0.6 });                           // brim
      mesh(head, "cone", pal.secondary, { y: 1.85, rz: 0.12, sx: 0.72, sy: 1.6, sz: 0.72 });     // point
    },
    crown(head, pal) {
      const cr = pivot(head, 0, 1.02, 0);
      mesh(cr, "torus", pal.accent, { rx: Math.PI / 2, s: 0.6 });
      for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2; mesh(cr, "cone", pal.accent, { x: Math.cos(a) * 0.6, z: Math.sin(a) * 0.6, y: 0.18, sx: 0.12, sy: 0.34, sz: 0.12 }); }
    },
    horns(head, pal) {
      for (const sx of [-1, 1]) mesh(head, "cone", pal.accent, { x: sx * 0.55, y: 0.9, rz: sx * -0.5, sx: 0.2, sy: 0.8, sz: 0.2 });
    },
    helmet(head, pal) {
      mesh(head, "sph", pal.secondary, { y: 0.2, s: 1.14, sy: 1.02, sz: 1.06 });                 // shell
      mesh(head, "box", pal.accent, { y: 0.05, z: 0.92, sx: 0.9, sy: 0.14, sz: 0.3 });           // visor
    },
    hair_tuft(head, pal) {
      for (const [dx, dz] of [[-0.32, 0.05], [0.32, 0.05], [0, -0.32], [0, 0.28]])
        mesh(head, "cone", pal.secondary, { x: dx, y: 0.85, z: dz, rx: dz * 1.2, rz: dx * -1.2, sx: 0.2, sy: 0.55, sz: 0.2 });
    },
    hood(head, pal) {
      mesh(head, "sph", pal.secondary, { y: 0.16, z: -0.16, s: 1.32, sz: 1.24 });                // cowl behind/over head
    },
  };

  const HOLD_PARTS = {
    book(h, pal) { mesh(h, "box", pal.secondary, { sx: 0.34, sy: 0.26, sz: 0.09 }); mesh(h, "box", 0xf5f0e6, { z: 0.03, sx: 0.3, sy: 0.22, sz: 0.07 }); },
    flask(h, pal) { mesh(h, "cone", 0xd7e6f2, { y: 0.04, sx: 0.14, sy: 0.3, sz: 0.14 }); mesh(h, "cyl", 0xd7e6f2, { y: 0.23, sx: 0.05, sy: 0.14, sz: 0.05 }); mesh(h, "sph", pal.accent, { y: -0.03, s: 0.11, glow: true }); },
    wand(h, pal) { mesh(h, "cyl", 0x6b4a2b, { y: 0.18, sx: 0.04, sy: 0.5, sz: 0.04 }); mesh(h, "sph", pal.accent, { y: 0.44, s: 0.1, glow: true }); },
    staff(h, pal) { mesh(h, "cyl", 0x6b4a2b, { y: 0.32, sx: 0.05, sy: 1.1, sz: 0.05 }); mesh(h, "sph", pal.accent, { y: 0.9, s: 0.15, glow: true }); },
    sword(h, pal) { mesh(h, "box", 0xd9dee8, { y: 0.46, sx: 0.09, sy: 0.8, sz: 0.03 }); mesh(h, "box", pal.accent, { y: 0.08, sx: 0.26, sy: 0.07, sz: 0.06 }); },
    shield(h, pal) { mesh(h, "disc", pal.secondary, { z: 0.08, rx: Math.PI / 2, s: 0.34, sy: 1 }); mesh(h, "sph", pal.accent, { z: 0.16, s: 0.1 }); },
    tool_wrench(h) { mesh(h, "cyl", 0x9aa7c0, { y: 0.2, sx: 0.05, sy: 0.5, sz: 0.05 }); mesh(h, "torus", 0x9aa7c0, { y: 0.44, s: 0.14, sz: 0.6 }); },
    ball(h, pal) { mesh(h, "sph", pal.accent, { y: -0.12, s: 0.22 }); },
    brush(h, pal) { mesh(h, "cyl", 0x6b4a2b, { y: 0.2, sx: 0.04, sy: 0.45, sz: 0.04 }); mesh(h, "sph", pal.accent, { y: 0.42, s: 0.11 }); },
  };

  const EARS_PARTS = {
    cat(head, pal) { for (const sx of [-1, 1]) mesh(head, "cone", pal.secondary, { x: sx * 0.52, y: 0.82, sx: 0.26, sy: 0.42, sz: 0.18 }); },
    wolf(head, pal) { for (const sx of [-1, 1]) mesh(head, "cone", pal.secondary, { x: sx * 0.55, y: 0.78, rz: sx * -0.5, sx: 0.24, sy: 0.5, sz: 0.18 }); },
    elf(head, pal) { for (const sx of [-1, 1]) mesh(head, "cone", pal.primary, { x: sx * 0.86, y: 0.25, rz: sx * -1.4, sx: 0.16, sy: 0.5, sz: 0.16 }); },
  };

  const EXTRA_PARTS = {
    cape(P, pal, root) { const cape = pivot(root, 0, 1.5, -0.28); mesh(cape, "box", pal.secondary, { y: -0.6, sx: 0.85, sy: 1.15, sz: 0.06 }); P.cape = cape; },
    wings(P, pal, root) { for (const sx of [-1, 1]) { const w = pivot(root, sx * 0.28, 1.32, -0.2); mesh(w, "box", pal.secondary, { x: sx * 0.42, y: -0.08, rz: sx * -0.5, sx: 0.75, sy: 0.5, sz: 0.05 }); } },
    tail(P, pal, root) { const tail = pivot(root, 0, 0.5, -0.35); mesh(tail, "cone", pal.secondary, { y: 0.05, z: -0.2, rx: -1.3, sx: 0.14, sy: 0.5, sz: 0.14 }); P.tail = tail; },
    backpack(P, pal, root) { mesh(root, "box", pal.secondary, { y: 1.02, z: -0.4, sx: 0.5, sy: 0.6, sz: 0.24 }); mesh(root, "cyl", pal.accent, { y: 1.02, z: -0.54, rx: Math.PI / 2, sx: 0.08, sy: 0.4, sz: 0.08 }); },
  };

  // Apply parts (already merged with the archetype's defaults). Everything is optional and
  // added onto the standard bones, so idle/gain/loss/etc. move the accessories with the body.
  function applyParts(P, pal, parts, root) {
    if (parts.body === "slim") { P.body.scale.x *= 0.82; P.body.scale.z *= 0.82; }
    else if (parts.body === "round") { P.body.scale.x *= 1.32; P.body.scale.y *= 1.08; P.body.scale.z *= 1.26; }
    if (P.head) {
      if (HEAD_PARTS[parts.head]) HEAD_PARTS[parts.head](P.head, pal);
      if (EARS_PARTS[parts.ears]) EARS_PARTS[parts.ears](P.head, pal);
    }
    if (P.armR && HOLD_PARTS[parts.hold]) {
      const hand = pivot(P.armR, 0, (P.handY || -0.5), 0.14);
      HOLD_PARTS[parts.hold](hand, pal);
    }
    if (EXTRA_PARTS[parts.extra]) EXTRA_PARTS[parts.extra](P, pal, root);
  }

  // ---------------------------------------------------------------- pose bookkeeping
  function savePose(g) {
    g.traverse((o) => {
      o.userData.p0 = o.position.clone();
      o.userData.r0 = [o.rotation.x, o.rotation.y, o.rotation.z];
      o.userData.s0 = o.scale.clone();
    });
  }
  function resetPose(g) {
    g.traverse((o) => {
      if (!o.userData.p0) return;
      o.position.copy(o.userData.p0);
      o.rotation.set(o.userData.r0[0], o.userData.r0[1], o.userData.r0[2]);
      o.scale.copy(o.userData.s0);
    });
  }
  const rot = (o, x, y, z) => { if (!o) return; o.rotation.x += x; o.rotation.y += y; o.rotation.z += z; };

  // ---------------------------------------------------------------- moods
  // fn(P, t, T, hero, opts): t = seconds in this mood, T = global clock.
  const MOODS = {
    idle(P, t, T) {
      P.root.position.y += Math.sin(T * 2 + P.seed) * 0.03;
      P.body.scale.y *= 1 + Math.sin(T * 2.3 + P.seed) * 0.02;
      rot(P.armL, 0, 0, Math.sin(T * 2 + P.seed) * 0.08);
      rot(P.armR, 0, 0, -Math.sin(T * 2 + P.seed) * 0.08);
      rot(P.head, 0, Math.sin(T * 0.7 + P.seed) * 0.12, 0);
      rot(P.tail, Math.sin(T * 3) * 0.2, 0, 0);
    },
    thinking(P, t, T) {
      rot(P.armR, -0.5 + Math.sin(T * 8) * 0.05, 0, 2.45);          // scratch head
      rot(P.armL, 0.3, 0, 0.1);
      rot(P.head, 0.12 + Math.sin(T * 1.4) * 0.06, 0, 0.18);
      rot(P.root, 0, 0, Math.sin(T * 1.2) * 0.03);
      P.root.position.y += Math.sin(T * 2) * 0.02;
    },
    gain(P, t, T, hero, o) {
      const big = o && o.big;
      if (hero) {                                                    // jump + cheer
        P.root.position.y += Math.abs(Math.sin(t * 6)) * (big ? 0.55 : 0.32);
        rot(P.armL, 0, 0, -2.5 + Math.sin(t * 10) * 0.25);
        rot(P.armR, 0, 0, 2.5 - Math.sin(t * 10) * 0.25);
        rot(P.head, -0.18, 0, 0);
        rot(P.legL, 0.4, 0, 0); rot(P.legR, 0.4, 0, 0);
        if (big) P.root.rotation.y += Math.min(t / 0.7, 1) * Math.PI * 2;
      } else {                                                       // evil laugh
        rot(P.head, -0.4 + Math.sin(t * 14) * 0.06, 0, 0);
        P.body.scale.y *= 1 + Math.sin(t * 12) * 0.05;
        rot(P.armL, -0.6, 0, -1.3); rot(P.armR, -0.6, 0, 1.3);
        P.root.position.y += Math.abs(Math.sin(t * 6)) * (big ? 0.2 : 0.1);
      }
    },
    loss(P, t, T, hero) {
      if (hero) {                                                    // slump + head shake
        P.root.position.y -= 0.07;
        rot(P.body, 0.2, 0, 0);
        rot(P.head, 0.5, Math.sin(t * 7) * 0.3 * Math.exp(-t * 0.8), 0);
        rot(P.armL, 0.35, 0, -0.12); rot(P.armR, 0.35, 0, 0.12);
      } else {                                                       // rage stomp
        const s = Math.sin(t * 9);
        P.root.position.y += Math.max(0, s) * 0.1;
        rot(P.legL, Math.max(0, s) * 0.9, 0, 0);
        rot(P.legR, Math.max(0, -s) * 0.9, 0, 0);
        rot(P.armL, -1.1, 0, -0.5); rot(P.armR, -1.1, 0, 0.5);
        rot(P.head, 0.15, Math.sin(t * 16) * 0.12, 0);
      }
    },
    loss_big(P, t) {                                                 // dramatic fall
      const k = Math.min(t / 0.55, 1);
      P.root.rotation.x -= 1.35 * k * k;
      P.root.position.y += 0.15 * k;
      P.root.position.z -= 0.5 * k;
      if (k >= 1) { rot(P.legL, Math.abs(Math.sin(t * 5)) * 0.5, 0, 0); rot(P.legR, Math.abs(Math.sin(t * 5 + 1)) * 0.5, 0, 0); }
      rot(P.armL, 0, 0, -1.8); rot(P.armR, 0, 0, 1.8);
    },
    taunt(P, t) {                                                    // flex / leader change
      P.root.position.y += Math.abs(Math.sin(t * 5)) * 0.1;
      rot(P.body, -0.15, 0, 0);
      rot(P.armL, -0.4, 0, -1.9 + Math.sin(t * 6) * 0.2);
      rot(P.armR, -0.4, 0, 1.9 - Math.sin(t * 6) * 0.2);
      rot(P.head, -0.1, Math.sin(t * 2.5) * 0.5, 0);
    },
    near(P, t, T) {                                                  // ≥75% of target: excited
      P.root.position.y += Math.abs(Math.sin(T * 5 + P.seed)) * 0.13;
      rot(P.armL, 0, 0, -0.7 + Math.sin(T * 6) * 0.2);
      rot(P.armR, 0, 0, 0.7 - Math.sin(T * 6) * 0.2);
      rot(P.head, Math.sin(T * 3) * 0.08, 0, Math.sin(T * 5) * 0.06);
    },
    worried(P, t, T) {
      P.root.scale.setScalar(0.96);
      P.root.position.x += Math.sin(T * 18) * 0.008;
      rot(P.head, 0.1, Math.sin(T * 2.2 + P.seed) * 0.5, 0);
      rot(P.armL, -1.3, 0, -0.5); rot(P.armR, -1.3, 0, 0.5);         // hands to face
    },
    determined(P, t, T) {                                            // sudden death
      rot(P.body, 0.18, 0, 0);
      rot(P.head, -0.12, 0, 0);
      rot(P.armL, -0.55, 0, -0.2); rot(P.armR, -0.55, 0, 0.2);
      P.root.position.x += Math.sin(T * 25) * 0.006;
    },
    victory(P, t, T) {                                               // dance
      P.root.position.y += Math.abs(Math.sin(t * 5)) * 0.25;
      P.root.rotation.y += Math.sin(t * 2.5) * 0.6;
      rot(P.armL, 0, 0, -2.6 + Math.sin(t * 5) * 0.6);
      rot(P.armR, 0, 0, 2.6 + Math.sin(t * 5 + Math.PI) * 0.6);
      rot(P.head, -0.15, 0, Math.sin(t * 5) * 0.1);
    },
    defeat(P, t, T) {
      P.root.position.y -= 0.2;
      rot(P.body, 0.35, 0, 0);
      rot(P.head, 0.7, 0, 0);
      rot(P.armL, 0.25, 0, -0.05); rot(P.armR, 0.25, 0, 0.05);
      rot(P.root, 0, 0, Math.sin(T * 0.8) * 0.02);
    },
  };
  const TRANSIENT_S = { gain: 2.4, loss: 2.2, loss_big: 3.0, taunt: 2.2 };

  // ---------------------------------------------------------------- per-player records
  const recs = new Map();      // pid -> rec
  const clock = new THREE.Clock();

  function makeSparks(scene, accent) {
    const n = 22, pos = new Float32Array(n * 3), seed = [];
    for (let i = 0; i < n; i++) {
      pos[i * 3] = (Math.random() - 0.5) * 1.6;
      pos[i * 3 + 1] = Math.random() * 2.2;
      pos[i * 3 + 2] = (Math.random() - 0.5) * 1.2;
      seed.push(Math.random() * 10);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    const pts = new THREE.Points(geo, new THREE.PointsMaterial({
      color: accent, size: 6, sizeAttenuation: false, transparent: true,
      opacity: 0.9, depthWrite: false }));
    pts.visible = false;
    pts.userData.seed = seed;
    scene.add(pts);
    return pts;
  }

  function buildRec(spec) {
    const scene = new THREE.Scene();
    scene.add(new THREE.HemisphereLight(0xffffff, 0x777799, 1.15));
    const sun = new THREE.DirectionalLight(0xffffff, 1.0);
    sun.position.set(2, 4, 3);
    scene.add(sun);
    const rim = new THREE.DirectionalLight(0xbbccff, 0.0);          // spotlight-ish boost when active
    rim.position.set(-2, 2, -2);
    scene.add(rim);
    // grounding disc
    const disc = new THREE.Mesh(G.disc, new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.18 }));
    disc.scale.set(0.75, 0.05, 0.75);
    disc.position.y = 0.01;
    scene.add(disc);

    const root = new THREE.Group();
    const pal = { primary: px(spec.palette.primary), secondary: px(spec.palette.secondary), accent: px(spec.palette.accent) };
    const build = BUILD[spec.archetype] || BUILD.mascot;
    const P = build(root, pal);
    const parts = Object.assign({}, PART_DEFAULTS[spec.archetype] || {}, spec.parts || {});
    applyParts(P, pal, parts, root);
    P.seed = (spec.pid * 1.7) % 6.28;
    scene.add(root);
    savePose(root);

    const cam = new THREE.PerspectiveCamera(36, 1, 0.1, 20);
    cam.position.set(0, 1.5, 4.6);
    cam.lookAt(0, 1.15, 0);

    return { pid: spec.pid, spec, scene, cam, sun, rim, P, root,
             sparks: makeSparks(scene, pal.accent),
             base: spec.mood || "idle", trans: null, transT0: 0,
             zoom: 4.6, el: null };
  }

  function disposeRec(rec) {
    rec.scene.traverse((o) => { if (o.material) o.material.dispose(); });
    // geometries are shared (G) except sparks
    rec.sparks.geometry.dispose();
  }

  HQ3D.sync = function (list) {
    const keep = new Set();
    for (const spec of list || []) {
      keep.add(spec.pid);
      let rec = recs.get(spec.pid);
      const sig = spec.archetype + "|" + spec.palette.primary + spec.palette.secondary + spec.palette.accent +
                  "|" + JSON.stringify(spec.parts || {});
      if (rec && rec.sig !== sig) { disposeRec(rec); recs.delete(spec.pid); rec = null; }
      if (!rec) {
        rec = buildRec(spec);
        rec.sig = sig;
        recs.set(spec.pid, rec);
      }
      rec.spec = spec;
      rec.base = spec.mood || "idle";
      rec.el = null;                       // re-find the slot (board may have re-rendered)
    }
    for (const [pid, rec] of [...recs]) {
      if (!keep.has(pid)) { disposeRec(rec); recs.delete(pid); }
    }
  };

  HQ3D.mood = function (pid, name, opts) {
    const rec = recs.get(pid);
    if (!rec || !MOODS[name]) return;
    rec.trans = { name, opts: opts || {}, until: clock.getElapsedTime() + (TRANSIENT_S[name] || 2.2) };
    rec.transT0 = clock.getElapsedTime();
  };

  // ---------------------------------------------------------------- render loop
  let dpr = Math.min(window.devicePixelRatio || 1, 1.5);
  let emaDt = 16, slow = false, frame = 0;

  function slotOf(rec) {
    if (rec.el && rec.el.isConnected) return rec.el;
    rec.el = document.querySelector('.char3d[data-pid="' + rec.pid + '"]');
    return rec.el;
  }

  function tick() {
    requestAnimationFrame(tick);
    if (document.hidden || !HQ3D.ok) return;
    frame++;
    const dt = Math.min(clock.getDelta(), 0.1);
    const T = clock.getElapsedTime();
    emaDt = emaDt * 0.95 + dt * 1000 * 0.05;
    if (!slow && emaDt > 27) { slow = true; dpr = 1; }               // degrade gracefully
    if (slow && frame % 2) return;                                   // 30 fps mode

    const w = Math.floor(innerWidth * dpr), h = Math.floor(innerHeight * dpr);
    const cv = renderer.domElement;
    if (cv.width !== w || cv.height !== h) renderer.setSize(w, h, false);

    renderer.setScissorTest(false);
    renderer.clear();
    renderer.setScissorTest(true);

    for (const rec of recs.values()) {
      const el = slotOf(rec);
      if (!el) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 24 || r.height < 24 || r.bottom < 0 || r.top > innerHeight) continue;

      // animate
      resetPose(rec.root);
      const active = !!rec.spec.active;
      let name = rec.base, t = T;
      if (rec.trans) {
        if (T < rec.trans.until) { name = rec.trans.name; t = T - rec.transT0; }
        else rec.trans = null;
      }
      (MOODS[name] || MOODS.idle)(rec.P, t, T, !!rec.spec.hero, rec.trans && rec.trans.opts);
      if (rec.P.cape) rot(rec.P.cape, Math.sin(T * 1.9 + rec.P.seed) * 0.07 + 0.06, 0, 0);
      rec.root.rotation.y += Math.sin(T * 0.4 + rec.P.seed) * 0.07;  // gentle turn, always

      // sparks for celebratory moods
      const sparky = name === "near" || name === "victory" || (name === "gain" && rec.trans && rec.trans.opts.big);
      rec.sparks.visible = sparky;
      if (sparky) {
        const a = rec.sparks.geometry.attributes.position, seed = rec.sparks.userData.seed;
        for (let i = 0; i < a.count; i++) {
          let y = a.getY(i) + dt * (0.6 + (seed[i] % 1));
          if (y > 2.4) y = 0;
          a.setY(i, y);
          a.setX(i, Math.sin(T * 1.5 + seed[i]) * 0.8);
        }
        a.needsUpdate = true;
        rec.sparks.material.opacity = 0.55 + Math.sin(T * 6) * 0.35;
      }

      // active spotlight: brighter light + camera dolly-in
      rec.sun.intensity = active ? 1.5 : 0.95;
      rec.rim.intensity = active ? 0.8 : 0.15;
      rec.zoom += ((active ? 3.9 : 4.6) - rec.zoom) * Math.min(dt * 4, 1);
      rec.cam.position.z = rec.zoom;
      rec.cam.aspect = r.width / r.height;
      rec.cam.updateProjectionMatrix();

      // draw into this slot's rectangle
      const x = r.left * dpr, y = h - r.bottom * dpr, vw = r.width * dpr, vh = r.height * dpr;
      renderer.setViewport(x, y, vw, vh);
      renderer.setScissor(x, y, vw, vh);
      renderer.render(rec.scene, rec.cam);
    }
  }

  HQ3D.ok = true;
  document.body.classList.add("has3d");
  if (typeof window.onHQ3DReady === "function") { try { window.onHQ3DReady(); } catch (e) {} }
  requestAnimationFrame(tick);
}
