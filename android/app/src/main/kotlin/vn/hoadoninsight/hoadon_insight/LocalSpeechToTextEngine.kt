package vn.hoadoninsight.hoadon_insight

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.nio.LongBuffer
import java.util.Locale
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin

data class LocalSpeechResult(
    val text: String,
    val audioMs: Long,
    val vadMs: Long,
    val encodeMs: Long,
    val decodeMs: Long,
    val totalMs: Long,
    val modelName: String,
)

/**
 * 100% offline Android ONNX Speech-to-Text + Neural VAD engine:
 *   1) Silero VAD v5 (`voice/silero_vad.onnx`, 2.10 MB) — trims leading/trailing silence & skips empty clips
 *   2) Zipformer-30M-RNNT-6000h (INT8 for the app; FP32 can be selected by device benchmark):
 *      - `voice/zipformer_encoder_int8.onnx` (26.77 MB)
 *      - `voice/zipformer_decoder_int8.onnx` (1.25 MB)
 *      - `voice/zipformer_joiner_int8.onnx`  (1.00 MB)
 *      - `voice/tokens.txt`                  (20 KB, 2,000 Vietnamese SentencePiece BPE tokens)
 *   3) Pure-Kotlin Kaldi 80-bin Log-Mel Fbank (Povey window, preemph 0.97, 512-pt Radix-2 FFT).
 */
/** [encoderThreads] is the ONNX Runtime thread count of the Zipformer encoder. */
class LocalSpeechToTextEngine(
    private val context: Context,
    private val encoderThreads: Int = 4,
    private val benchmarkFp32: Boolean = false,
) {

    companion object {
        private const val VAD_ASSET = "voice/silero_vad.onnx"
        private const val ENC_ASSET = "voice/zipformer_encoder_int8.onnx"
        private const val DEC_ASSET = "voice/zipformer_decoder_int8.onnx"
        private const val JOI_ASSET = "voice/zipformer_joiner_int8.onnx"
        private const val ENC_FP32_ASSET = "bench_models/voice/zipformer_encoder_fp32.onnx"
        private const val DEC_FP32_ASSET = "bench_models/voice/zipformer_decoder_fp32.onnx"
        private const val JOI_FP32_ASSET = "bench_models/voice/zipformer_joiner_fp32.onnx"
        private const val TOKENS_ASSET = "voice/tokens.txt"
        private const val MODEL_NAME = "silero_vad+zipformer_30m_vi_int8"
        private const val MODEL_FP32_NAME = "silero_vad+zipformer_30m_vi_fp32"

        private const val SAMPLE_RATE = 16000
        private const val FRAME_LEN = 400
        private const val FRAME_SHIFT = 160
        private const val FFT_SIZE = 512
        private const val NUM_MEL_BINS = 80
        private const val LOW_FREQ = 20.0
        private const val HIGH_FREQ = 7600.0
        private const val PREEMPH = 0.97f
        private const val TAIL_PAD_SAMPLES = 4800 // 0.3s tail flush for final syllable

        private const val BLANK_ID = 0L
        private const val CONTEXT_SIZE = 2
        private const val VAD_CHUNK_SAMPLES = 512
        private const val VAD_CONTEXT_SAMPLES = 64
        private const val VAD_THRESH = 0.35f
        private const val VAD_PAD_MS = 250
        private val VI_LOCALE = Locale.forLanguageTag("vi-VN")
    }

    private val env: OrtEnvironment = OrtEnvironment.getEnvironment()
    private val modelName = if (benchmarkFp32) MODEL_FP32_NAME else MODEL_NAME
    @Volatile private var vadSession: OrtSession? = null
    @Volatile private var encSession: OrtSession? = null
    @Volatile private var decSession: OrtSession? = null
    @Volatile private var joiSession: OrtSession? = null
    @Volatile private var idToToken: Array<String>? = null
    private val initLock = Any()

    // Precomputed Kaldi Fbank tables (exact mirror of build_local_zipformer_int8.py)
    private val poveyWindow: FloatArray by lazy {
        FloatArray(FRAME_LEN) { n ->
            (0.5 - 0.5 * cos(2.0 * PI * n / (FRAME_LEN - 1))).pow(0.85).toFloat()
        }
    }

    private val melBanks: Array<FloatArray> by lazy {
        val numFftBins = FFT_SIZE / 2
        val fftBinWidth = SAMPLE_RATE.toDouble() / FFT_SIZE.toDouble()
        val melLow = hzToMel(LOW_FREQ)
        val melHigh = hzToMel(HIGH_FREQ)
        val melDelta = (melHigh - melLow) / (NUM_MEL_BINS + 1)
        Array(NUM_MEL_BINS) { b ->
            val leftMel = melLow + b * melDelta
            val centerMel = melLow + (b + 1) * melDelta
            val rightMel = melLow + (b + 2) * melDelta
            FloatArray(numFftBins + 1) { k ->
                if (k >= numFftBins) {
                    0f
                } else {
                    val mel = hzToMel(fftBinWidth * k)
                    if (mel > leftMel && mel < rightMel) {
                        val w = if (mel <= centerMel) {
                            (mel - leftMel) / (centerMel - leftMel)
                        } else {
                            (rightMel - mel) / (rightMel - centerMel)
                        }
                        w.toFloat()
                    } else {
                        0f
                    }
                }
            }
        }
    }

    private fun hzToMel(f: Double): Double = 1127.0 * ln(1.0 + f / 700.0)

    private fun ensureInitialized() {
        if (vadSession != null && encSession != null && decSession != null && joiSession != null && idToToken != null) {
            return
        }
        synchronized(initLock) {
            val encoderAsset = if (benchmarkFp32) ENC_FP32_ASSET else ENC_ASSET
            val decoderAsset = if (benchmarkFp32) DEC_FP32_ASSET else DEC_ASSET
            val joinerAsset = if (benchmarkFp32) JOI_FP32_ASSET else JOI_ASSET
            val precision = if (benchmarkFp32) "fp32" else "int8"
            if (idToToken == null) {
                idToToken = loadTokens()
            }
            if (vadSession == null) {
                val f = copyAssetToCache(VAD_ASSET, "silero_vad.onnx")
                val opts = OrtSession.SessionOptions().apply {
                    setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                    setIntraOpNumThreads(2)
                }
                vadSession = env.createSession(f.absolutePath, opts)
            }
            if (encSession == null) {
                val f = copyAssetToCache(encoderAsset, "zipformer_encoder_$precision.onnx")
                val opts = OrtSession.SessionOptions().apply {
                    setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                    setIntraOpNumThreads(encoderThreads)
                }
                encSession = env.createSession(f.absolutePath, opts)
            }
            if (decSession == null) {
                val f = copyAssetToCache(decoderAsset, "zipformer_decoder_$precision.onnx")
                val opts = OrtSession.SessionOptions().apply {
                    setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                    setIntraOpNumThreads(2)
                }
                decSession = env.createSession(f.absolutePath, opts)
            }
            if (joiSession == null) {
                val f = copyAssetToCache(joinerAsset, "zipformer_joiner_$precision.onnx")
                val opts = OrtSession.SessionOptions().apply {
                    setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                    setIntraOpNumThreads(2)
                }
                joiSession = env.createSession(f.absolutePath, opts)
            }
        }
    }

    private fun copyAssetToCache(assetPath: String, cacheName: String): File {
        val dir = File(context.cacheDir, "voice_models").apply { mkdirs() }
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

    private fun loadTokens(): Array<String> {
        val pairs = ArrayList<Pair<Int, String>>(2048)
        var maxId = 0
        context.assets.open(TOKENS_ASSET).bufferedReader(Charsets.UTF_8).useLines { lines ->
            for (line in lines) {
                val trimmed = line.trim()
                if (trimmed.isEmpty()) continue
                val sep = trimmed.lastIndexOf(' ')
                if (sep <= 0) continue
                val tok = trimmed.substring(0, sep).trim()
                val id = trimmed.substring(sep + 1).trim().toIntOrNull() ?: continue
                if (id > maxId) maxId = id
                pairs.add(id to tok)
            }
        }
        val table = Array(maxId + 1) { "" }
        for ((id, tok) in pairs) {
            if (id in table.indices) table[id] = tok
        }
        return table
    }

    /**
     * Parses 16-bit PCM WAV bytes into mono 16 kHz float32 samples in [-1.0, 1.0].
     */
    private fun parseWavTo16kMono(wavBytes: ByteArray): FloatArray {
        if (wavBytes.size < 44) return FloatArray(0)
        val bb = ByteBuffer.wrap(wavBytes).order(ByteOrder.LITTLE_ENDIAN)
        var pos = 12
        var channels = 1
        var sampleRate = SAMPLE_RATE
        var bitsPerSample = 16
        var dataOffset = -1
        var dataSize = 0

        while (pos + 8 <= wavBytes.size) {
            val id = String(wavBytes, pos, 4, Charsets.US_ASCII)
            val chunkSize = bb.getInt(pos + 4)
            val payloadStart = pos + 8
            if (chunkSize < 0 || payloadStart + chunkSize > wavBytes.size) {
                if (id == "data" && payloadStart < wavBytes.size) {
                    dataOffset = payloadStart
                    dataSize = wavBytes.size - payloadStart
                }
                break
            }
            if (id == "fmt " && chunkSize >= 16) {
                channels = bb.getShort(payloadStart + 2).toInt().coerceAtLeast(1)
                sampleRate = bb.getInt(payloadStart + 4).coerceAtLeast(8000)
                bitsPerSample = bb.getShort(payloadStart + 14).toInt()
            } else if (id == "data") {
                dataOffset = payloadStart
                dataSize = chunkSize
                break
            }
            pos = payloadStart + chunkSize + (chunkSize and 1)
        }

        if (dataOffset < 0 || dataSize <= 0 || bitsPerSample != 16) return FloatArray(0)
        val frameBytes = channels * 2
        val totalFrames = dataSize / frameBytes
        if (totalFrames <= 0) return FloatArray(0)

        val mono = FloatArray(totalFrames)
        var offset = dataOffset
        for (i in 0 until totalFrames) {
            var sum = 0f
            for (c in 0 until channels) {
                sum += bb.getShort(offset).toFloat() / 32768.0f
                offset += 2
            }
            mono[i] = sum / channels
        }
        if (sampleRate == SAMPLE_RATE) return mono

        val outLen = ((totalFrames.toLong() * SAMPLE_RATE) / sampleRate).toInt().coerceAtLeast(1)
        val resampled = FloatArray(outLen)
        val ratio = sampleRate.toDouble() / SAMPLE_RATE.toDouble()
        for (i in 0 until outLen) {
            val srcPos = i * ratio
            val i0 = srcPos.toInt().coerceIn(0, totalFrames - 1)
            val i1 = (i0 + 1).coerceIn(0, totalFrames - 1)
            val frac = (srcPos - i0).toFloat()
            resampled[i] = mono[i0] * (1f - frac) + mono[i1] * frac
        }
        return resampled
    }

    /**
     * Runs Silero VAD v5 (512-sample chunks + 64-sample context) to trim leading/trailing silence.
     */
    private fun runSileroVadTrim(pcm: FloatArray): FloatArray {
        val sess = vadSession ?: return pcm
        if (pcm.size < VAD_CHUNK_SAMPLES) return FloatArray(0)

        val state = FloatArray(2 * 1 * 128)
        val contextBuf = FloatArray(VAD_CONTEXT_SAMPLES)
        val chunkInput = FloatArray(VAD_CONTEXT_SAMPLES + VAD_CHUNK_SAMPLES)
        val srTensor = OnnxTensor.createTensor(env, LongBuffer.wrap(longArrayOf(SAMPLE_RATE.toLong())), longArrayOf())

        var firstSpeechStart = -1
        var lastSpeechEnd = -1
        var maxProb = 0f

        try {
            var start = 0
            while (start < pcm.size) {
                val end = min(pcm.size, start + VAD_CHUNK_SAMPLES)
                System.arraycopy(contextBuf, 0, chunkInput, 0, VAD_CONTEXT_SAMPLES)
                val copyLen = end - start
                System.arraycopy(pcm, start, chunkInput, VAD_CONTEXT_SAMPLES, copyLen)
                if (copyLen < VAD_CHUNK_SAMPLES) {
                    chunkInput.fill(0f, VAD_CONTEXT_SAMPLES + copyLen, chunkInput.size)
                }
                System.arraycopy(chunkInput, chunkInput.size - VAD_CONTEXT_SAMPLES, contextBuf, 0, VAD_CONTEXT_SAMPLES)

                val inTensor = OnnxTensor.createTensor(
                    env,
                    FloatBuffer.wrap(chunkInput),
                    longArrayOf(1, chunkInput.size.toLong()),
                )
                val stateTensor = OnnxTensor.createTensor(
                    env,
                    FloatBuffer.wrap(state),
                    longArrayOf(2, 1, 128),
                )
                val out = sess.run(
                    mapOf("input" to inTensor, "state" to stateTensor, "sr" to srTensor),
                )
                out.use { res ->
                    @Suppress("UNCHECKED_CAST")
                    val prob = (res[0].value as Array<FloatArray>)[0][0]
                    if (prob > maxProb) maxProb = prob
                    if (prob >= VAD_THRESH) {
                        if (firstSpeechStart < 0) firstSpeechStart = start
                        lastSpeechEnd = end
                    }
                    @Suppress("UNCHECKED_CAST")
                    val nextState3d = res[1].value as Array<Array<FloatArray>>
                    var dst = 0
                    for (d0 in 0 until 2) {
                        System.arraycopy(nextState3d[d0][0], 0, state, dst, 128)
                        dst += 128
                    }
                }
                inTensor.close()
                stateTensor.close()
                start += VAD_CHUNK_SAMPLES
            }
        } finally {
            srTensor.close()
        }

        if (firstSpeechStart < 0) {
            return if (maxProb < 0.18f) FloatArray(0) else pcm
        }
        val padSamples = (VAD_PAD_MS * SAMPLE_RATE) / 1000
        val s0 = max(0, firstSpeechStart - padSamples)
        val s1 = min(pcm.size, lastSpeechEnd + padSamples)
        return pcm.copyOfRange(s0, s1)
    }

    /** In-place iterative Radix-2 Cooley-Tukey FFT (N must be power of 2, here 512). */
    private fun fft512(re: FloatArray, im: FloatArray) {
        val n = FFT_SIZE
        var j = 0
        for (i in 1 until n) {
            var bit = n shr 1
            while (j and bit != 0) {
                j = j xor bit
                bit = bit shr 1
            }
            j = j xor bit
            if (i < j) {
                val tr = re[i]; re[i] = re[j]; re[j] = tr
                val ti = im[i]; im[i] = im[j]; im[j] = ti
            }
        }
        var len = 2
        while (len <= n) {
            val half = len shr 1
            val ang = -2.0 * PI / len
            val wLenRe = cos(ang).toFloat()
            val wLenIm = sin(ang).toFloat()
            var i = 0
            while (i < n) {
                var wRe = 1f
                var wIm = 0f
                for (k in 0 until half) {
                    val uRe = re[i + k]
                    val uIm = im[i + k]
                    val vRe = re[i + k + half] * wRe - im[i + k + half] * wIm
                    val vIm = re[i + k + half] * wIm + im[i + k + half] * wRe
                    re[i + k] = uRe + vRe
                    im[i + k] = uIm + vIm
                    re[i + k + half] = uRe - vRe
                    im[i + k + half] = uIm - vIm
                    val nextWRe = wRe * wLenRe - wIm * wLenIm
                    wIm = wRe * wLenIm + wIm * wLenRe
                    wRe = nextWRe
                }
                i += len
            }
            len = len shl 1
        }
    }

    /** Extracts Kaldi-compatible 80-bin Log-Mel Fbank features [numFrames, 80] flattened. */
    private fun extractKaldiFbank(pcm: FloatArray): Pair<FloatArray, Int> {
        val nSamples = pcm.size
        val numFrames = (nSamples + FRAME_SHIFT / 2) / FRAME_SHIFT
        if (numFrames <= 0) return FloatArray(NUM_MEL_BINS) to 1

        val win = poveyWindow
        val banks = melBanks
        val feats = FloatArray(numFrames * NUM_MEL_BINS)
        val frame = FloatArray(FRAME_LEN)
        val re = FloatArray(FFT_SIZE)
        val im = FloatArray(FFT_SIZE)
        val power = FloatArray(FFT_SIZE / 2 + 1)

        for (t in 0 until numFrames) {
            val start = t * FRAME_SHIFT + (FRAME_SHIFT / 2) - (FRAME_LEN / 2)
            var sum = 0f
            for (i in 0 until FRAME_LEN) {
                var idx = start + i
                while (idx < 0 || idx >= nSamples) {
                    if (idx < 0) idx = -idx - 1
                    if (idx >= nSamples) idx = 2 * nSamples - 1 - idx
                    if (nSamples == 1) {
                        idx = 0
                        break
                    }
                }
                val v = pcm[idx]
                frame[i] = v
                sum += v
            }
            val mean = sum / FRAME_LEN
            for (i in 0 until FRAME_LEN) frame[i] -= mean

            re.fill(0f)
            im.fill(0f)
            re[0] = (frame[0] - PREEMPH * frame[0]) * win[0]
            for (i in 1 until FRAME_LEN) {
                re[i] = (frame[i] - PREEMPH * frame[i - 1]) * win[i]
            }
            fft512(re, im)

            val halfBins = FFT_SIZE / 2
            for (k in 0..halfBins) {
                power[k] = re[k] * re[k] + im[k] * im[k]
            }
            val rowOff = t * NUM_MEL_BINS
            for (b in 0 until NUM_MEL_BINS) {
                val w = banks[b]
                var energy = 0f
                for (k in 0..halfBins) {
                    val wk = w[k]
                    if (wk != 0f) energy += wk * power[k]
                }
                feats[rowOff + b] = ln(max(energy, 1.1920929e-7f))
            }
        }
        return feats to numFrames
    }

    fun transcribeWav(wavBytes: ByteArray, locale: String = "vi-VN"): LocalSpeechResult {
        ensureInitialized()
        val enc = encSession!!
        val dec = decSession!!
        val joi = joiSession!!
        val tokTable = idToToken!!

        val tStart = System.nanoTime()
        val rawPcm = parseWavTo16kMono(wavBytes)
        val audioMs = (rawPcm.size * 1000L) / SAMPLE_RATE
        if (rawPcm.isEmpty()) {
            val totalMs = (System.nanoTime() - tStart) / 1_000_000L
            return LocalSpeechResult("", audioMs, 0L, 0L, 0L, totalMs, modelName)
        }

        // 1. Silero Neural VAD silence trimming
        val tVad0 = System.nanoTime()
        val trimmedPcm = runSileroVadTrim(rawPcm)
        val vadMs = (System.nanoTime() - tVad0) / 1_000_000L
        if (trimmedPcm.size < 800) {
            val totalMs = (System.nanoTime() - tStart) / 1_000_000L
            return LocalSpeechResult("", audioMs, vadMs, 0L, 0L, totalMs, modelName)
        }

        // 2. Kaldi 80-bin Fbank + Zipformer Encoder
        val tEnc0 = System.nanoTime()
        val paddedPcm = FloatArray(trimmedPcm.size + TAIL_PAD_SAMPLES)
        System.arraycopy(trimmedPcm, 0, paddedPcm, 0, trimmedPcm.size)
        val (fbankFlat, numFrames) = extractKaldiFbank(paddedPcm)

        val xTensor = OnnxTensor.createTensor(
            env,
            FloatBuffer.wrap(fbankFlat),
            longArrayOf(1, numFrames.toLong(), NUM_MEL_BINS.toLong()),
        )
        val xLensTensor = OnnxTensor.createTensor(
            env,
            LongBuffer.wrap(longArrayOf(numFrames.toLong())),
            longArrayOf(1),
        )
        val encOutRes = try {
            enc.run(mapOf("x" to xTensor, "x_lens" to xLensTensor))
        } finally {
            xTensor.close()
            xLensTensor.close()
        }
        val encodeMs = (System.nanoTime() - tEnc0) / 1_000_000L

        // 3. RNN-T Greedy Search (Decoder + Joiner)
        val tDec0 = System.nanoTime()
        val hyps = ArrayList<Long>(64).apply {
            repeat(CONTEXT_SIZE) { add(BLANK_ID) }
        }

        fun runDecoder(ctx0: Long, ctx1: Long): FloatArray {
            val yT = OnnxTensor.createTensor(env, LongBuffer.wrap(longArrayOf(ctx0, ctx1)), longArrayOf(1, 2))
            val res = try {
                dec.run(mapOf("y" to yT))
            } finally {
                yT.close()
            }
            return res.use { r ->
                val v = r[0].value
                when (v) {
                    is Array<*> -> {
                        val first = v[0]
                        if (first is FloatArray) {
                            first.copyOf()
                        } else {
                            @Suppress("UNCHECKED_CAST")
                            (first as Array<FloatArray>)[0].copyOf()
                        }
                    }
                    else -> FloatArray(512)
                }
            }
        }

        encOutRes.use { res ->
            @Suppress("UNCHECKED_CAST")
            val encFrames = (res[0].value as Array<Array<FloatArray>>)[0] // [T_out][512]
            val encOutLens = (res[1].value as LongArray)[0].toInt().coerceAtMost(encFrames.size)

            var decOut = runDecoder(BLANK_ID, BLANK_ID)
            for (t in 0 until encOutLens) {
                val frameVec = encFrames[t]
                val encFrameT = OnnxTensor.createTensor(
                    env,
                    FloatBuffer.wrap(frameVec),
                    longArrayOf(1, frameVec.size.toLong()),
                )
                val decOutT = OnnxTensor.createTensor(
                    env,
                    FloatBuffer.wrap(decOut),
                    longArrayOf(1, decOut.size.toLong()),
                )
                val bestId = try {
                    joi.run(mapOf("encoder_out" to encFrameT, "decoder_out" to decOutT)).use { jr ->
                        @Suppress("UNCHECKED_CAST")
                        val logits = (jr[0].value as Array<FloatArray>)[0]
                        var idx = 0
                        var maxV = Float.NEGATIVE_INFINITY
                        for (i in logits.indices) {
                            if (logits[i] > maxV) {
                                maxV = logits[i]
                                idx = i
                            }
                        }
                        idx.toLong()
                    }
                } finally {
                    encFrameT.close()
                    decOutT.close()
                }
                if (bestId != BLANK_ID) {
                    hyps.add(bestId)
                    decOut = runDecoder(hyps[hyps.size - 2], hyps[hyps.size - 1])
                }
            }
        }
        val decodeMs = (System.nanoTime() - tDec0) / 1_000_000L

        val sb = StringBuilder()
        for (i in CONTEXT_SIZE until hyps.size) {
            val id = hyps[i].toInt()
            if (id in tokTable.indices) sb.append(tokTable[id])
        }
        val rawText = sb.toString().replace('\u2581', ' ').trim()
        val transcript = if (rawText.isEmpty()) {
            ""
        } else {
            val lower = rawText.lowercase(VI_LOCALE)
            lower.replaceFirstChar { it.titlecase(VI_LOCALE) }
        }
        val totalMs = (System.nanoTime() - tStart) / 1_000_000L
        return LocalSpeechResult(
            text = transcript,
            audioMs = audioMs,
            vadMs = vadMs,
            encodeMs = encodeMs,
            decodeMs = decodeMs,
            totalMs = totalMs,
            modelName = modelName,
        )
    }

    fun close() {
        synchronized(initLock) {
            vadSession?.close()
            encSession?.close()
            decSession?.close()
            joiSession?.close()
            vadSession = null
            encSession = null
            decSession = null
            joiSession = null
        }
    }
}
