package vn.hoadoninsight.hoadon_insight

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import androidx.exifinterface.media.ExifInterface
import java.io.ByteArrayInputStream
import java.io.File
import java.nio.FloatBuffer
import java.util.concurrent.CancellationException
import java.util.concurrent.ExecutionException
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.Future
import java.util.concurrent.atomic.AtomicBoolean
import java.text.Normalizer
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

data class OcrLineResult(
    val text: String,
    val confidence: Double,
    val x1: Double,
    val y1: Double,
    val x2: Double,
    val y2: Double,
    /** Optional 6-class Layout-mMiniLM KIE probabilities [OTHER, SELLER, ADDRESS, TIMESTAMP, TOTAL_KEY, TOTAL_VAL]. */
    val kieProbs: List<Double>? = null,
)

data class LocalOcrResult(
    val imageWidth: Int,
    val imageHeight: Int,
    val detMs: Long,
    val recMs: Long,
    val modelName: String,
    val lines: List<OcrLineResult>,
    /** Degrees clockwise applied to the decoded bitmap (0/90/180/270); width/height and boxes are in the rotated image. */
    val rotation: Int = 0,
    val kieMs: Long = 0L,
)

/** One recognized box: text (NFC, trimmed) and mean softmax confidence; empty text when skipped or nothing was read. */
private class BoxRecognition(val text: String, val confidence: Double)

/**
 * Pure Kotlin + ONNX Runtime Mobile receipt OCR engine:
 *   1) PP-OCRv6_tiny_det.onnx (~1.70 MB) — DBNet text-line detection
 *   2) viesvtr_int8_static.onnx (~7.63 MB) — Vietnamese CTC text-line recognition
 */
/**
 * [threads] is the ONNX Runtime intra-op thread count of every session. A
 * non-null [recModelFile] replaces the bundled INT8 recognizer (the device
 * benchmark uses it to compare FP32/FP16/INT8 files pushed with adb).
 */
class LocalReceiptOcrEngine(
    private val context: Context,
    private val threads: Int = 4,
    private val recModelFile: File? = null,
    /**
     * Text lines recognized at the same time, each on one ONNX Runtime thread.
     * 1 = the old path (one line after another, [threads] threads per line).
     * A line keeps its own width, so the text is identical either way: a
     * recognizer run on one short line cannot use 4 threads well, 4 lines can.
     */
    private val recWorkers: Int = ModelSet.recWorkers(threads),
    private val kieModelFile: File? = null,
    private val disableArena: Boolean = ModelSet.voiceV5c,
    private val eagerCrop: Boolean = false,
) {

    companion object {
        private const val DET_ASSET = "ocr/ppocrv6_tiny_det.onnx"
        private val REC_ASSET = ModelSet.ocrRecognizer
        private val MODEL_NAME = "ppocrv6_tiny_det+${ModelSet.baseName(REC_ASSET)}+${ModelSet.baseName(ModelSet.ocrKie)}"

        // Exact 229-character VietOCR/VieSVTR vocab (index 0 = CTC blank, 1..229 = chars)
        private const val VOCAB =
            "aAàÀảẢãÃáÁạẠăĂằẰẳẲẵẴắẮặẶâÂầẦẩẨẫẪấẤậẬbBcCdDđĐeEèÈẻẺẽẼéÉẹẸêÊềỀểỂễỄếẾệỆ" +
            "fFgGhHiIìÌỉỈĩĨíÍịỊjJkKlLmMnNoOòÒỏỎõÕóÓọỌôÔồỒổỔỗỖốỐộỘơƠờỜởỞỡỠớỚợỢpPqQrR" +
            "sStTuUùÙủỦũŨúÚụỤưƯừỪửỬữỮứỨựỰvVwWxXyYỳỲỷỶỹỸýÝỵỴzZ0123456789" +
            "!\"#\$%&'()*+,-./:;<=>?@[\\]^_`{|}~ "

        private const val DET_LIMIT_SIDE = 960
        // Detection runs at DET_LIMIT_SIDE; the extra headroom keeps small text legible for recognition crops.
        private const val DECODE_MAX_SIDE = DET_LIMIT_SIDE * 2
        private const val DET_THRESH = 0.30f
        private const val DET_BOX_THRESH = 0.45f
        private const val DET_MIN_PIXELS = 12
        private const val REC_HEIGHT = 64
        private const val REC_MIN_WIDTH = 32
        private const val REC_MAX_WIDTH = 1600

        // Orientation handling (sideways 90/270 and upside-down 180 receipts); mirrors tool/ocr_mirror_dump.py
        private const val ROT_MIN_BOXES = 3
        private const val ROT_TALL_RATIO = 1.2f
        private const val ROT_TALL_FRACTION = 0.5f
        private const val ROT_SCORE_BOXES = 6
        private const val ROT_UPRIGHT_TRIGGER = 0.80
        private const val ROT_FLIP_MARGIN = 0.15
    }

    private val env: OrtEnvironment = OrtEnvironment.getEnvironment()
    @Volatile private var detSession: OrtSession? = null
    @Volatile private var recSession: OrtSession? = null
    private val kieEngine = LocalReceiptKieEngine(context, threads, kieModelFile, disableArena)
    private val modelName: String = if (recModelFile != null || kieModelFile != null) {
        "ppocrv6_tiny_det+${recModelFile?.nameWithoutExtension ?: ModelSet.baseName(REC_ASSET)}+${kieModelFile?.nameWithoutExtension ?: ModelSet.baseName(ModelSet.ocrKie)}"
    } else {
        MODEL_NAME
    }
    private val initLock = Any()
    private val parallelRec = recWorkers > 1
    @Volatile private var recPool: ExecutorService? = null
    @Volatile private var closed = false
    // Cancel flag of the request being processed (requests run one at a time).
    @Volatile private var activeCancel: AtomicBoolean? = null

    private fun checkCancelled() {
        if (closed || activeCancel?.get() == true) throw CancellationException("OCR cancelled")
    }

    fun warmUp() {
        ensureInitialized()
        kieEngine.warmUp()
    }

    private fun ensureInitialized() {
        if (detSession != null && recSession != null) return
        synchronized(initLock) {
            if (detSession == null) {
                val detFile = copyAssetToCache(DET_ASSET, "ppocrv6_tiny_det.onnx")
                val opts = OrtSession.SessionOptions().apply {
                    setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                    setIntraOpNumThreads(threads)
                    if (disableArena) setCPUArenaAllocator(false)
                }
                detSession = env.createSession(detFile.absolutePath, opts)
            }
            if (recSession == null) {
                val recFile = recModelFile ?: copyAssetToCache(REC_ASSET, REC_ASSET.substringAfterLast('/'))
                val opts = OrtSession.SessionOptions().apply {
                    setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                    setIntraOpNumThreads(if (parallelRec) 1 else threads)
                    if (disableArena) setCPUArenaAllocator(false)
                }
                recSession = env.createSession(recFile.absolutePath, opts)
                if (parallelRec && recPool == null) {
                    recPool = Executors.newFixedThreadPool(recWorkers) { task ->
                        Thread(task, "ocr-rec").apply { isDaemon = true }
                    }
                }
            }
        }
    }

    private fun copyAssetToCache(assetPath: String, fileName: String): File {
        val dir = File(context.filesDir, "local_ocr_models")
        if (!dir.exists()) dir.mkdirs()
        val outFile = File(dir, fileName)
        if (!outFile.exists() || outFile.length() == 0L) {
            context.assets.open(assetPath).use { input ->
                outFile.outputStream().use { output ->
                    input.copyTo(output)
                }
            }
        }
        return outFile
    }

    fun recognizeReceipt(imageBytes: ByteArray, cancelFlag: AtomicBoolean? = null): LocalOcrResult {
        activeCancel = cancelFlag
        try {
            return recognizeReceiptInternal(imageBytes)
        } finally {
            activeCancel = null
        }
    }

    private fun recognizeReceiptInternal(imageBytes: ByteArray): LocalOcrResult {
        checkCancelled()
        ensureInitialized()
        checkCancelled()
        val bitmap = decodeUprightBitmap(imageBytes)
            ?: throw IllegalArgumentException("Không thể giải mã ảnh hóa đơn.")
        var working = bitmap
        try {
            var detNanos = 0L
            var recNanos = 0L

            val t0 = System.nanoTime()
            checkCancelled()
            var boxes = runDetection(working)
            detNanos += System.nanoTime() - t0

            // Orientation: cheap on upright receipts (tall-box test is free, the 180 deg check only runs on low confidence).
            var rotation = 0
            var lines: List<OcrLineResult>? = null
            if (boxes.isNotEmpty()) {
                val t1 = System.nanoTime()
                if (isSideways(boxes)) {
                    val s90 = scoreOrientation(working, boxes, 90)
                    val s270 = scoreOrientation(working, boxes, 270)
                    rotation = if (s90 >= s270) 90 else 270
                } else {
                    val (upright, perBox) = recognizeBoxes(working, boxes)
                    lines = upright
                    val q0 = weightedConfidence(longestBoxIndices(boxes, false).map { perBox[it] })
                    if (q0 < ROT_UPRIGHT_TRIGGER) {
                        val q180 = scoreOrientation(working, boxes, 180)
                        if (q180 >= q0 + ROT_FLIP_MARGIN) rotation = 180
                    }
                }
                recNanos += System.nanoTime() - t1

                if (rotation != 0) {
                    working = rotateBitmap(bitmap, rotation)
                    val t2 = System.nanoTime()
                    boxes = runDetection(working)
                    detNanos += System.nanoTime() - t2
                    lines = null
                }
            }

            checkCancelled()
            if (lines == null) {
                val t3 = System.nanoTime()
                lines = recognizeBoxes(working, boxes).first
                recNanos += System.nanoTime() - t3
            }

            var finalLines = lines
            var kieMs = 0L
            checkCancelled()
            if (finalLines.isNotEmpty()) {
                try {
                    val (annotated, ms) = kieEngine.annotate(working.width, working.height, finalLines)
                    finalLines = annotated
                    kieMs = ms
                } catch (_: Throwable) {
                    // Graceful fallback: Dart ReceiptFieldExtractor falls back to Rule v17 when kieProbs is null.
                }
            }

            return LocalOcrResult(
                imageWidth = working.width,
                imageHeight = working.height,
                detMs = detNanos / 1_000_000L,
                recMs = recNanos / 1_000_000L,
                modelName = modelName,
                lines = finalLines,
                rotation = rotation,
                kieMs = kieMs,
            )
        } finally {
            if (working !== bitmap) working.recycle()
            bitmap.recycle()
        }
    }

    /** Runs the recognizer on every box; returns the non-empty lines and one [BoxRecognition] per box (same order). */
    private fun recognizeBoxes(bitmap: Bitmap, boxes: List<IntArray>): Pair<List<OcrLineResult>, List<BoxRecognition>> {
        // The pre-KT3 benchmark holds all line bitmaps before recognition.
        val clamped = ArrayList<IntArray?>(boxes.size)
        val crops = if (eagerCrop) ArrayList<Bitmap?>(boxes.size) else null
        for (box in boxes) {
            checkCancelled()
            val x1 = box[0].coerceIn(0, bitmap.width - 1)
            val y1 = box[1].coerceIn(0, bitmap.height - 1)
            val x2 = box[2].coerceIn(x1 + 1, bitmap.width)
            val y2 = box[3].coerceIn(y1 + 1, bitmap.height)
            if (x2 - x1 < 3 || y2 - y1 < 3) {
                clamped.add(null)
                crops?.add(null)
            } else {
                clamped.add(intArrayOf(x1, y1, x2, y2))
                crops?.add(Bitmap.createBitmap(bitmap, x1, y1, x2 - x1, y2 - y1))
            }
        }
        val recognized = (if (crops != null) recognizeAll(crops) else recognizeAllBoxes(bitmap, clamped)).toMutableList()
        // Retry at most two faint date lines with a small margin around clipped digits.
        val dateHint = Regex("(?i)(ngày|ngay|date|[0-9]{1,2}[./-][0-9]{1,2}[./-]20)")
        val fullDate = Regex("[0-9]{1,2}[./-][0-9]{1,2}[./-]20[0-9]{2}")
        var retries = 0
        for (i in recognized.indices) {
            if (retries >= 2) break
            val (text, confidence) = recognized[i]
            if (confidence >= 0.90 || !dateHint.containsMatchIn(text) ||
                text.count { it.isDigit() } < 5 || fullDate.containsMatchIn(text)) continue
            val (left, top, right, bottom) = clamped[i] ?: continue
            val pad = max(2, (bottom - top) / 8)
            val x = max(0, left - pad)
            val y = max(0, top - pad)
            val w = min(bitmap.width, right + pad) - x
            val h = min(bitmap.height, bottom + pad) - y
            if (w == bitmap.width && h == bitmap.height) continue
            checkCancelled()
            retries++
            val retry = recognizeCrop(Bitmap.createBitmap(bitmap, x, y, w, h))
            if (retry.second > confidence && fullDate.containsMatchIn(retry.first)) {
                recognized[i] = retry
            }
        }

        val lines = ArrayList<OcrLineResult>(boxes.size)
        val perBox = ArrayList<BoxRecognition>(boxes.size)
        for (i in boxes.indices) {
            val box = clamped[i]
            if (box == null) {
                perBox.add(BoxRecognition("", 0.0))
                continue
            }
            val (x1, y1, x2, y2) = box
            val (text, conf) = recognized[i]
            perBox.add(BoxRecognition(text, conf))
            if (text.isNotEmpty()) {
                lines.add(
                    OcrLineResult(
                        text = text,
                        confidence = conf,
                        x1 = x1.toDouble(),
                        y1 = y1.toDouble(),
                        x2 = x2.toDouble(),
                        y2 = y2.toDouble(),
                    ),
                )
            }
        }
        return Pair(lines, perBox)
    }

    /** Lazily crops and recognizes every non-null box (recycling each crop immediately); results keep the input order. */
    private fun recognizeAllBoxes(bitmap: Bitmap, boxes: List<IntArray?>): List<Pair<String, Double>> {
        val pool = recPool
        if (pool == null || boxes.count { it != null } < 2) {
            return boxes.map { b ->
                if (b == null) Pair("", 0.0) else {
                    recognizeCrop(Bitmap.createBitmap(bitmap, b[0], b[1], b[2] - b[0], b[3] - b[1]))
                }
            }
        }
        val futures: List<Future<Pair<String, Double>>?> = boxes.map { b ->
            b?.let {
                pool.submit<Pair<String, Double>> {
                    recognizeCrop(Bitmap.createBitmap(bitmap, it[0], it[1], it[2] - it[0], it[3] - it[1]))
                }
            }
        }
        try {
            return futures.map { it?.get() ?: Pair("", 0.0) }
        } catch (e: ExecutionException) {
            futures.forEach { it?.cancel(false) }
            throw e.cause ?: e
        } catch (e: InterruptedException) {
            futures.forEach { it?.cancel(false) }
            Thread.currentThread().interrupt()
            throw CancellationException("OCR interrupted")
        }
    }

    /** Recognizes every non-null crop (and recycles it); results keep the input order. */
    private fun recognizeAll(crops: List<Bitmap?>): List<Pair<String, Double>> {
        val pool = recPool
        if (pool == null || crops.count { it != null } < 2) {
            return crops.map { crop ->
                if (crop == null) Pair("", 0.0) else {
                    recognizeCrop(crop)
                }
            }
        }
        val futures: List<Future<Pair<String, Double>>?> = crops.map { crop ->
            crop?.let {
                pool.submit<Pair<String, Double>> {
                    recognizeCrop(it)
                }
            }
        }
        try {
            return futures.map { it?.get() ?: Pair("", 0.0) }
        } catch (e: ExecutionException) {
            futures.forEach { it?.cancel(false) }
            throw e.cause ?: e
        } catch (e: InterruptedException) {
            futures.forEach { it?.cancel(false) }
            Thread.currentThread().interrupt()
            throw CancellationException("OCR interrupted")
        }
    }

    /** Recognizes (and recycles) one crop; tall crops are turned 90 deg clockwise first. Text is trimmed and NFC-normalized. */
    private fun recognizeCrop(source: Bitmap): Pair<String, Double> {
        var crop = source
        try {
            checkCancelled()
            if (crop.height > crop.width * 1.5f) {
                val rotated = rotateBitmap(crop, 90)
                if (rotated !== crop) crop.recycle()
                crop = rotated
            }
            val (text, conf) = runRecognition(crop)
            return Pair(Normalizer.normalize(text.trim(), Normalizer.Form.NFC), conf)
        } finally {
            crop.recycle()
        }
    }

    private fun rotateBitmap(source: Bitmap, degrees: Int): Bitmap {
        val matrix = Matrix().apply { postRotate(degrees.toFloat()) }
        return Bitmap.createBitmap(source, 0, 0, source.width, source.height, matrix, true)
    }

    /** Sideways receipt: at least half of the boxes are clearly taller than wide. */
    private fun isSideways(boxes: List<IntArray>): Boolean {
        if (boxes.size < ROT_MIN_BOXES) return false
        val tall = boxes.count { (it[3] - it[1]) > ROT_TALL_RATIO * (it[2] - it[0]) }
        return tall >= ROT_TALL_FRACTION * boxes.size
    }

    /** Indices of the [ROT_SCORE_BOXES] boxes with the longest side (stable order for ties). */
    private fun longestBoxIndices(boxes: List<IntArray>, tallOnly: Boolean): List<Int> {
        return boxes.indices
            .filter { !tallOnly || (boxes[it][3] - boxes[it][1]) > (boxes[it][2] - boxes[it][0]) }
            .sortedByDescending { max(boxes[it][2] - boxes[it][0], boxes[it][3] - boxes[it][1]) }
            .take(ROT_SCORE_BOXES)
    }

    /** Character-weighted mean confidence; empty results are ignored. */
    private fun weightedConfidence(results: List<BoxRecognition>): Double {
        var num = 0.0
        var den = 0
        for (r in results) {
            val n = r.text.length
            if (n > 0) {
                num += r.confidence * n
                den += n
            }
        }
        return if (den > 0) num / den else 0.0
    }

    /** Scores an orientation (90/180/270 deg clockwise) by recognizing the longest boxes of the unrotated image. */
    private fun scoreOrientation(bitmap: Bitmap, boxes: List<IntArray>, degrees: Int): Double {
        val crops = ArrayList<Bitmap>()
        for (index in longestBoxIndices(boxes, degrees == 90 || degrees == 270)) {
            checkCancelled()
            val box = boxes[index]
            val x1 = box[0].coerceIn(0, bitmap.width - 1)
            val y1 = box[1].coerceIn(0, bitmap.height - 1)
            val x2 = box[2].coerceIn(x1 + 1, bitmap.width)
            val y2 = box[3].coerceIn(y1 + 1, bitmap.height)
            val cw = x2 - x1
            val ch = y2 - y1
            if (cw < 3 || ch < 3) continue

            val crop = Bitmap.createBitmap(bitmap, x1, y1, cw, ch)
            val turned = rotateBitmap(crop, degrees)
            if (turned !== crop && crop !== bitmap) crop.recycle()
            crops.add(turned)
        }
        return weightedConfidence(recognizeAll(crops).map { (text, conf) -> BoxRecognition(text, conf) })
    }

    private fun decodeUprightBitmap(bytes: ByteArray): Bitmap? {
        // Read the size first and decode a downsampled copy: a 12-50 MP photo is 50-200 MB as ARGB.
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null
        val opts = BitmapFactory.Options().apply {
            inSampleSize = sampleSizeFor(max(bounds.outWidth, bounds.outHeight))
        }
        val raw = BitmapFactory.decodeByteArray(bytes, 0, bytes.size, opts) ?: return null
        val orientation = try {
            ExifInterface(ByteArrayInputStream(bytes))
                .getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
        } catch (_: Exception) {
            ExifInterface.ORIENTATION_NORMAL
        }
        val degrees = when (orientation) {
            ExifInterface.ORIENTATION_ROTATE_90 -> 90f
            ExifInterface.ORIENTATION_ROTATE_180 -> 180f
            ExifInterface.ORIENTATION_ROTATE_270 -> 270f
            else -> 0f
        }
        if (degrees == 0f) return raw
        val matrix = Matrix().apply { postRotate(degrees) }
        val rotated = Bitmap.createBitmap(raw, 0, 0, raw.width, raw.height, matrix, true)
        if (rotated !== raw) raw.recycle()
        return rotated
    }

    /** Largest power-of-two divisor that keeps the long side at or above [DECODE_MAX_SIDE]. */
    private fun sampleSizeFor(longSide: Int): Int {
        var sample = 1
        while (longSide / (sample * 2) >= DECODE_MAX_SIDE) sample *= 2
        return sample
    }

    private fun runDetection(bitmap: Bitmap): List<IntArray> {
        val session = detSession ?: throw CancellationException("OCR engine closed")
        val oh = bitmap.height
        val ow = bitmap.width
        val maxSide = max(oh, ow)
        val ratio = if (maxSide > DET_LIMIT_SIDE) DET_LIMIT_SIDE.toFloat() / maxSide else 1f
        val rh = max(32, ((oh * ratio) / 32f).roundToInt() * 32)
        val rw = max(32, ((ow * ratio) / 32f).roundToInt() * 32)

        val resized = Bitmap.createScaledBitmap(bitmap, rw, rh, true)
        val pixels = IntArray(rw * rh)
        resized.getPixels(pixels, 0, rw, 0, 0, rw, rh)
        if (resized !== bitmap) resized.recycle()

        val plane = rw * rh
        val inputData = FloatArray(3 * plane)
        // BGR order with ImageNet mean/std (matching PaddleOCR PP-OCRv6_tiny_det)
        val inv255 = 1f / 255f
        for (i in 0 until plane) {
            val px = pixels[i]
            val r = ((px shr 16) and 0xFF) * inv255
            val g = ((px shr 8) and 0xFF) * inv255
            val b = (px and 0xFF) * inv255
            inputData[i] = (b - 0.485f) / 0.229f
            inputData[plane + i] = (g - 0.456f) / 0.224f
            inputData[2 * plane + i] = (r - 0.406f) / 0.225f
        }

        val inputName = session.inputNames.first()
        val probMap: FloatArray
        OnnxTensor.createTensor(
            env,
            FloatBuffer.wrap(inputData),
            longArrayOf(1, 3, rh.toLong(), rw.toLong()),
        ).use { tensor ->
            session.run(mapOf(inputName to tensor)).use { results ->
                val outTensor = results[0] as OnnxTensor
                val fb = outTensor.floatBuffer
                probMap = FloatArray(fb.remaining())
                fb.get(probMap)
            }
        }

        return extractBoxesFromProbMap(probMap, rw, rh, ow, oh)
    }

    private fun extractBoxesFromProbMap(
        prob: FloatArray,
        rw: Int,
        rh: Int,
        ow: Int,
        oh: Int,
    ): List<IntArray> {
        val size = rw * rh
        val visited = BooleanArray(size)
        val queue = IntArray(size)
        val scaleX = ow.toFloat() / rw.toFloat()
        val scaleY = oh.toFloat() / rh.toFloat()
        val boxes = ArrayList<IntArray>()

        for (start in 0 until size) {
            if (visited[start] || prob[start] <= DET_THRESH) continue
            var head = 0
            var tail = 0
            queue[tail++] = start
            visited[start] = true

            var minX = rw
            var maxX = 0
            var minY = rh
            var maxY = 0
            var sumProb = 0f
            var count = 0

            while (head < tail) {
                val idx = queue[head++]
                val y = idx / rw
                val x = idx - y * rw
                if (x < minX) minX = x
                if (x > maxX) maxX = x
                if (y < minY) minY = y
                if (y > maxY) maxY = y
                sumProb += prob[idx]
                count++

                if (x > 0) {
                    val n = idx - 1
                    if (!visited[n] && prob[n] > DET_THRESH) {
                        visited[n] = true
                        queue[tail++] = n
                    }
                }
                if (x + 1 < rw) {
                    val n = idx + 1
                    if (!visited[n] && prob[n] > DET_THRESH) {
                        visited[n] = true
                        queue[tail++] = n
                    }
                }
                if (y > 0) {
                    val n = idx - rw
                    if (!visited[n] && prob[n] > DET_THRESH) {
                        visited[n] = true
                        queue[tail++] = n
                    }
                }
                if (y + 1 < rh) {
                    val n = idx + rw
                    if (!visited[n] && prob[n] > DET_THRESH) {
                        visited[n] = true
                        queue[tail++] = n
                    }
                }
            }

            if (count < DET_MIN_PIXELS) continue
            val meanScore = sumProb / count
            if (meanScore < DET_BOX_THRESH) continue

            val bw = maxX - minX + 1
            val bh = maxY - minY + 1
            if (bw < 3 || bh < 3) continue

            // Unclip expansion analogous to DBNet unclip_ratio ~ 1.6
            val padY = (bh * 0.32f).roundToInt().coerceAtLeast(2)
            val padX = (min(bw, bh) * 0.38f).roundToInt().coerceAtLeast(3)
            val x1 = ((minX - padX).coerceAtLeast(0) * scaleX).roundToInt().coerceIn(0, ow - 1)
            val y1 = ((minY - padY).coerceAtLeast(0) * scaleY).roundToInt().coerceIn(0, oh - 1)
            val x2 = ((maxX + padX + 1).coerceAtMost(rw) * scaleX).roundToInt().coerceIn(x1 + 1, ow)
            val y2 = ((maxY + padY + 1).coerceAtMost(rh) * scaleY).roundToInt().coerceIn(y1 + 1, oh)
            boxes.add(intArrayOf(x1, y1, x2, y2))
        }

        // Sort top-to-bottom (grouped by ~15px row bands), left-to-right
        boxes.sortWith(
            compareBy<IntArray> { ((it[1] + it[3]) / 2) / 15 }
                .thenBy { (it[0] + it[2]) / 2 },
        )
        return boxes
    }

    private fun runRecognition(crop: Bitmap): Pair<String, Double> {
        val session = recSession ?: throw CancellationException("OCR engine closed")
        val ratio = crop.width.toFloat() / max(crop.height, 1).toFloat()
        val rawW = (REC_HEIGHT * ratio).roundToInt()
        val targetW = (((rawW + 3) / 4) * 4).coerceIn(REC_MIN_WIDTH, REC_MAX_WIDTH)

        val resized = Bitmap.createScaledBitmap(crop, targetW, REC_HEIGHT, true)
        val pixels = IntArray(targetW * REC_HEIGHT)
        resized.getPixels(pixels, 0, targetW, 0, 0, targetW, REC_HEIGHT)
        if (resized !== crop) resized.recycle()

        val plane = targetW * REC_HEIGHT
        val inputData = FloatArray(3 * plane)
        // RGB order, (x/255 - 0.5) / 0.5 (exact VieSVTR config.json normalization)
        val scale = 2f / 255f
        for (i in 0 until plane) {
            val px = pixels[i]
            val r = ((px shr 16) and 0xFF) * scale - 1f
            val g = ((px shr 8) and 0xFF) * scale - 1f
            val b = (px and 0xFF) * scale - 1f
            inputData[i] = r
            inputData[plane + i] = g
            inputData[2 * plane + i] = b
        }

        val inputName = session.inputNames.first()
        OnnxTensor.createTensor(
            env,
            FloatBuffer.wrap(inputData),
            longArrayOf(1, 3, REC_HEIGHT.toLong(), targetW.toLong()),
        ).use { tensor ->
            session.run(mapOf(inputName to tensor)).use { results ->
                val outTensor = results[0] as OnnxTensor
                val shape = outTensor.info.shape
                val fb = outTensor.floatBuffer
                val flat = FloatArray(fb.remaining())
                fb.get(flat)

                // Support [1, T, C] or [T, 1, C]
                val numClasses = shape.last().toInt()
                val timeSteps = if (shape.size == 3) {
                    if (shape[0] == 1L) shape[1].toInt() else shape[0].toInt()
                } else {
                    flat.size / numClasses
                }

                return ctcGreedyDecode(flat, timeSteps, numClasses)
            }
        }
    }

    private fun ctcGreedyDecode(logits: FloatArray, timeSteps: Int, numClasses: Int): Pair<String, Double> {
        val sb = StringBuilder()
        var prevIdx = -1
        var confSum = 0.0
        var charCount = 0

        for (t in 0 until timeSteps) {
            val offset = t * numClasses
            var bestIdx = 0
            var maxLogit = logits[offset]
            for (c in 1 until numClasses) {
                val v = logits[offset + c]
                if (v > maxLogit) {
                    maxLogit = v
                    bestIdx = c
                }
            }
            if (bestIdx != 0 && bestIdx != prevIdx) {
                val vocabIdx = bestIdx - 1
                if (vocabIdx in VOCAB.indices) {
                    sb.append(VOCAB[vocabIdx])
                    // Softmax probability of winning class
                    var sumExp = 0.0
                    for (c in 0 until numClasses) {
                        sumExp += exp((logits[offset + c] - maxLogit).toDouble())
                    }
                    confSum += 1.0 / sumExp
                    charCount++
                }
            }
            prevIdx = bestIdx
        }

        val avgConf = if (charCount > 0) confSum / charCount else 0.0
        return Pair(sb.toString(), avgConf)
    }

    fun close() {
        closed = true
        recPool?.shutdownNow()
        recPool = null
        detSession?.close()
        recSession?.close()
        kieEngine.close()
        detSession = null
        recSession = null
    }
}
