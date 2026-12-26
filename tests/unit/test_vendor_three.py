"""Unit tests for static server MIME types, vendored Three.js ES modules, and core purity."""

from __future__ import annotations

from pathlib import Path
import re
from urllib.request import urlopen

from conftest import eval_js


def test_serve_py_headers_and_favicon_204(base_url: str) -> None:
    with urlopen(f"{base_url}/vendor/three/three.module.js") as resp:
        assert resp.status == 200
        assert "application/javascript" in resp.headers.get("Content-Type", "")
        assert "no-store" in resp.headers.get("Cache-Control", "")

    with urlopen(f"{base_url}/samples/screenshot-2d.json") as resp:
        assert resp.status == 200
        assert "application/json" in resp.headers.get("Content-Type", "")

    with urlopen(f"{base_url}/favicon.ico") as resp:
        assert resp.status == 204


def test_vendored_three_and_orbit_controls_import_and_webgl(js_page) -> None:
    result = eval_js(
        js_page,
        """
        const THREE = await import('/vendor/three/three.module.js');
        const { OrbitControls } = await import('/vendor/three/OrbitControls.js');
        const canvas = document.createElement('canvas');
        const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
        camera.position.set(0, 0, 5);
        const controls = new OrbitControls(camera, canvas);
        renderer.render(scene, camera);
        const info = {
            revision: THREE.REVISION,
            hasWebGL: Boolean(renderer.getContext()),
            hasOrbitControls: typeof OrbitControls === 'function',
            controlsEnabled: controls.enabled,
        };
        controls.dispose();
        renderer.dispose();
        return info;
        """,
    )
    assert result["revision"] == "187"
    assert result["hasWebGL"] is True
    assert result["hasOrbitControls"] is True
    assert result["controlsEnabled"] is True


def test_core_modules_have_no_dom_or_three_dependencies(js_page, project_root: Path) -> None:
    core_dir = project_root / "src" / "core"
    js_files = sorted(core_dir.glob("*.js"))
    assert len(js_files) == 6

    forbidden_patterns = [
        re.compile(r"\bwindow\b"),
        re.compile(r"(?<!\.)\bdocument\s*\."),
        re.compile(r"\bHTMLElement\b"),
        re.compile(r"\blocalStorage\b"),
        re.compile(r"['\"][^'\"]*three[^'\"]*['\"]"),
    ]
    for js_file in js_files:
        text = js_file.read_text(encoding="utf-8")
        for pattern in forbidden_patterns:
            match = pattern.search(text)
            assert match is None, f"Forbidden DOM/Three reference {pattern.pattern!r} in {js_file.name}: {match.group(0)}"

    # Runtime proof: all 5 core modules load and execute inside a DOM-less Web Worker
    worker_result = eval_js(
        js_page,
        """
        const workerCode = `
            (async () => {
                const m = await import(self.location.origin + '/src/core/model.js');
                const h = await import(self.location.origin + '/src/core/history.js');
                const c = await import(self.location.origin + '/src/core/connectors.js');
                const t = await import(self.location.origin + '/src/core/transforms.js');
                const col = await import(self.location.origin + '/src/core/collision.js');
                const snap = await import(self.location.origin + '/src/core/snapping.js');
                let doc = m.createDocument();
                doc = m.createBox(doc, { id: 'w1', text: 'WorkerBox', x: 0, y: 0 });
                const d3 = t.convert2DTo3D(doc);
                const sq = col.attemptSquash3DTo2D(d3);
                const hist = h.createHistory(doc);
                const snapRes = snap.snapMoveRect(snap.makeRect('w1', 13, 27, 100, 60), []);
                self.postMessage({
                    hasDocumentGlobal: typeof document !== 'undefined',
                    hasWindowGlobal: typeof window !== 'undefined',
                    squashOk: sq.ok,
                    histSize: hist.size,
                    hasConnectorFn: typeof c.computeAllConnectors2D === 'function',
                    hasSnapFn: typeof snapRes.du === 'number',
                });
            })().catch((err) => self.postMessage({ error: String(err) }));
        `;
        const blob = new Blob([workerCode], { type: 'application/javascript' });
        const url = URL.createObjectURL(blob);
        try {
            return await new Promise((resolve, reject) => {
                const w = new Worker(url, { type: 'module' });
                w.onmessage = (e) => {
                    w.terminate();
                    resolve(e.data);
                };
                w.onerror = (e) => {
                    w.terminate();
                    reject(new Error(e.message || 'Worker error'));
                };
            });
        } finally {
            URL.revokeObjectURL(url);
        }
        """,
    )
    assert "error" not in worker_result, worker_result
    assert worker_result["hasDocumentGlobal"] is False
    assert worker_result["hasWindowGlobal"] is False
    assert worker_result["squashOk"] is True
    assert worker_result["histSize"] == 1
    assert worker_result["hasConnectorFn"] is True
    assert worker_result["hasSnapFn"] is True
