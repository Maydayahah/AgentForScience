// Real WebKit (WKWebView) runtime probe for generated visualization artifacts.
// Usage: swift scripts/webkit_render_probe.swift <html_path> <json_out> [width height]
// Loads the artifact in an offscreen WKWebView, captures JavaScript runtime errors at
// document start, then reports whether the visualization actually drew anything.
import Foundation
import AppKit
import WebKit

let args = CommandLine.arguments
guard args.count >= 3 else {
    fputs("usage: webkit_render_probe.swift <html_path> <json_out> [width height]\n", stderr)
    exit(1)
}
let htmlPath = args[1]
let jsonOut = args[2]
let width = args.count >= 5 ? (Double(args[3]) ?? 1280) : 1280
let height = args.count >= 5 ? (Double(args[4]) ?? 860) : 860

guard let html = try? String(contentsOfFile: htmlPath, encoding: .utf8) else {
    fputs("cannot read html path\n", stderr)
    exit(2)
}

let jsCollect = """
JSON.stringify((function(){
  var errs = (window.__sciflowErrors || []).slice();
  var svgs = document.querySelectorAll('svg');
  var svgChildren = 0;
  svgs.forEach(function(s){ svgChildren += s.querySelectorAll('*').length; });
  var marks = document.querySelectorAll('svg circle, svg rect, svg path, svg line, svg polygon, svg polyline, svg ellipse, svg text, canvas').length;
  var bodyText = ((document.body && document.body.innerText) || '').trim();
  return {
    errors: errs,
    root_present: !!document.getElementById('sciflow-visual'),
    svg_count: svgs.length,
    svg_child_elements: svgChildren,
    mark_count: marks,
    canvas_count: document.querySelectorAll('canvas').length,
    body_text_len: bodyText.length,
    title: document.title || ''
  };
})())
"""

final class Probe: NSObject, WKNavigationDelegate {
    let web: WKWebView
    let window: NSWindow
    var finished = false

    override init() {
        let frame = NSRect(x: 0, y: 0, width: width, height: height)
        let cfg = WKWebViewConfiguration()
        let uc = WKUserContentController()
        let capture = """
        window.__sciflowErrors = [];
        window.addEventListener('error', function(e){
          var err = e && e.error;
          var detail = '';
          if (err) { detail = (err.stack || (err.name ? err.name + ': ' : '') + (err.message || String(err))); }
          var msg = (e && e.message) ? e.message : String(err || 'error');
          var where = (e && e.lineno) ? (' @line ' + e.lineno) : '';
          var full = String(msg) + where;
          if (detail && full.indexOf(detail) < 0) { full += ' | ' + String(detail).slice(0, 400); }
          window.__sciflowErrors.push(full);
        });
        window.addEventListener('unhandledrejection', function(e){
          window.__sciflowErrors.push('unhandledrejection: ' + String(e && e.reason));
        });
        """
        uc.addUserScript(WKUserScript(source: capture, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        cfg.userContentController = uc
        self.web = WKWebView(frame: frame, configuration: cfg)
        self.window = NSWindow(contentRect: frame, styleMask: [.titled, .closable], backing: .buffered, defer: false)
        super.init()
        self.web.navigationDelegate = self
        self.window.contentView = self.web
        self.window.orderFrontRegardless()
    }

    func start(_ content: String) {
        // Non-opaque synthetic origin so inline-script exceptions keep their real message
        // (file:// origins are masked by WebKit as "Script error."); CSP default-src 'none' blocks network.
        web.loadHTMLString(content, baseURL: URL(string: "https://sciflow.local/"))
    }

    func finish(_ evidence: [String: Any]) {
        if finished { return }
        finished = true
        if let data = try? JSONSerialization.data(withJSONObject: evidence, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: URL(fileURLWithPath: jsonOut))
        }
        exit(0)
    }

    func collect() {
        web.evaluateJavaScript(jsCollect) { result, error in
            var evidence: [String: Any] = ["engine": "WebKit WKWebView (macOS)"]
            if let error = error {
                evidence["probe_error"] = error.localizedDescription
            }
            if let str = result as? String, let data = str.data(using: .utf8),
               let parsed = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                for (k, v) in parsed { evidence[k] = v }
            } else {
                evidence["raw"] = String(describing: result)
            }
            self.finish(evidence)
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in self?.collect() }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        finish(["provider_error": error.localizedDescription])
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        finish(["provider_error": error.localizedDescription])
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let probe = Probe()
probe.start(html)
DispatchQueue.main.asyncAfter(deadline: .now() + 20) {
    probe.finish(["provider_error": "probe timed out"])
}
app.run()
