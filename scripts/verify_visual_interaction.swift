// Real WebKit (WKWebView) interaction verifier for generated visualization artifacts.
// Usage: swift scripts/verify_visual_interaction.swift <html_path> <png_out> <json_out> <run_id>
import Foundation
import AppKit
import WebKit

final class Verifier: NSObject, WKNavigationDelegate {
    let htmlPath: String
    let pngOut: String
    let jsonOut: String
    let runId: String
    let web: WKWebView
    var onLoaded: (() -> Void)?

    init(htmlPath: String, pngOut: String, jsonOut: String, runId: String) {
        self.htmlPath = htmlPath
        self.pngOut = pngOut
        self.jsonOut = jsonOut
        self.runId = runId
        let frame = NSRect(x: 0, y: 0, width: 1280, height: 860)
        self.web = WKWebView(frame: frame)
        super.init()
        self.web.navigationDelegate = self
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { [weak self] in
            self?.onLoaded?()
        }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        print("NAV_FAIL: \(error.localizedDescription)")
        exit(2)
    }
}

let args = CommandLine.arguments
guard args.count >= 5 else {
    fputs("usage: verify_visual_interaction.swift <html> <png> <json> <run_id>\n", stderr)
    exit(1)
}
let htmlPath = args[1]
let pngOut = args[2]
let jsonOut = args[3]
let runId = args[4]

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let verifier = Verifier(htmlPath: htmlPath, pngOut: pngOut, jsonOut: jsonOut, runId: runId)
let window = NSWindow(contentRect: verifier.web.frame, styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.contentView = verifier.web
window.orderFrontRegardless()

let jsProbe = """
(() => {
  const q = s => Array.from(document.querySelectorAll(s));
  const txt = el => (el ? (el.textContent || '').trim().slice(0, 300) : '');
  const visible = el => !!el && getComputedStyle(el).display !== 'none' && getComputedStyle(el).visibility !== 'hidden' && Number(getComputedStyle(el).opacity || 1) > 0;
  const interactive = q('button,select,input,[role=button],.chip,[onclick],[onmouseover],[onmousemove],[onchange]');
  const marks = q('svg circle.node, svg .node, svg rect.bar, svg rect.hit, svg rect.cell, svg .bar rect, svg path.bar, svg circle, svg rect, svg ellipse, svg polygon, svg path.link, .bar, .node, .mark, .cell')
    .filter(e => !e.matches('.domain, .axis, .grid, .axis *, .grid *') && !e.closest('.axis, .grid'));
  const tooltips = q('[id*=tip], [class*=tip], .tip, [role=tooltip]')
    .concat(q('#sciflow-visual div, #sciflow-visual span').filter(e => {
      const st = e.getAttribute('style') || '';
      const cs = getComputedStyle(e);
      return st.split(' ').join('').toLowerCase().indexOf('position:absolute') >= 0 && cs.pointerEvents === 'none';
    }));
  const before = {
    title: document.title || '',
    root_present: !!document.getElementById('sciflow-visual'),
    interactive_count: interactive.length,
    mark_count: marks.length,
    tooltip_candidates: tooltips.length,
    body_text_len: (document.body.textContent || '').trim().length,
    svg_count: q('svg').length,
    script_count: q('script').length,
    external_urls: q('script[src], link[href], img[src]').map(e => e.getAttribute('src') || e.getAttribute('href')).filter(Boolean)
  };
  const events = [];
  let tooltip_after_hover = '';
  let hover_target = '';
  const state_before = q('.chip.on,.dim,.selected,.active').map(e => e.tagName.toLowerCase() + '.' + (e.getAttribute('class') || '')).join('|');
  const tip_opacity_before = tooltips.map(t => Number(getComputedStyle(t).opacity || 1));
  // Dispatch genuine DOM mouse events on the first data mark (or interactive control)
  const nodeMarks = q('svg circle.node, svg circle, svg .node, svg rect.bar, svg rect.hit, svg rect.cell, svg .bar rect, svg path.bar, svg rect, svg ellipse, svg polygon');
  const hoverTarget = nodeMarks.find(visible) || marks.find(visible) || interactive.find(visible);
  if (hoverTarget) {
    const r = hoverTarget.getBoundingClientRect();
    hover_target = hoverTarget.tagName.toLowerCase() + (hoverTarget.id ? '#' + hoverTarget.id : '') + (hoverTarget.getAttribute('class') ? '.' + hoverTarget.getAttribute('class').split(' ').join('.') : '');
    for (const type of ['mouseover', 'mousemove', 'mouseenter']) {
      hoverTarget.dispatchEvent(new MouseEvent(type, {bubbles: true, cancelable: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2}));
      events.push('dispatch:' + type + ':' + hover_target);
    }
    tooltip_after_hover = tooltips.map(txt).find(t => t.length > 0) || '';
  }
  // Dispatch genuine click/change on the first interactive control
  let control_after_click = '';
  const control = q('button,select,input,[role=button],.chip,[onclick],[onchange]').find(visible);
  if (control) {
    for (const type of ['click', 'change', 'input']) {
      control.dispatchEvent(new MouseEvent(type, {bubbles: true, cancelable: true}));
      events.push('dispatch:' + type + ':' + control.tagName.toLowerCase() + (control.getAttribute('class') ? '.' + control.getAttribute('class').split(' ').join('.') : ''));
    }
    control_after_click = document.body.innerText.slice(0, 600);
  }
  const tip_opacity_after = tooltips.map(t => Number(getComputedStyle(t).opacity || 1));
  const after = {
    mark_count: marks.length,
    body_text_len: (document.body.textContent || '').trim().length,
    tooltip_visible_text: tooltip_after_hover.slice(0, 300),
    tip_opacity_before: tip_opacity_before,
    tip_opacity_after: tip_opacity_after,
    dim_or_active_count: q('.dim,.on,.selected,.active').length,
    state_before: state_before,
    state_after: q('.chip.on,.dim,.selected,.active').map(e => e.tagName.toLowerCase() + '.' + (e.getAttribute('class') || '')).join('|'),
    body_after_click_prefix: control_after_click.slice(0, 300)
  };
  return JSON.stringify({
    engine: 'WebKit WKWebView (macOS)',
    url: location.href,
    csp: (document.querySelector('meta[http-equiv="Content-Security-Policy"]') || {}).content || '',
    before: before,
    after: after,
    events_dispatched: events,
    dom_changed: before.body_text_len !== after.body_text_len || before.mark_count !== after.mark_count || after.tooltip_visible_text.length > 0
  });
})()
"""

func writeJSON(_ obj: [String: Any], to path: String) {
    let data = try! JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted, .sortedKeys])
    try! data.write(to: URL(fileURLWithPath: path))
}

verifier.onLoaded = {
    verifier.web.evaluateJavaScript(jsProbe) { result, error in
        var evidence: [String: Any] = [
            "run_id": runId,
            "html_path": htmlPath,
            "verified_at_utc": ISO8601DateFormatter().string(from: Date()),
            "engine": "WebKit WKWebView (macOS)"
        ]
        if let error = error {
            evidence["js_error"] = error.localizedDescription
            evidence["interaction_pass"] = false
            writeJSON(evidence, to: jsonOut)
            exit(3)
        }
        if let str = result as? String, let data = str.data(using: .utf8),
           let parsed = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            for (k, v) in parsed { evidence[k] = v }
        } else {
            evidence["js_raw"] = String(describing: result)
        }
        let before = evidence["before"] as? [String: Any] ?? [:]
        let after = evidence["after"] as? [String: Any] ?? [:]
        let events = evidence["events_dispatched"] as? [String] ?? []
        let tipBefore = after["tip_opacity_before"] as? [Double] ?? []
        let tipAfter = after["tip_opacity_after"] as? [Double] ?? []
        let tipOpacityChanged = tipBefore.count == tipAfter.count && zip(tipBefore, tipAfter).contains { $0 != $1 }
        let stateChanged = (after["state_before"] as? String) != (after["state_after"] as? String)
        let pass = (before["root_present"] as? Bool == true)
            && (before["script_count"] as? Int ?? 0) > 0
            && (before["external_urls"] as? [String] ?? []).isEmpty
            && !events.isEmpty
            && ((after["tooltip_visible_text"] as? String)?.isEmpty == false || tipOpacityChanged || stateChanged || (evidence["dom_changed"] as? Bool == true))
        evidence["interaction_pass"] = pass

        verifier.web.takeSnapshot(with: nil) { image, snapErr in
            if let image = image,
               let tiff = image.tiffRepresentation,
               let bmp = NSBitmapImageRep(data: tiff),
               let png = bmp.representation(using: .png, properties: [:]) {
                try! png.write(to: URL(fileURLWithPath: pngOut))
                evidence["screenshot_path"] = pngOut
                evidence["screenshot_bytes"] = png.count
            } else {
                evidence["screenshot_error"] = snapErr?.localizedDescription ?? "nil image"
            }
            writeJSON(evidence, to: jsonOut)
            print("INTERACTION_PASS=\(pass) EVENTS=\(events.count) PNG=\(evidence["screenshot_bytes"] ?? 0)")
            exit(pass ? 0 : 4)
        }
    }
}

let url = URL(fileURLWithPath: htmlPath)
verifier.web.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
app.run()
