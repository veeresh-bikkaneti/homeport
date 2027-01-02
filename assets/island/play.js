// Plays assets/island/island.glb on the Homeport page. The shell calls playIsland.
// Bundled to agl/ui/homeport_web/scene/island-view.js so the page has no bare imports.
// The scene owns its own failures: WebGL or a missing model logs one warning line, never a
// throw into the shell. Under reduced motion the animation loop parks itself, but a resize
// still repaints, and a later motion-on toggle starts the loop again.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const MODEL = "models/island.glb";

function motionOff() {
  const mode = document.documentElement.getAttribute("data-motion");
  if (mode === "off") return true;
  if (mode === "on") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function playIsland(canvas) {
  if (!(canvas instanceof HTMLCanvasElement)) return;
  if (canvas.dataset.islandReady === "yes") return;
  canvas.dataset.islandReady = "yes";

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  } catch (error) {
    console.warn("Island view needs WebGL, which this browser or machine will not provide.");
    return null;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  // The sky is the page's --sky1 token, so it goes dark when the page does.
  const sky = () => new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue("--sky1").trim() || "#d3e5de");
  scene.background = sky();
  const camera = new THREE.PerspectiveCamera(32, 1, 0.05, 200);
  const hemi = new THREE.HemisphereLight(0xfff6e4, 0x46958a, 1.1);
  const sun = new THREE.DirectionalLight(0xfff1d0, 2.2);
  sun.position.set(4, 8, 6);
  scene.add(hemi, sun);

  const clock = new THREE.Clock();
  let mixer = null;
  let running = false; // true only while a requestAnimationFrame callback is pending
  let loaded = false;

  // The island sits on one screen of the page. On the others it has no size, so drawing it would be wasted work.
  function hidden() {
    return !canvas.clientWidth;
  }

  function fit() {
    const w = canvas.clientWidth || 720;
    const h = canvas.clientHeight || 360;
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(1, h);
    camera.updateProjectionMatrix();
    // setSize clears the canvas, so when the loop is parked (reduced motion) one frame
    // is drawn here, or a resize would leave the island blank.
    if (!running) renderer.render(scene, camera);
  }

  function frame(root) {
    const box = new THREE.Box3().setFromObject(root);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const radius = Math.max(size.x, size.y, size.z, 0.1) * 0.7;
    camera.position.set(center.x + radius * 0.2, center.y + radius * 0.45, center.z + radius * 2.2);
    camera.lookAt(center);
    camera.near = Math.max(0.01, radius / 80);
    camera.far = radius * 30;
    camera.updateProjectionMatrix();
  }

  function draw() {
    running = true;
    const off = motionOff() || hidden() || document.hidden;
    if (mixer && !off) mixer.update(clock.getDelta());
    renderer.render(scene, camera);
    if (off) {
      running = false;
      return;
    }
    requestAnimationFrame(() => {
      running = false;
      draw();
    });
  }

  // A later motion-on toggle (the settings snapshot can flip data-motion at any time)
  // restarts the parked loop. The scene owns this, so the shell never re-mounts it.
  function resume() {
    if (loaded && !running && !motionOff() && !hidden() && !document.hidden) draw();
  }
  function repaint() {
    scene.background = sky();
    if (!running) renderer.render(scene, camera);
  }
  document.addEventListener("visibilitychange", resume);
  new MutationObserver(resume).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-motion"],
  });
  new MutationObserver(repaint).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme"],
  });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", repaint);
  window.matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", resume);

  // Showing the screen again changes the canvas size, which restarts the loop.
  new ResizeObserver(() => {
    fit();
    resume();
  }).observe(canvas);
  fit();
  const loader = new GLTFLoader();
  loader.load(
    MODEL,
    (gltf) => {
      const root = gltf.scene;
      scene.add(root);
      frame(root);
      const clip = gltf.animations && gltf.animations[0];
      if (clip) {
        mixer = new THREE.AnimationMixer(root);
        mixer.clipAction(clip).play();
        if (motionOff()) mixer.setTime(0);
      }
      loaded = true;
      draw();
    },
    undefined,
    () => console.warn("Island view could not load models/island.glb, so the shore stays dark."),
  );
}
