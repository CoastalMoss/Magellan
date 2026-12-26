from __future__ import annotations

import pytest
from playwright.sync_api import Page


@pytest.mark.harness_smoke
def test_edge_swiftshader_webgl_smoke(page: Page) -> None:
    """Verify Microsoft Edge + SwiftShader software WebGL renders and reads back pixels cleanly."""
    html = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>WebGL Smoke</title></head>
<body>
  <canvas id="gl" width="200" height="200"></canvas>
  <script>
    const canvas = document.getElementById('gl');
    const gl = canvas.getContext('webgl2') || canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
    window.__smoke = { hasContext: Boolean(gl), renderer: '', unmaskedRenderer: '', pixel: null };
    if (gl) {
      gl.viewport(0, 0, 200, 200);
      gl.clearColor(0.2, 0.6, 0.9, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      const px = new Uint8Array(4);
      gl.readPixels(100, 100, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      window.__smoke.renderer = String(gl.getParameter(gl.RENDERER));
      const dbg = gl.getExtension('WEBGL_debug_renderer_info');
      window.__smoke.unmaskedRenderer = dbg ? String(gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL)) : '';
      window.__smoke.pixel = Array.from(px);
    }
  </script>
</body>
</html>"""
    page.set_content(html, wait_until="load")
    result = page.evaluate("() => window.__smoke")
    assert result["hasContext"] is True, "Expected active WebGL context under SwiftShader"
    pixel = result["pixel"]
    assert pixel is not None and len(pixel) == 4
    expected = [51, 153, 230, 255]
    for got, exp in zip(pixel, expected):
        assert abs(got - exp) <= 2, f"Unexpected readPixels RGBA {pixel} vs {expected}"
    combined = f"{result['renderer']} {result['unmaskedRenderer']}".lower()
    assert len(result["renderer"].strip()) > 0
    assert (
        ("swiftshader" in combined)
        or ("angle" in combined)
        or ("google" in combined)
        or ("webkit webgl" in combined)
    ), f"Unexpected WebGL renderer info: {result!r}"
