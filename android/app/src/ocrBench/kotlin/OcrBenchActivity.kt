package vn.hoadoninsight.hoadon_insight

import android.app.Activity
import android.os.Bundle
import android.os.Debug
import android.os.SystemClock
import android.util.Log
import android.view.Gravity
import android.view.WindowManager
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedWriter
import java.io.File
import java.io.FileWriter
import kotlin.concurrent.thread

/**
 * Isolated real-device OCR+KIE benchmark runner (INT8 vs FP16 vs FP32).
 *
 * Launch via adb:
 *   adb shell am start -n vn.hoadoninsight.hoadon_insight.dev.ocrbench/vn.hoadoninsight.hoadon_insight.OcrBenchActivity \
 *       --es precision int8 --es run 20261223_1630 --ei threads 4 --ei limit 454
 */
class OcrBenchActivity : Activity() {
    companion object {
        private const val TAG = "OCR_BENCH"
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val label = TextView(this).apply {
            textSize = 18f
            gravity = Gravity.CENTER
            setPadding(32, 32, 32, 32)
            text = "Finmi • OCR 454 Device Bench\nĐang khởi tạo..."
        }
        setContentView(label)

        val precision = (intent.getStringExtra("precision") ?: "ready").lowercase()
        if (precision == "ready") {
            label.text = "Finmi • OCR 454 Device Bench\nReady"
            return
        }
        require(precision in listOf("int8", "fp16", "fp32")) { "Unsupported precision: $precision" }
        val run = intent.getStringExtra("run") ?: "default"
        require(run.matches(Regex("[A-Za-z0-9_\\-]+"))) { "Invalid run id: $run" }
        val threads = intent.getIntExtra("threads", 4).coerceIn(1, 8)
        val recWorkers = intent.getIntExtra("recWorkers", threads).coerceIn(1, 8)
        val disableArena = intent.getBooleanExtra("disableArena", false)
        val eagerCrop = intent.getBooleanExtra("eagerCrop", false)
        val limit = intent.getIntExtra("limit", 454).coerceIn(1, 10000)

        val root = File(checkNotNull(getExternalFilesDir(null)), "ocr_bench")
        val imagesDir = File(root, "images")
        val modelsDir = File(root, "models")
        val outDir = File(filesDir, "ocr_bench/runs/$run/$precision").apply { mkdirs() }
        val resultsFile = File(outDir, "results.jsonl")
        val metaFile = File(outDir, "meta.json")
        val doneFile = File(outDir, "DONE")
        val errorFile = File(outDir, "ERROR")
        doneFile.delete()
        errorFile.delete()

        fun show(msg: String) {
            Log.i(TAG, "[$precision] $msg")
            runOnUiThread { label.text = "Finmi • OCR 454 Bench [$precision]\n$msg" }
        }

        thread(name = "ocr-bench-runner") {
            try {
                val bench = DeviceBench(applicationContext)
                fun snapshot(): JSONObject = JSONObject(bench.sample()).put("pssKb", Debug.getPss())

                val recFile: File? = when (precision) {
                    "fp16" -> File(modelsDir, "viesvtr_fp16.onnx")
                    "fp32" -> File(modelsDir, "viesvtr_fp32.onnx")
                    else -> null
                }
                val kieFile: File? = when (precision) {
                    "fp16" -> File(modelsDir, "layout_kie_fp16.onnx")
                    "fp32" -> File(modelsDir, "layout_kie_fp32.onnx")
                    else -> null
                }
                if (recFile != null && !recFile.isFile) throw IllegalStateException("Missing ${recFile.absolutePath}")
                if (kieFile != null && !kieFile.isFile) throw IllegalStateException("Missing ${kieFile.absolutePath}")

                val detAssetSize = try { assets.openFd("ocr/ppocrv6_tiny_det.onnx").use { it.length } } catch (_: Throwable) { -1L }
                val recAssetSize = recFile?.length() ?: try { assets.openFd("ocr/viesvtr_int8_static.onnx").use { it.length } } catch (_: Throwable) { -1L }
                val kieAssetSize = kieFile?.length() ?: try { assets.openFd("ocr/layout_kie_int8.onnx").use { it.length } } catch (_: Throwable) { -1L }

                val allImages = (imagesDir.listFiles { f ->
                    f.isFile && (f.name.endsWith(".jpg", true) || f.name.endsWith(".png", true) || f.name.endsWith(".jpeg", true))
                } ?: emptyArray()).sortedBy { it.name }.take(limit)

                if (allImages.isEmpty()) throw IllegalStateException("No images in ${imagesDir.absolutePath}")

                val doneIds = mutableSetOf<String>()
                if (resultsFile.isFile) {
                    resultsFile.forEachLine(Charsets.UTF_8) { line ->
                        if (line.isBlank()) return@forEachLine
                        try {
                            val id = JSONObject(line).optString("image_id")
                            if (id.isNotEmpty()) doneIds.add(id)
                        } catch (_: Throwable) {
                        }
                    }
                }

                show("Base snapshot & loading models ($threads threads, $recWorkers workers, arena=${!disableArena})...")
                val memBase = snapshot()

                val engine = LocalReceiptOcrEngine(
                    context = applicationContext,
                    threads = threads,
                    recModelFile = recFile,
                    recWorkers = recWorkers,
                    kieModelFile = kieFile,
                    disableArena = disableArena,
                    eagerCrop = eagerCrop,
                )
                val initStart = SystemClock.elapsedRealtimeNanos()
                engine.warmUp()
                val initMs = (SystemClock.elapsedRealtimeNanos() - initStart) / 1_000_000L
                val memLoaded = snapshot()
                show("Loaded in ${initMs}ms • resuming ${doneIds.size}/${allImages.size}")

                var processed = doneIds.size
                var errors = 0
                val runStart = SystemClock.elapsedRealtimeNanos()

                BufferedWriter(FileWriter(resultsFile, true)).use { writer ->
                    for (imgFile in allImages) {
                        if (imgFile.name in doneIds) continue
                        try {
                            val bytes = imgFile.readBytes()
                            val t0 = SystemClock.elapsedRealtimeNanos()
                            val res = engine.recognizeReceipt(bytes)
                            val wallMs = (SystemClock.elapsedRealtimeNanos() - t0) / 1_000_000L
                            val mem = snapshot()

                            val linesArr = JSONArray()
                            for (line in res.lines) {
                                val lo = JSONObject()
                                    .put("text", line.text)
                                    .put("confidence", line.confidence)
                                    .put("x1", line.x1)
                                    .put("y1", line.y1)
                                    .put("x2", line.x2)
                                    .put("y2", line.y2)
                                if (line.kieProbs != null) {
                                    val pa = JSONArray()
                                    for (p in line.kieProbs) pa.put(p)
                                    lo.put("kieProbs", pa)
                                }
                                linesArr.put(lo)
                            }
                            val ocrObj = JSONObject()
                                .put("imageWidth", res.imageWidth)
                                .put("imageHeight", res.imageHeight)
                                .put("rotation", res.rotation)
                                .put("detMs", res.detMs)
                                .put("recMs", res.recMs)
                                .put("kieMs", res.kieMs)
                                .put("totalMs", res.detMs + res.recMs + res.kieMs)
                                .put("modelName", res.modelName)
                                .put("lines", linesArr)

                            val row = JSONObject()
                                .put("image_id", imgFile.name)
                                .put("wallMs", wallMs)
                                .put("rssKb", mem.optLong("rssKb"))
                                .put("peakRssKb", mem.optLong("peakRssKb"))
                                .put("pssKb", mem.optLong("pssKb"))
                                .put("nativeHeapKb", mem.optLong("nativeHeapKb"))
                                .put("batteryTempC", mem.opt("batteryTempC"))
                                .put("batteryPct", mem.opt("batteryPct"))
                                .put("thermalStatus", mem.opt("thermalStatus"))
                                .put("ocr", ocrObj)

                            writer.write(row.toString())
                            writer.newLine()
                            writer.flush()
                            processed++
                            if (processed % 10 == 0 || processed == allImages.size || processed <= 5) {
                                show("$processed/${allImages.size} • ${imgFile.name}\ndet=${res.detMs} rec=${res.recMs} kie=${res.kieMs} wall=${wallMs}ms\nRSS=${mem.optLong("rssKb") / 1024}MB Temp=${mem.opt("batteryTempC")}C")
                            }
                        } catch (t: Throwable) {
                            errors++
                            Log.e(TAG, "[$precision] Error on ${imgFile.name}: ${t.message}", t)
                        }
                    }
                }

                val totalWallMs = (SystemClock.elapsedRealtimeNanos() - runStart) / 1_000_000L
                val memEnd = snapshot()
                engine.close()

                val meta = JSONObject()
                    .put("deviceInfo", JSONObject(bench.deviceInfo()))
                    .put("precision", precision)
                    .put("run", run)
                    .put("threads", threads)
                    .put("recWorkers", recWorkers)
                    .put("disableArena", disableArena)
                    .put("eagerCrop", eagerCrop)
                    .put("limit", limit)
                    .put("totalImages", allImages.size)
                    .put("processedCount", processed)
                    .put("errorCount", errors)
                    .put("initMs", initMs)
                    .put("totalWallMs", totalWallMs)
                    .put("modelSizesBytes", JSONObject()
                        .put("det", detAssetSize)
                        .put("rec", recAssetSize)
                        .put("kie", kieAssetSize))
                    .put("memoryBase", memBase)
                    .put("memoryLoaded", memLoaded)
                    .put("memoryEnd", memEnd)
                metaFile.writeText(meta.toString(2), Charsets.UTF_8)
                doneFile.writeText("OK processed=$processed errors=$errors wallMs=$totalWallMs\n", Charsets.UTF_8)
                show("DONE! $processed/${allImages.size} errors=$errors\ninit=${initMs}ms total=${totalWallMs / 1000}s\npeakRSS=${memEnd.optLong("peakRssKb") / 1024}MB")
            } catch (t: Throwable) {
                Log.e(TAG, "[$precision] FATAL: ${t.message}", t)
                val msg = "${t.javaClass.name}: ${t.message}\n${t.stackTraceToString().take(2000)}"
                errorFile.writeText(msg, Charsets.UTF_8)
                show("FAILED:\n${t.message}")
            }
        }
    }
}
