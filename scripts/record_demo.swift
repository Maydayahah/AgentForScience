// Deterministic local demo recorder for SciFlow.
// Renders a storyboard of real WebKit pages/slides at 1280x720, overlays captions,
// encodes H.264 video with AVAssetWriter, muxes per-scene TTS narration with
// AVFoundation (passthrough final export), and records exact scene timing.
//
// Usage: record_demo <storyboard.json>
// Storyboard schema (see scripts/build_demo_videos.py):
// {
//   "width": 1280, "height": 720, "content_height": 648, "caption_height": 72,
//   "fps": 10, "output": "docs/demo/x.mp4", "temp_dir": "/tmp/x",
//   "timeline_path": "/tmp/x/timeline.json",
//   "frames": [{"at": 2.0, "path": "docs/demo/frames/x_02.png"}],
//   "scenes": [{"id","duration","caption","kind","url"|"path"|"html","wait_for",
//               "settle","actions":[{"at":1.0,"js":"..."}],"audio":"/tmp/x/s01.aiff"}]
// }
import Foundation
import AppKit
import WebKit
import AVFoundation
import QuartzCore

struct ActionSpec {
    let at: Double
    let js: String
}

struct SceneSpec {
    let id: String
    let duration: Double
    let caption: String
    let kind: String
    let url: String?
    let path: String?
    let html: String?
    let waitFor: String?
    let settle: Double
    let actions: [ActionSpec]
    let audio: String?
    let framePath: String?
    let frameOffset: Double?
}

func parseJSON(_ path: String) -> [String: Any] {
    let data = try! Data(contentsOf: URL(fileURLWithPath: path))
    return try! JSONSerialization.jsonObject(with: data) as! [String: Any]
}

final class DemoRecorder: NSObject, WKNavigationDelegate {
    let width: Int = 1280
    let height: Int = 720
    let contentHeight: Int = 648
    let captionHeight: Int = 72
    let fps: Double = 10.0
    let scale: CGFloat = 2.0

    let outputURL: URL
    let tempDir: URL
    let timelinePath: String
    let tempVideoURL: URL
    let tempAudioM4A: URL
    let scenes: [SceneSpec]
    let frameRequests: [(Double, String)]

    let window: NSWindow
    let web: WKWebView

    var writer: AVAssetWriter?
    var videoInput: AVAssetWriterInput?
    var adaptor: AVAssetWriterInputPixelBufferAdaptor?
    var videoStarted = false
    var startUptime: Double = 0

    var sceneIndex: Int = -1
    var currentCaption: String = ""
    var currentLabel: String = "PROJECT 1 · SCIFLOW DEMO"
    var currentSceneId: String = ""
    var sceneStartMedia: Double = 0
    var timeline: [[String: Any]] = []
    var sceneWorkItems: [DispatchWorkItem] = []
    var actionWorkItems: [DispatchWorkItem] = []
    var pendingLoad = false
    var sceneReadyToken = 0
    var finished = false
    var finalExportStarted = false
    var lastCGImage: CGImage?
    var lastTimestamp: Double = -1
    var captureBusy = false
    var captureCount = 0
    var totalDuration: Double = 0
    var writerQueue = DispatchQueue(label: "sciflow.demo.recorder")

    init(storyboard: [String: Any]) {
        self.outputURL = URL(fileURLWithPath: storyboard["output"] as! String)
        self.tempDir = URL(fileURLWithPath: storyboard["temp_dir"] as! String)
        self.timelinePath = storyboard["timeline_path"] as! String
        self.tempVideoURL = tempDir.appendingPathComponent("video_only.mp4")
        self.tempAudioM4A = tempDir.appendingPathComponent("narration.m4a")
        if let label = storyboard["label"] as? String { self.currentLabel = label }

        var parsed: [SceneSpec] = []
        for raw in storyboard["scenes"] as! [[String: Any]] {
            var acts: [ActionSpec] = []
            for a in raw["actions"] as? [[String: Any]] ?? [] {
                acts.append(ActionSpec(at: a["at"] as? Double ?? 0, js: a["js"] as? String ?? ""))
            }
            parsed.append(SceneSpec(
                id: raw["id"] as? String ?? "scene",
                duration: raw["duration"] as? Double ?? 5.0,
                caption: raw["caption"] as? String ?? "",
                kind: raw["kind"] as? String ?? "url",
                url: raw["url"] as? String,
                path: raw["path"] as? String,
                html: raw["html"] as? String,
                waitFor: raw["wait_for"] as? String,
                settle: raw["settle"] as? Double ?? 0.6,
                actions: acts,
                audio: raw["audio"] as? String,
                framePath: raw["frame_path"] as? String,
                frameOffset: raw["frame_offset"] as? Double
            ))
        }
        self.scenes = parsed
        var reqs: [(Double, String)] = []
        for f in storyboard["frames"] as? [[String: Any]] ?? [] {
            reqs.append((f["at"] as? Double ?? 0, f["path"] as? String ?? ""))
        }
        self.frameRequests = reqs

        self.window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1280, height: 648),
            styleMask: [.borderless], backing: .buffered, defer: false
        )
        let config = WKWebViewConfiguration()
        config.preferences.setValue(true, forKey: "developerExtrasEnabled")
        self.web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1280, height: 648), configuration: config)
        super.init()
        self.window.contentView = self.web
        self.window.orderFrontRegardless()
        self.web.navigationDelegate = self
        try? FileManager.default.createDirectory(at: tempDir, withIntermediateDirectories: true)
        try? FileManager.default.removeItem(at: tempVideoURL)
        try? FileManager.default.removeItem(at: tempAudioM4A)
        self.totalDuration = parsed.reduce(0) { $0 + $1.duration }
    }

    func elapsed() -> Double {
        return ProcessInfo.processInfo.systemUptime - startUptime
    }

    func log(_ msg: String) {
        FileHandle.standardError.write(("[record_demo] " + msg + "\n").data(using: .utf8)!)
    }

    // MARK: - WebKit loading

    func start() {
        loadScene(0)
        // safety timeout for the whole recording (total duration + generous load budget)
        let limit = totalDuration + Double(scenes.count) * 15.0 + 90.0
        DispatchQueue.main.asyncAfter(deadline: .now() + limit) { [weak self] in
            guard let self = self else { return }
            if !self.finished {
                self.log("WATCHDOG timeout after \(limit)s; finishing")
                self.finishRecording(reason: "watchdog")
            }
        }
    }

    func loadScene(_ idx: Int) {
        if idx >= scenes.count {
            finishRecording(reason: "end")
            return
        }
        for w in actionWorkItems { w.cancel() }
        actionWorkItems.removeAll()
        for w in sceneWorkItems { w.cancel() }
        sceneWorkItems.removeAll()
        sceneIndex = idx
        sceneReadyToken += 1
        let token = sceneReadyToken
        let sc = scenes[idx]
        pendingLoad = true
        log("load scene \(idx) \(sc.id) kind=\(sc.kind)")

        switch sc.kind {
        case "url":
            let u = URL(string: sc.url!)!
            web.load(URLRequest(url: u))
        case "file":
            let fileURL = URL(fileURLWithPath: sc.path!)
            let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
            web.loadFileURL(fileURL, allowingReadAccessTo: root)
        case "html":
            web.loadHTMLString(sc.html ?? "", baseURL: nil)
        default:
            log("unknown scene kind \(sc.kind)")
            finishRecording(reason: "bad kind")
        }
        // load timeout
        DispatchQueue.main.asyncAfter(deadline: .now() + 20.0) { [weak self] in
            guard let self = self else { return }
            if self.sceneReadyToken == token && self.pendingLoad {
                self.log("load timeout for scene \(idx); activating anyway")
                self.pendingLoad = false
                self.afterNavigationReady(idx: idx, token: token, loaded: false)
            }
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard pendingLoad, sceneIndex >= 0 else { return }
        let idx = sceneIndex
        let token = sceneReadyToken
        pendingLoad = false
        afterNavigationReady(idx: idx, token: token, loaded: true)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        guard pendingLoad else { return }
        log("didFail: \(error.localizedDescription)")
        pendingLoad = false
        let idx = sceneIndex
        afterNavigationReady(idx: idx, token: sceneReadyToken, loaded: false)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        guard pendingLoad else { return }
        log("didFailProvisional: \(error.localizedDescription)")
        pendingLoad = false
        let idx = sceneIndex
        afterNavigationReady(idx: idx, token: sceneReadyToken, loaded: false)
    }

    func afterNavigationReady(idx: Int, token: Int, loaded: Bool) {
        let sc = scenes[idx]
        if loaded, let cond = sc.waitFor, !cond.isEmpty {
            let deadline = Date().addingTimeInterval(12.0)
            func poll() {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { [weak self] in
                    guard let self = self else { return }
                    if self.sceneReadyToken != token || self.sceneIndex != idx { return }
                    self.web.evaluateJavaScript(cond) { result, _ in
                        var truthy = false
                        if let n = result as? NSNumber { truthy = n.boolValue }
                        else if let s = result as? String { truthy = !s.isEmpty && s != "false" && s != "null" && s != "0" }
                        else if result != nil { truthy = true }
                        if truthy || Date() >= deadline {
                            if !truthy { self.log("waitFor timeout scene \(idx): \(cond)") }
                            self.afterSettle(idx: idx, token: token, loaded: loaded)
                        } else {
                            poll()
                        }
                    }
                }
            }
            poll()
        } else {
            afterSettle(idx: idx, token: token, loaded: loaded)
        }
    }

    func afterSettle(idx: Int, token: Int, loaded: Bool) {
        let delay = scenes[idx].settle
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self = self else { return }
            guard self.sceneReadyToken == token && self.sceneIndex == idx else { return }
            self.activateScene(idx, loaded: loaded)
        }
    }

    // MARK: - Scene timeline

    func activateScene(_ idx: Int, loaded: Bool) {
        let sc = scenes[idx]
        if !videoStarted {
            startWriter()
            startUptime = ProcessInfo.processInfo.systemUptime
            startCaptureLoop()
            videoStarted = true
        }
        sceneStartMedia = elapsed()
        currentCaption = sc.caption
        currentSceneId = sc.id
        timeline.append([
            "id": sc.id,
            "start": sceneStartMedia,
            "planned_duration": sc.duration,
            "loaded": loaded
        ])
        log(String(format: "scene %d %@ start=%.2fs dur=%.2fs", idx, sc.id, sceneStartMedia, sc.duration))

        for act in sc.actions {
            let delay = max(0.0, sceneStartMedia + act.at - elapsed())
            let item = DispatchWorkItem { [weak self] in
                self?.web.evaluateJavaScript(act.js) { _, err in
                    if let e = err { self?.log("action js error scene \(sc.id) at \(act.at): \(e.localizedDescription)") }
                }
            }
            actionWorkItems.append(item)
            DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: item)
        }

        let endDelay = max(0.0, sceneStartMedia + sc.duration - elapsed())
        let endItem = DispatchWorkItem { [weak self] in
            guard let self = self, !self.finished else { return }
            if let last = self.timeline.indices.last { self.timeline[last]["end"] = self.elapsed() }
            self.loadScene(idx + 1)
        }
        sceneWorkItems.append(endItem)
        DispatchQueue.main.asyncAfter(deadline: .now() + endDelay, execute: endItem)
    }

    // MARK: - AVAssetWriter

    func startWriter() {
        do {
            try FileManager.default.removeItem(at: tempVideoURL)
        } catch {}
        writer = try? AVAssetWriter(outputURL: tempVideoURL, fileType: .mp4)
        guard let writer = writer else { log("cannot create writer"); exit(2) }
        let settings: [String: Any] = [
            AVVideoCodecKey: AVVideoCodecType.h264,
            AVVideoWidthKey: width,
            AVVideoHeightKey: height,
            AVVideoCompressionPropertiesKey: [
                AVVideoAverageBitRateKey: 1_600_000,
                AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
                AVVideoMaxKeyFrameIntervalKey: 20,
                AVVideoExpectedSourceFrameRateKey: Int(fps)
            ]
        ]
        let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
        input.expectsMediaDataInRealTime = true
        let attrs: [String: Any] = [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
            kCVPixelBufferWidthKey as String: width,
            kCVPixelBufferHeightKey as String: height
        ]
        let ad = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: attrs)
        if writer.canAdd(input) { writer.add(input) }
        writer.startWriting()
        writer.startSession(atSourceTime: .zero)
        self.videoInput = input
        self.adaptor = ad
        log("writer started \(tempVideoURL.path)")
    }

    func startCaptureLoop() {
        let interval = 1.0 / fps
        func tick() {
            if finished { return }
            let now = elapsed()
            let nextSlot = floor(now * fps + 0.0001) / fps
            // snapshot now and schedule next slot
            captureOnce()
            let after = max(0.0, nextSlot + interval - elapsed())
            DispatchQueue.main.asyncAfter(deadline: .now() + after) { tick() }
        }
        tick()
    }

    func captureOnce() {
        if finished { return }
        if captureBusy { return }
        captureBusy = true
        let cfg = WKSnapshotConfiguration()
        cfg.rect = NSRect(x: 0, y: 0, width: CGFloat(width), height: CGFloat(contentHeight))
        cfg.afterScreenUpdates = false
        let t = elapsed()
        web.takeSnapshot(with: cfg) { [weak self] image, error in
            guard let self = self else { return }
            self.captureBusy = false
            if let image = image, let frame = self.renderFrame(snapshot: image) {
                self.lastCGImage = frame
                self.appendFrame(frame, at: t)
            } else if let e = error {
                self.log("snapshot error: \(e.localizedDescription)")
            }
        }
    }

    func renderFrame(snapshot: NSImage) -> CGImage? {
        let W = width
        let H = height
        guard let rep = NSBitmapImageRep(
            bitmapDataPlanes: nil, pixelsWide: W, pixelsHigh: H,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
        ) else { return nil }
        guard let ctx = NSGraphicsContext(bitmapImageRep: rep) else { return nil }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = ctx
        ctx.imageInterpolation = .high

        // background
        NSColor(calibratedRed: 0.04, green: 0.06, blue: 0.10, alpha: 1).setFill()
        NSRect(x: 0, y: 0, width: W, height: H).fill()

        // content
        let contentRect = NSRect(x: 0, y: captionHeight, width: W, height: contentHeight)
        snapshot.draw(in: contentRect, from: NSRect(origin: .zero, size: snapshot.size), operation: .copy, fraction: 1.0, respectFlipped: true, hints: [.interpolation: NSImageInterpolation.high])

        // caption bar
        NSColor(calibratedRed: 0.055, green: 0.08, blue: 0.13, alpha: 0.97).setFill()
        NSRect(x: 0, y: 0, width: W, height: captionHeight).fill()
        NSColor(calibratedRed: 0.25, green: 0.78, blue: 0.94, alpha: 1).setFill()
        NSRect(x: 0, y: 0, width: 6, height: captionHeight).fill()

        let labelStyle = NSMutableParagraphStyle()
        labelStyle.lineBreakMode = .byTruncatingTail
        let labelAttrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.systemFont(ofSize: 10.0, weight: .semibold),
            .foregroundColor: NSColor(calibratedRed: 0.49, green: 0.83, blue: 0.96, alpha: 1),
            .paragraphStyle: labelStyle,
            .kern: 0.8
        ]
        (currentLabel as NSString).draw(in: NSRect(x: 22, y: 53, width: CGFloat(W) - 170, height: 13), withAttributes: labelAttrs)

        let timeLabel = String(format: "LOCAL DEMO · %02d:%02d", Int(elapsed()) / 60, Int(elapsed()) % 60)
        let timeStyle = NSMutableParagraphStyle()
        timeStyle.alignment = .right
        let timeAttrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.monospacedDigitSystemFont(ofSize: 10.5, weight: .medium),
            .foregroundColor: NSColor(calibratedWhite: 0.62, alpha: 1),
            .paragraphStyle: timeStyle
        ]
        (timeLabel as NSString).draw(in: NSRect(x: CGFloat(W) - 150, y: 53, width: 128, height: 13), withAttributes: timeAttrs)

        let capStyle = NSMutableParagraphStyle()
        capStyle.lineBreakMode = .byWordWrapping
        capStyle.lineSpacing = 1.5
        let capAttrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.systemFont(ofSize: 17.0, weight: .medium),
            .foregroundColor: NSColor(calibratedWhite: 0.95, alpha: 1),
            .paragraphStyle: capStyle
        ]
        (currentCaption as NSString).draw(with: NSRect(x: 22, y: 8, width: CGFloat(W) - 130, height: 43), options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], attributes: capAttrs)

        NSGraphicsContext.restoreGraphicsState()
        return rep.cgImage
    }

    func appendFrame(_ image: CGImage, at time: Double) {
        guard let writer = writer, let input = videoInput, let adaptor = adaptor else { return }
        if writer.status != .writing { return }
        guard input.isReadyForMoreMediaData else { return }
        let t = max(time, lastTimestamp + 0.001)
        lastTimestamp = t
        guard let pool = adaptor.pixelBufferPool else { return }
        var pbOut: CVPixelBuffer?
        let status = CVPixelBufferPoolCreatePixelBuffer(kCFAllocatorDefault, pool, &pbOut)
        guard status == kCVReturnSuccess, let pb = pbOut else { return }
        CVPixelBufferLockBaseAddress(pb, [])
        if let base = CVPixelBufferGetBaseAddress(pb) {
            let ctx = CGContext(
                data: base, width: width, height: height, bitsPerComponent: 8,
                bytesPerRow: CVPixelBufferGetBytesPerRow(pb),
                space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
            )
            ctx?.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        }
        CVPixelBufferUnlockBaseAddress(pb, [])
        let cm = CMTime(seconds: t, preferredTimescale: 600)
        if !adaptor.append(pb, withPresentationTime: cm) {
            log("append failed at \(t): \(writer.error?.localizedDescription ?? "unknown")")
        }
        captureCount += 1
    }

    // MARK: - Finish / audio mux / export

    func finishRecording(reason: String) {
        if finished { return }
        finished = true
        for w in actionWorkItems { w.cancel() }
        for w in sceneWorkItems { w.cancel() }
        let endTime = max(elapsed(), 0.2)
        if let last = timeline.indices.last, timeline[last]["end"] == nil {
            timeline[last]["end"] = endTime
        }
        // append a final frame so the track reaches the end
        if let lastImg = lastCGImage {
            appendFrame(lastImg, at: endTime)
        }
        writeTimeline(duration: endTime, reason: reason)
        guard let writer = writer, let input = videoInput else {
            log("no writer to finish")
            exit(2)
        }
        input.markAsFinished()
        log("finishing video writer at \(endTime)s frames=\(captureCount) reason=\(reason)")
        writer.finishWriting { [weak self] in
            guard let self = self else { return }
            if writer.status != .completed {
                self.log("writer failed: \(writer.error?.localizedDescription ?? "unknown")")
                exit(3)
            }
            self.log("video written: \(self.tempVideoURL.path)")
            self.buildAudioAndExport(endTime: endTime)
        }
    }

    func writeTimeline(duration: Double, reason: String) {
        let obj: [String: Any] = [
            "output": outputURL.path,
            "width": width, "height": height, "fps": fps,
            "duration": duration,
            "frames_appended": captureCount,
            "finish_reason": reason,
            "scenes": timeline
        ]
        if let data = try? JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: URL(fileURLWithPath: timelinePath))
        }
    }

    func buildAudioAndExport(endTime: Double) {
        // 1) Build narration-only composition from per-scene AIFFs at actual scene starts
        let audioComp = AVMutableComposition()
        guard let compAudioTrack = audioComp.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid) else {
            finishVideoWithoutAudio(endTime: endTime)
            return
        }
        var inserted = 0
        for (i, sc) in scenes.enumerated() {
            guard let audioPath = sc.audio, FileManager.default.fileExists(atPath: audioPath) else { continue }
            let asset = AVURLAsset(url: URL(fileURLWithPath: audioPath))
            guard let src = asset.tracks(withMediaType: .audio).first else { continue }
            let start = i < timeline.count ? (timeline[i]["start"] as? Double ?? 0) : 0
            let at = CMTime(seconds: start + 0.28, preferredTimescale: 600)
            let dur = asset.duration
            do {
                try compAudioTrack.insertTimeRange(CMTimeRange(start: .zero, duration: dur), of: src, at: at)
                inserted += 1
            } catch {
                log("audio insert failed scene \(sc.id): \(error.localizedDescription)")
            }
        }
        if inserted == 0 {
            finishVideoWithoutAudio(endTime: endTime)
            return
        }
        let expAudio = AVAssetExportSession(asset: audioComp, presetName: AVAssetExportPresetAppleM4A)!
        try? FileManager.default.removeItem(at: tempAudioM4A)
        expAudio.outputURL = tempAudioM4A
        expAudio.outputFileType = .m4a
        expAudio.exportAsynchronously { [weak self] in
            guard let self = self else { return }
            if expAudio.status != .completed {
                self.log("audio export failed: \(expAudio.error?.localizedDescription ?? "unknown")")
                self.finishVideoWithoutAudio(endTime: endTime)
                return
            }
            self.log("audio track written: \(self.tempAudioM4A.path)")
            self.muxFinal(endTime: endTime)
        }
    }

    func finishVideoWithoutAudio(endTime: Double) {
        try? FileManager.default.removeItem(at: outputURL)
        try? FileManager.default.copyItem(at: tempVideoURL, to: outputURL)
        log("exported without audio: \(outputURL.path)")
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.generateFramesAndExit(endTime: endTime) }
    }

    func muxFinal(endTime: Double) {
        let videoAsset = AVURLAsset(url: tempVideoURL)
        let audioAsset = AVURLAsset(url: tempAudioM4A)
        let comp = AVMutableComposition()
        do {
            guard let vTrack = videoAsset.tracks(withMediaType: .video).first else { throw NSError(domain: "mux", code: 1) }
            let cv = comp.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid)!
            try cv.insertTimeRange(CMTimeRange(start: .zero, duration: videoAsset.duration), of: vTrack, at: .zero)
            if let aTrack = audioAsset.tracks(withMediaType: .audio).first {
                let ca = comp.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid)!
                let videoDur = videoAsset.duration
                let audioDur = aTrack.timeRange.duration
                let insertDur = CMTimeMinimum(audioDur, videoDur)
                try ca.insertTimeRange(CMTimeRange(start: .zero, duration: insertDur), of: aTrack, at: .zero)
            }
        } catch {
            log("mux composition failed: \(error.localizedDescription)")
            finishVideoWithoutAudio(endTime: endTime)
            return
        }
        try? FileManager.default.removeItem(at: outputURL)
        let exporter = AVAssetExportSession(asset: comp, presetName: AVAssetExportPresetPassthrough)!
        exporter.outputURL = outputURL
        exporter.outputFileType = .mp4
        exporter.shouldOptimizeForNetworkUse = true
        exporter.exportAsynchronously { [weak self] in
            guard let self = self else { return }
            if exporter.status == .completed {
                self.log("final mp4 exported: \(self.outputURL.path)")
                let finalAsset = AVURLAsset(url: self.outputURL)
                self.log("final duration: \(CMTimeGetSeconds(finalAsset.duration))s")
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.generateFramesAndExit(endTime: endTime) }
            } else {
                self.log("passthrough export failed (\(exporter.error?.localizedDescription ?? "unknown")); retrying highest quality")
                self.muxReencode(endTime: endTime)
            }
        }
    }

    func muxReencode(endTime: Double) {
        let videoAsset = AVURLAsset(url: tempVideoURL)
        let audioAsset = AVURLAsset(url: tempAudioM4A)
        let comp = AVMutableComposition()
        do {
            guard let vTrack = videoAsset.tracks(withMediaType: .video).first else { throw NSError(domain: "mux", code: 1) }
            let cv = comp.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid)!
            try cv.insertTimeRange(CMTimeRange(start: .zero, duration: videoAsset.duration), of: vTrack, at: .zero)
            if let aTrack = audioAsset.tracks(withMediaType: .audio).first {
                let ca = comp.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid)!
                try ca.insertTimeRange(CMTimeRange(start: .zero, duration: CMTimeMinimum(aTrack.timeRange.duration, videoAsset.duration)), of: aTrack, at: .zero)
            }
        } catch {
            log("reencode composition failed: \(error.localizedDescription)")
            finishVideoWithoutAudio(endTime: endTime)
            return
        }
        try? FileManager.default.removeItem(at: outputURL)
        let exporter = AVAssetExportSession(asset: comp, presetName: AVAssetExportPreset1280x720)!
        exporter.outputURL = outputURL
        exporter.outputFileType = .mp4
        exporter.shouldOptimizeForNetworkUse = true
        exporter.exportAsynchronously { [weak self] in
            guard let self = self else { return }
            if exporter.status == .completed {
                self.log("final mp4 exported (reencoded): \(self.outputURL.path)")
            } else {
                self.log("reencode export failed: \(exporter.error?.localizedDescription ?? "unknown")")
                self.finishVideoWithoutAudio(endTime: endTime)
                return
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.generateFramesAndExit(endTime: endTime) }
        }
    }

    func generateFramesAndExit(endTime: Double) {
        var reqs: [(Double, String)] = frameRequests
        for (i, sc) in scenes.enumerated() {
            guard let fp = sc.framePath, i < timeline.count else { continue }
            let start = timeline[i]["start"] as? Double ?? 0
            let end = timeline[i]["end"] as? Double ?? (start + sc.duration)
            let off = sc.frameOffset ?? min(2.0, max(0.3, (end - start) * 0.45))
            reqs.append((min(start + off, max(start + 0.1, end - 0.15)), fp))
        }
        if reqs.isEmpty {
            log("DONE \(outputURL.path)")
            exit(0)
        }
        let asset = AVURLAsset(url: outputURL)
        let gen = AVAssetImageGenerator(asset: asset)
        gen.appliesPreferredTrackTransform = true
        gen.requestedTimeToleranceBefore = CMTime(seconds: 0.15, preferredTimescale: 600)
        gen.requestedTimeToleranceAfter = CMTime(seconds: 0.15, preferredTimescale: 600)
        var pending = reqs.count
        for (at, path) in reqs {
            let time = CMTime(seconds: min(at, max(0, CMTimeGetSeconds(asset.duration) - 0.1)), preferredTimescale: 600)
            gen.generateCGImagesAsynchronously(forTimes: [NSValue(time: time)]) { _, img, _, _, err in
                if let img = img {
                    let rep = NSBitmapImageRep(cgImage: img)
                    if let png = rep.representation(using: .png, properties: [:]) {
                        let url = URL(fileURLWithPath: path)
                        try? FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
                        try? png.write(to: url)
                        self.log("frame \(String(format: "%.1f", at))s -> \(path)")
                    }
                } else {
                    self.log("frame failed at \(at)s: \(err?.localizedDescription ?? "unknown")")
                }
                pending -= 1
                if pending == 0 {
                    self.log("DONE \(self.outputURL.path)")
                    exit(0)
                }
            }
        }
    }
}

// ---- main ----
let args = CommandLine.arguments
guard args.count >= 2 else {
    fputs("usage: record_demo <storyboard.json>\n", stderr)
    exit(1)
}
let sb = parseJSON(args[1])
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let recorder = DemoRecorder(storyboard: sb)
DispatchQueue.main.async {
    recorder.start()
}
app.run()
