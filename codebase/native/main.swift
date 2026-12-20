import AppKit
import AVFoundation
import ImageIO
import VideoToolbox

struct RenderError: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

struct Layer: Decodable {
    enum Kind: String, Decodable { case rect, ellipse, svg }
    let id: String
    let type: Kind
    let width, height: CGFloat
    let fill, source: String?
    let radius: CGFloat?
}

struct Job: Decodable {
    let width, height, fps: Int
    let background: String
    let layers: [Layer]
    // One [centerX, centerY, scale, clockwiseDegrees, opacity] per layer.
    let frames: [[[CGFloat]]]
    let columns, cellWidth: Int?
}

let colorSpace = CGColorSpace(name: CGColorSpace.sRGB)!
let bitmapInfo = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue

func color(_ hex: String) throws -> CGColor {
    guard hex.count == 7, hex.first == "#", let rgb = Int(hex.dropFirst(), radix: 16) else {
        throw RenderError("Expected a #RRGGBB color, received \(hex)")
    }
    let components = [16, 8, 0].map { CGFloat((rgb >> $0) & 255) / 255 }
    return CGColor(colorSpace: colorSpace, components: components + [1])!
}

func bitmap(_ width: Int, _ height: Int, data: UnsafeMutableRawPointer? = nil,
            bytesPerRow: Int = 0) throws -> CGContext {
    guard let context = CGContext(data: data, width: width, height: height, bitsPerComponent: 8,
                                  bytesPerRow: bytesPerRow, space: colorSpace, bitmapInfo: bitmapInfo) else {
        throw RenderError("Cannot allocate a \(width) × \(height) bitmap")
    }
    return context
}

struct ArtworkKey: Hashable {
    let source: String
    let width, height: CGFloat
}

// Repeated instances share the same raster at each requested size.
func rasterize(_ layer: Layer) throws -> CGImage {
    guard let path = layer.source, let image = NSImage(contentsOfFile: path),
          image.size.width > 0, image.size.height > 0 else {
        throw RenderError("Cannot read SVG for layer \(layer.id)")
    }
    let factor = min(2, 4096 / max(layer.width, layer.height))
    let width = max(1, Int(ceil(layer.width * factor)))
    let height = max(1, Int(ceil(layer.height * factor)))
    let context = try bitmap(width, height)
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
    image.draw(in: CGRect(x: 0, y: 0, width: width, height: height))
    guard let result = context.makeImage() else {
        throw RenderError("Cannot rasterize SVG for layer \(layer.id)")
    }
    return result
}

struct Drawable {
    let bounds: CGRect
    let path: CGPath?
    let fill: CGColor
    let image: CGImage?

    init(_ layer: Layer, cache: inout [ArtworkKey: CGImage]) throws {
        bounds = CGRect(x: -layer.width / 2, y: -layer.height / 2, width: layer.width, height: layer.height)
        fill = try color(layer.fill ?? "#000000")
        if layer.type == .svg, let source = layer.source {
            let key = ArtworkKey(source: source, width: layer.width, height: layer.height)
            if cache[key] == nil {
                cache[key] = try rasterize(layer)
            }
            image = cache[key]
        } else {
            image = nil
        }
        switch layer.type {
        case .ellipse:
            path = CGPath(ellipseIn: bounds, transform: nil)
        case .rect:
            let radius = min(layer.radius ?? 0, layer.width / 2, layer.height / 2)
            path = CGPath(roundedRect: bounds, cornerWidth: radius, cornerHeight: radius, transform: nil)
        case .svg:
            path = nil
        }
    }

    func draw(_ context: CGContext, pose: [CGFloat]) {
        guard pose[2] > 0, pose[4] > 0 else { return }
        context.saveGState()
        defer { context.restoreGState() }
        context.translateBy(x: pose[0], y: pose[1])
        context.rotate(by: pose[3] * .pi / 180)
        context.scaleBy(x: pose[2], y: pose[2])
        context.setAlpha(pose[4])
        if let path {
            context.setFillColor(fill)
            context.addPath(path)
            context.fillPath()
        } else if let image {
            context.scaleBy(x: 1, y: -1)
            context.draw(image, in: bounds)
        }
    }
}

struct Renderer {
    let job: Job
    let layers: [Drawable]
    let background: CGColor

    init(_ job: Job) throws {
        guard job.width > 0, job.height > 0, job.fps > 0, !job.frames.isEmpty,
              job.frames.allSatisfy({ $0.count == job.layers.count && $0.allSatisfy { $0.count == 5 } }) else {
            throw RenderError("Expected positive dimensions and FPS, and a transform for every layer in every frame")
        }
        self.job = job
        var cache: [ArtworkKey: CGImage] = [:]
        layers = try job.layers.map { try Drawable($0, cache: &cache) }
        background = try color(job.background)
    }

    func draw(_ context: CGContext, frame: Int, in bounds: CGRect) {
        context.saveGState()
        defer { context.restoreGState() }
        context.setFillColor(background)
        context.fill(bounds)
        context.clip(to: bounds)
        context.translateBy(x: bounds.minX, y: bounds.maxY)
        context.scaleBy(x: bounds.width / CGFloat(job.width), y: -bounds.height / CGFloat(job.height))
        context.interpolationQuality = .high
        for (layer, pose) in zip(layers, job.frames[frame]) {
            layer.draw(context, pose: pose)
        }
    }

    func preview(_ url: URL) throws {
        let columns = job.columns ?? 1
        let width = job.cellWidth ?? job.width
        guard columns > 0, width > 0 else { throw RenderError("Invalid preview dimensions") }
        let rows = (job.frames.count + columns - 1) / columns
        let height = max(1, Int((Double(width) * Double(job.height) / Double(job.width)).rounded()))
        let context = try bitmap(width * columns, height * rows)
        for frame in job.frames.indices {
            let x = (frame % columns) * width
            let y = (rows - 1 - frame / columns) * height
            draw(context, frame: frame, in: CGRect(x: x, y: y, width: width, height: height))
        }
        guard let image = context.makeImage(),
              let destination = CGImageDestinationCreateWithURL(url as CFURL, "public.png" as CFString, 1, nil) else {
            throw RenderError("Cannot create PNG at \(url.path)")
        }
        CGImageDestinationAddImage(destination, image, nil)
        guard CGImageDestinationFinalize(destination) else { throw RenderError("PNG write failed") }
    }

    func streamFrames() throws {
        let stride = job.width * 4
        let bounds = CGRect(x: 0, y: 0, width: job.width, height: job.height)
        let context = try bitmap(job.width, job.height, bytesPerRow: stride)
        guard let pixels = context.data, context.bytesPerRow == stride else {
            throw RenderError("Cannot allocate a packed BGRA frame")
        }
        let data = Data(bytesNoCopy: pixels, count: stride * job.height, deallocator: .none)
        for index in job.frames.indices {
            try autoreleasepool {
                draw(context, frame: index, in: bounds)
                context.flush()
                try FileHandle.standardOutput.write(contentsOf: data)
            }
        }
    }

    func movie(_ url: URL) throws {
        var encoders: CFArray?
        VTCopyVideoEncoderList(nil, &encoders)
        let codecs = encoders as? [[String: Any]] ?? []
        let h264 = codecs.contains { $0[kVTVideoEncoderList_CodecType as String] as? UInt32 == kCMVideoCodecType_H264 }
        guard h264 else {
            throw RenderError("System H.264 unavailable. Set MOTIOKIT_FFMPEG to an FFmpeg executable with libx264.")
        }
        let compression: [String: Any] = [
            AVVideoAverageBitRateKey: 12_000_000, AVVideoExpectedSourceFrameRateKey: job.fps
        ]
        let settings: [String: Any] = [
            AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: job.width, AVVideoHeightKey: job.height,
            AVVideoCompressionPropertiesKey: compression
        ]
        let writer = try AVAssetWriter(outputURL: url, fileType: .mp4)
        let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
        let attributes: [String: Any] = [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
            kCVPixelBufferWidthKey as String: job.width,
            kCVPixelBufferHeightKey as String: job.height
        ]
        let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input,
                                                           sourcePixelBufferAttributes: attributes)
        guard writer.canAdd(input) else { throw RenderError("Unsupported MP4 settings") }
        writer.add(input)
        guard writer.startWriting() else { throw writer.error ?? RenderError("Cannot start MP4 writer") }
        defer { if writer.status == .writing { writer.cancelWriting() } }
        writer.startSession(atSourceTime: .zero)
        guard let pool = adaptor.pixelBufferPool else { throw RenderError("Cannot create video buffer pool") }
        let bounds = CGRect(x: 0, y: 0, width: job.width, height: job.height)
        for frame in job.frames.indices {
            let deadline = DispatchTime.now() + 30
            while !input.isReadyForMoreMediaData {
                guard writer.status == .writing, DispatchTime.now() < deadline else {
                    throw writer.error ?? RenderError("Encoder stalled on frame \(frame)")
                }
                Thread.sleep(forTimeInterval: 0.002)
            }
            try autoreleasepool {
                var buffer: CVPixelBuffer?
                guard CVPixelBufferPoolCreatePixelBuffer(nil, pool, &buffer) == kCVReturnSuccess,
                      let buffer, CVPixelBufferLockBaseAddress(buffer, []) == kCVReturnSuccess else {
                    throw RenderError("Cannot allocate frame \(frame)")
                }
                do {
                    defer { CVPixelBufferUnlockBaseAddress(buffer, []) }
                    let context = try bitmap(job.width, job.height, data: CVPixelBufferGetBaseAddress(buffer),
                                             bytesPerRow: CVPixelBufferGetBytesPerRow(buffer))
                    draw(context, frame: frame, in: bounds)
                }
                let time = CMTime(value: Int64(frame), timescale: Int32(job.fps))
                guard adaptor.append(buffer, withPresentationTime: time) else {
                    throw writer.error ?? RenderError("Cannot append frame \(frame)")
                }
            }
        }
        writer.endSession(atSourceTime: CMTime(value: Int64(job.frames.count), timescale: Int32(job.fps)))
        input.markAsFinished()
        let done = DispatchSemaphore(value: 0)
        writer.finishWriting { done.signal() }
        guard done.wait(timeout: .now() + 60) == .success, writer.status == .completed else {
            throw writer.error ?? RenderError("Failed to finalize MP4")
        }
    }
}

do {
    guard CommandLine.arguments.count == 3 else { throw RenderError("Usage: renderer INPUT.json OUTPUT.png|mp4") }
    let data = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
    let renderer = try Renderer(JSONDecoder().decode(Job.self, from: data))
    if CommandLine.arguments[2] == "-" {
        try renderer.streamFrames()
        exit(0)
    }
    let url = URL(fileURLWithPath: CommandLine.arguments[2])
    switch url.pathExtension.lowercased() {
    case "png": try renderer.preview(url)
    case "mp4": try renderer.movie(url)
    default: throw RenderError("Expected a .png or .mp4 output file")
    }
} catch {
    FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
    exit(1)
}
