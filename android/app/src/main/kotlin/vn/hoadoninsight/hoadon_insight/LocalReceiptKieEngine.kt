package vn.hoadoninsight.hoadon_insight

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import org.json.JSONObject
import java.io.File
import java.nio.LongBuffer
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * On-device 2D Layout-mMiniLM v2 KIE engine (`ocr/layout_kie_int8.onnx`, 16.62 MB).
 *
 * Predicts 6-class probabilities per OCR box:
 *   0=OTHER, 1=SELLER, 2=ADDRESS, 3=TIMESTAMP, 4=TOTAL_KEY, 5=TOTAL_VAL
 * Uses reading-order v2 (X-overlap guard < 0.30), greedy SentencePiece over
 * `ocr/layout_kie_vocab.json`, and head+tail truncation (<= 512 tokens).
 */
/**
 * [threads] is the ONNX Runtime intra-op thread count (the device benchmark
 * sweeps 1/2/4; the app uses 4).
 */
class LocalReceiptKieEngine(
    private val context: Context,
    private val threads: Int = 4,
    private val kieModelFile: File? = null,
    private val disableArena: Boolean = false,
) {

    companion object {
        private val MODEL_ASSET = ModelSet.ocrKie
        private const val VOCAB_ASSET = "ocr/layout_kie_vocab.json"
        private const val MAX_SEQ_LEN = 512
        private const val HEAD_BUDGET = 240
        private const val TAIL_BUDGET = 270
        private const val NUM_CLASSES = 6
        private const val MAX_PIECE_LEN = 14
    }

    private data class VocabData(
        val token2Id: Map<String, Long>,
        val clsId: Long,
        val sepId: Long,
        val unkId: Long,
    )

    private val env: OrtEnvironment = OrtEnvironment.getEnvironment()
    @Volatile private var session: OrtSession? = null
    @Volatile private var vocab: VocabData? = null
    private val initLock = Any()

    fun warmUp() = ensureInitialized()

    private fun ensureInitialized() {
        if (session != null && vocab != null) return
        synchronized(initLock) {
            if (vocab == null) {
                vocab = loadVocab()
            }
            if (session == null) {
                val modelFile = kieModelFile ?: copyAssetToCache(MODEL_ASSET, "${ModelSet.baseName(MODEL_ASSET)}.onnx")
                val opts = OrtSession.SessionOptions().apply {
                    setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                    setIntraOpNumThreads(threads)
                    if (disableArena) setCPUArenaAllocator(false)
                }
                session = env.createSession(modelFile.absolutePath, opts)
            }
        }
    }

    private fun copyAssetToCache(assetPath: String, cacheName: String): File {
        val dir = File(context.cacheDir, "ocr_models").apply { mkdirs() }
        val outFile = File(dir, cacheName)
        val expectedLen = try {
            context.assets.openFd(assetPath).use { it.length }
        } catch (_: Throwable) {
            -1L
        }
        if (outFile.isFile && (expectedLen <= 0L || outFile.length() == expectedLen)) {
            return outFile
        }
        context.assets.open(assetPath).use { input ->
            outFile.outputStream().use { output -> input.copyTo(output) }
        }
        return outFile
    }

    private fun loadVocab(): VocabData {
        val raw = context.assets.open(VOCAB_ASSET).bufferedReader(Charsets.UTF_8).use { it.readText() }
        val root = JSONObject(raw)
        val sp = root.getJSONObject("special_ids")
        val t2iObj = root.getJSONObject("token2id")
        val map = HashMap<String, Long>(t2iObj.length() * 2)
        val keys = t2iObj.keys()
        while (keys.hasNext()) {
            val k = keys.next()
            map[k] = t2iObj.getLong(k)
        }
        return VocabData(
            token2Id = map,
            clsId = sp.getLong("cls"),
            sepId = sp.getLong("sep"),
            unkId = sp.getLong("unk"),
        )
    }

    private fun xOverlapRatio(a: OcrLineResult, b: OcrLineResult): Double {
        val inter = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
        val minW = max(1.0, min(a.x2 - a.x1, b.x2 - b.x1))
        return inter / minW
    }

    /** Reading-order v2: row clustering with X-overlap guard (< 0.30) to avoid merging stacked tilted lines. */
    private fun sortReadingOrder(lines: List<OcrLineResult>): List<OcrLineResult> {
        if (lines.size <= 1) return lines
        val heights = lines.map { max(1.0, it.y2 - it.y1) }.sorted()
        val mid = heights.size / 2
        val medH = if (heights.size % 2 == 1) heights[mid] else 0.5 * (heights[mid - 1] + heights[mid])
        val rowThresh = max(6.0, 0.50 * medH)

        val sorted = lines.sortedWith(
            compareBy<OcrLineResult> { 0.5 * (it.y1 + it.y2) }.thenBy { it.x1 },
        )
        val rows = ArrayList<MutableList<OcrLineResult>>()
        val rowMeans = ArrayList<Double>()
        for (item in sorted) {
            val yc = 0.5 * (item.y1 + item.y2)
            val canMerge = rows.isNotEmpty() &&
                abs(yc - rowMeans.last()) <= rowThresh &&
                rows.last().all { xOverlapRatio(item, it) < 0.30 }
            if (canMerge) {
                val r = rows.last()
                r.add(item)
                rowMeans[rowMeans.lastIndex] = r.sumOf { 0.5 * (it.y1 + it.y2) } / r.size
            } else {
                rows.add(mutableListOf(item))
                rowMeans.add(yc)
            }
        }
        val out = ArrayList<OcrLineResult>(lines.size)
        for (r in rows) {
            r.sortBy { it.x1 }
            out.addAll(r)
        }
        return out
    }

    private fun encodeGreedySentencePiece(text: String, v: VocabData): LongArray {
        val trimmed = text.trim()
        if (trimmed.isEmpty()) return LongArray(0)
        val sb = StringBuilder(trimmed.length + 1)
        sb.append('\u2581')
        var inSpace = false
        for (ch in trimmed) {
            if (ch.isWhitespace()) {
                if (!inSpace) {
                    sb.append('\u2581')
                    inSpace = true
                }
            } else {
                sb.append(ch)
                inSpace = false
            }
        }
        val s = sb.toString()
        val ids = ArrayList<Long>(s.length)
        var i = 0
        val n = s.length
        while (i < n) {
            var end = min(n, i + MAX_PIECE_LEN)
            var matched: Long? = null
            while (end > i) {
                val sub = s.substring(i, end)
                val hit = v.token2Id[sub]
                if (hit != null) {
                    matched = hit
                    break
                }
                end--
            }
            if (matched != null) {
                ids.add(matched)
                i = end
            } else {
                ids.add(v.unkId)
                i++
            }
        }
        return ids.toLongArray()
    }

    /**
     * Annotates OCR lines (sorted in reading order v2) with 6-class KIE probabilities.
     * Returns (annotatedLines, kieMs).
     */
    fun annotate(
        imageWidth: Int,
        imageHeight: Int,
        lines: List<OcrLineResult>,
    ): Pair<List<OcrLineResult>, Long> {
        if (lines.isEmpty()) return Pair(lines, 0L)
        ensureInitialized()
        val sess = session!!
        val v = vocab!!

        val t0 = System.nanoTime()
        val ordered = sortReadingOrder(lines)
        val w = max(1.0, imageWidth.toDouble())
        val h = max(1.0, imageHeight.toDouble())

        val allIds = ArrayList<Long>(256)
        val allBoxes = ArrayList<LongArray>(256)
        val allBoxIdx = ArrayList<Int>(256)

        for (bi in ordered.indices) {
            val l = ordered[bi]
            val rx1 = ((l.x1 / w) * 1000.0).roundToInt().coerceIn(0, 1000).toLong()
            val ry1 = ((l.y1 / h) * 1000.0).roundToInt().coerceIn(0, 1000).toLong()
            val rx2 = ((l.x2 / w) * 1000.0).roundToInt().coerceIn(0, 1000).toLong()
            val ry2 = ((l.y2 / h) * 1000.0).roundToInt().coerceIn(0, 1000).toLong()
            val bb = longArrayOf(min(rx1, rx2), min(ry1, ry2), max(rx1, rx2), max(ry1, ry2))
            val tids = encodeGreedySentencePiece(l.text, v)
            for (tid in tids) {
                allIds.add(tid)
                allBoxes.add(bb)
                allBoxIdx.add(bi)
            }
        }

        val budget = MAX_SEQ_LEN - 2
        val keptIds: List<Long>
        val keptBoxes: List<LongArray>
        val keptBoxIdx: List<Int>
        if (allIds.size > budget) {
            val tailStart = allIds.size - TAIL_BUDGET
            keptIds = allIds.subList(0, HEAD_BUDGET) + allIds.subList(tailStart, allIds.size)
            keptBoxes = allBoxes.subList(0, HEAD_BUDGET) + allBoxes.subList(tailStart, allBoxes.size)
            keptBoxIdx = allBoxIdx.subList(0, HEAD_BUDGET) + allBoxIdx.subList(tailStart, allBoxIdx.size)
        } else {
            keptIds = allIds
            keptBoxes = allBoxes
            keptBoxIdx = allBoxIdx
        }

        val seqLen = keptIds.size + 2
        val inputIds = LongArray(seqLen)
        val attnMask = LongArray(seqLen) { 1L }
        val bboxFlat = LongArray(seqLen * 4)
        val tokBoxIdx = IntArray(seqLen) { -1 }

        inputIds[0] = v.clsId
        inputIds[seqLen - 1] = v.sepId
        val lastOff = (seqLen - 1) * 4
        bboxFlat[lastOff] = 1000L
        bboxFlat[lastOff + 1] = 1000L
        bboxFlat[lastOff + 2] = 1000L
        bboxFlat[lastOff + 3] = 1000L

        for (i in keptIds.indices) {
            val pos = i + 1
            inputIds[pos] = keptIds[i]
            tokBoxIdx[pos] = keptBoxIdx[i]
            val bb = keptBoxes[i]
            val off = pos * 4
            bboxFlat[off] = bb[0]
            bboxFlat[off + 1] = bb[1]
            bboxFlat[off + 2] = bb[2]
            bboxFlat[off + 3] = bb[3]
        }

        val idsTensor = OnnxTensor.createTensor(env, LongBuffer.wrap(inputIds), longArrayOf(1, seqLen.toLong()))
        val maskTensor = OnnxTensor.createTensor(env, LongBuffer.wrap(attnMask), longArrayOf(1, seqLen.toLong()))
        val bboxTensor = OnnxTensor.createTensor(env, LongBuffer.wrap(bboxFlat), longArrayOf(1, seqLen.toLong(), 4))

        val boxSums = Array(ordered.size) { DoubleArray(NUM_CLASSES) }
        val boxCnts = IntArray(ordered.size)

        try {
            sess.run(
                mapOf(
                    "input_ids" to idsTensor,
                    "attention_mask" to maskTensor,
                    "bbox" to bboxTensor,
                ),
            ).use { res ->
                @Suppress("UNCHECKED_CAST")
                val logits = (res[0].value as Array<Array<FloatArray>>)[0] // [seqLen][6]
                for (ti in 0 until seqLen) {
                    val bi = tokBoxIdx[ti]
                    if (bi < 0 || bi >= ordered.size) continue
                    val lg = logits[ti]
                    var maxV = Float.NEGATIVE_INFINITY
                    for (c in 0 until NUM_CLASSES) if (lg[c] > maxV) maxV = lg[c]
                    var sumExp = 0.0
                    val exps = DoubleArray(NUM_CLASSES)
                    for (c in 0 until NUM_CLASSES) {
                        val e = exp((lg[c] - maxV).toDouble())
                        exps[c] = e
                        sumExp += e
                    }
                    val inv = if (sumExp > 0.0) 1.0 / sumExp else 1.0
                    val dst = boxSums[bi]
                    for (c in 0 until NUM_CLASSES) dst[c] += exps[c] * inv
                    boxCnts[bi]++
                }
            }
        } finally {
            idsTensor.close()
            maskTensor.close()
            bboxTensor.close()
        }

        val annotated = ArrayList<OcrLineResult>(ordered.size)
        for (bi in ordered.indices) {
            val probs = if (boxCnts[bi] > 0) {
                val inv = 1.0 / boxCnts[bi]
                List(NUM_CLASSES) { c -> boxSums[bi][c] * inv }
            } else {
                listOf(1.0, 0.0, 0.0, 0.0, 0.0, 0.0)
            }
            annotated.add(ordered[bi].copy(kieProbs = probs))
        }
        val kieMs = (System.nanoTime() - t0) / 1_000_000L
        return Pair(annotated, kieMs)
    }

    fun close() {
        synchronized(initLock) {
            session?.close()
            session = null
        }
    }
}
