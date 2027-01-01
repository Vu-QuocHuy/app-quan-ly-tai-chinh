package vn.hoadoninsight.hoadon_insight

import android.content.Context

/** One ONNX file shipped in the APK. */
data class ModelFile(val part: String, val asset: String)

/**
 * The recognizer files and OCR schedule of this build. Every build runs the
 * optimized set except the "Trước tối ưu" demo app, which runs the models as
 * they were before compression and reads receipt lines one after another.
 */
object ModelSet {
    val variant: String = BuildConfig.DEMO_VARIANT
    private val before = variant == "before"
    private val suffix = if (before) "fp32" else "int8"

    val precision = if (before) "FP32" else "INT8"
    val ocrRecognizer = if (before) "ocr/viesvtr_fp32.onnx" else "ocr/viesvtr_int8_static.onnx"
    val ocrKie = "ocr/layout_kie_$suffix.onnx"
    val voiceEncoder = "voice/zipformer_encoder_$suffix.onnx"
    val voiceDecoder = "voice/zipformer_decoder_$suffix.onnx"
    val voiceJoiner = "voice/zipformer_joiner_$suffix.onnx"

    // Keep the baseline demo on V1 for comparison.
    val voiceV5c = BuildConfig.FLAVOR == "production" || variant == "after"

    fun speechEngine(context: Context, encoderThreads: Int = 4) = LocalSpeechToTextEngine(
        context,
        encoderThreads,
        reuseDecoderTensor = voiceV5c,
        optimized = voiceV5c,
        disableArena = voiceV5c,
        reuseBuffers = voiceV5c,
    )

    /** Receipt lines recognized at once when the caller does not say. */
    fun recWorkers(threads: Int): Int = if (before) 1 else threads

    val files = listOf(
        ModelFile("ocr", "ocr/ppocrv6_tiny_det.onnx"),
        ModelFile("ocr", ocrRecognizer),
        ModelFile("ocr", ocrKie),
        ModelFile("voice", voiceEncoder),
        ModelFile("voice", voiceDecoder),
        ModelFile("voice", voiceJoiner),
    )

    /** `encoder_int8` style name of an asset, without folder and extension. */
    fun baseName(asset: String): String = asset.substringAfterLast('/').removeSuffix(".onnx")

    fun sizeOf(context: Context, asset: String): Long =
        context.assets.open(asset).use { it.available().toLong() }
}
