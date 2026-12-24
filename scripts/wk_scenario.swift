// Real WebKit (WKWebView) scenario driver for the SciFlow conversational workspace.
// Usage: swift scripts/wk_scenario.swift <url> <scenario.json> <results.json>
// Scenario format: JSON array of steps:
//   {"op":"sleep","seconds":0.5}
//   {"op":"eval","js":"...","name":"probe"}              (return JSON.stringify(...) recommended)
//   {"op":"waitFor","js":"...","timeout":30,"interval":0.4,"name":"x"}
//   {"op":"snapshot","path":"artifacts/evidence/ux/a.png"}
import Foundation
import AppKit
import WebKit

final class ScenarioRunner: NSObject, WKNavigationDelegate {
    let web: WKWebView
    let window: NSWindow
    let steps: [[String: Any]]
    let resultsPath: String
    let workDir: String
    var results: [[String: Any]] = []
    var index = 0

    init(url: URL, steps: [[String: Any]], resultsPath: String, workDir: String, width: CGFloat = 1440, height: CGFloat = 900) {
        self.steps = steps
        self.resultsPath = resultsPath
        self.workDir = workDir
        let frame = NSRect(x: 0, y: 0, width: width, height: height)
        self.web = WKWebView(frame: frame)
        self.window = NSWindow(contentRect: frame, styleMask: [.titled, .closable], backing: .buffered, defer: false)
        super.init()
        self.web.navigationDelegate = self
        self.window.contentView = self.web
        self.window.orderFrontRegardless()
        self.web.load(URLRequest(url: url))
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { [weak self] in
            self?.runNext()
        }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        record(["op": "navigation", "ok": false, "error": error.localizedDescription])
        finish()
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        record(["op": "navigation", "ok": false, "error": error.localizedDescription])
        finish()
    }

    func record(_ entry: [String: Any]) { results.append(entry) }

    func writeResults() {
        if let data = try? JSONSerialization.data(withJSONObject: ["url": web.url?.absoluteString ?? "", "results": results], options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: URL(fileURLWithPath: resultsPath))
        }
    }

    func finish() {
        writeResults()
        exit(0)
    }

    func after(_ seconds: Double, _ block: @escaping () -> Void) {
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds, execute: block)
    }

    func runNext() {
        guard index < steps.count else { finish(); return }
        let step = steps[index]
        index += 1
        let op = step["op"] as? String ?? ""
        let name = step["name"] as? String ?? "step\(index)"
        switch op {
        case "sleep":
            after((step["seconds"] as? Double) ?? 0.3) { self.runNext() }
        case "wait":
            after((step["seconds"] as? Double) ?? 1.0) { self.runNext() }
        case "eval":
            let js = step["js"] as? String ?? ""
            web.evaluateJavaScript(js) { result, error in
                var entry: [String: Any] = ["op": "eval", "name": name, "ok": error == nil]
                if let error = error { entry["error"] = error.localizedDescription }
                if let result = result { entry["value"] = "\(result)" }
                self.record(entry)
                self.writeResults()
                self.runNext()
            }
        case "waitFor":
            let js = step["js"] as? String ?? ""
            let timeout = (step["timeout"] as? Double) ?? 20
            let interval = (step["interval"] as? Double) ?? 0.4
            let deadline = Date().addingTimeInterval(timeout)
            func poll() {
                self.web.evaluateJavaScript(js) { result, _ in
                    var truthy = false
                    if let num = result as? NSNumber { truthy = num.boolValue }
                    else if let str = result as? String { truthy = !str.isEmpty }
                    if truthy {
                        self.record(["op": "waitFor", "name": name, "ok": true, "value": "\(result ?? "")"])
                        self.writeResults()
                        self.runNext()
                    } else if Date() < deadline {
                        self.after(interval) { poll() }
                    } else {
                        self.record(["op": "waitFor", "name": name, "ok": false, "error": "timeout", "value": "\(result ?? "")"])
                        self.writeResults()
                        self.runNext()
                    }
                }
            }
            poll()
        case "snapshot":
            let rel = step["path"] as? String ?? "snapshot.png"
            let full = rel.hasPrefix("/") ? rel : (workDir + "/" + rel)
            let cfg = WKSnapshotConfiguration()
            web.takeSnapshot(with: cfg) { image, error in
                var entry: [String: Any] = ["op": "snapshot", "path": rel, "ok": false]
                if let image = image,
                   let tiff = image.tiffRepresentation,
                   let bmp = NSBitmapImageRep(data: tiff),
                   let png = bmp.representation(using: .png, properties: [:]) {
                    let url = URL(fileURLWithPath: full)
                    try? FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
                    try? png.write(to: url)
                    entry["ok"] = true
                    entry["bytes"] = png.count
                } else {
                    entry["error"] = error?.localizedDescription ?? "nil image"
                }
                self.record(entry)
                self.writeResults()
                self.runNext()
            }
        default:
            record(["op": op, "ok": false, "error": "unknown op"])
            runNext()
        }
    }
}

let args = CommandLine.arguments
guard args.count >= 4 else {
    fputs("usage: swift scripts/wk_scenario.swift <url> <scenario.json> <results.json> [width] [height]\n", stderr)
    exit(1)
}
let url = URL(string: args[1])!
let stepsData = try! Data(contentsOf: URL(fileURLWithPath: args[2]))
let steps = try! JSONSerialization.jsonObject(with: stepsData) as! [[String: Any]]
let resultsPath = args[3]
let workDir = FileManager.default.currentDirectoryPath
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let width = args.count > 4 ? (Double(args[4]) ?? 1440) : 1440
let height = args.count > 5 ? (Double(args[5]) ?? 900) : 900
let runner = ScenarioRunner(url: url, steps: steps, resultsPath: resultsPath, workDir: workDir, width: CGFloat(width), height: CGFloat(height))
app.run()
