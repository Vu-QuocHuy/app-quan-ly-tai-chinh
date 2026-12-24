package vn.hoadoninsight.hoadon_insight

import android.app.ActivityManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.Debug
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.system.Os
import android.system.OsConstants
import io.flutter.plugin.common.BinaryMessenger
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * Device benchmark bridge for the AI Lab (`hoadoninsight/device_bench`).
 *
 * Runs the production OCR / STT engines on files of the benchmark folder
 * (`<external files>/bench`, filled with `adb push`) with a chosen thread
 * count and recognizer file, and reports memory and temperature samples.
 * Only files inside that folder can be read.
 */
class DeviceBench(private val context: Context) {
    private val executor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())

    // Engines live on [executor]; one cached instance per configuration.
    private var ocrKey: String? = null
    private var ocrEngine: LocalReceiptOcrEngine? = null
    private var sttKey: Int? = null
    private var sttEngine: LocalSpeechToTextEngine? = null

    private val benchDir: File?
        get() = context.getExternalFilesDir(null)?.let { File(it, "bench") }

    private fun prepareBenchDir(): File? {
        val root = benchDir ?: return null
        val models = File(root, "models")
        val target = File(models, "viesvtr_fp32_app_bench.onnx")
        if (target.isFile) return root
        if (!models.isDirectory && !models.mkdirs()) {
            throw IllegalStateException("Không tạo được thư mục mô hình đo")
        }
        val pending = File(models, "${target.name}.tmp")
        pending.delete()
        context.assets.open("bench_models/ocr/viesvtr_fp32.onnx").use { input ->
            pending.outputStream().use { output -> input.copyTo(output) }
        }
        if (!pending.renameTo(target)) {
            pending.delete()
            throw IllegalStateException("Không chép được mô hình OCR FP32")
        }
        return root
    }

    fun register(messenger: BinaryMessenger) {
        MethodChannel(messenger, "hoadoninsight/device_bench").setMethodCallHandler { call, result ->
            when (call.method) {
                "benchDir" -> runOnExecutor(result) { prepareBenchDir()?.absolutePath }
                "deviceInfo" -> result.success(deviceInfo())
                "sample" -> result.success(sample())
                "resetPeak" -> result.success(resetPeakRss())
                "ocr" -> runOnExecutor(result) { ocr(call) }
                "stt" -> runOnExecutor(result) { stt(call) }
                "release" -> runOnExecutor(result) { releaseEngines(); null }
                else -> result.notImplemented()
            }
        }
    }

    private fun runOnExecutor(result: MethodChannel.Result, block: () -> Any?) {
        executor.execute {
            try {
                val value = block()
                mainHandler.post { result.success(value) }
            } catch (e: OutOfMemoryError) {
                mainHandler.post { result.error("out_of_memory", "Hết bộ nhớ khi đo", null) }
            } catch (e: Throwable) {
                mainHandler.post { result.error("bench_failed", e.message ?: e.javaClass.simpleName, null) }
            }
        }
    }

    /** Resolves [path] and refuses anything outside the benchmark folder. */
    private fun benchFile(path: String?): File {
        val root = benchDir?.canonicalFile ?: throw IllegalStateException("Không có bộ nhớ ngoài")
        val file = File(path ?: throw IllegalArgumentException("Thiếu đường dẫn")).canonicalFile
        if (!file.path.startsWith(root.path + File.separator)) {
            throw IllegalArgumentException("Tệp phải nằm trong ${root.path}")
        }
        if (!file.isFile) throw IllegalArgumentException("Không thấy tệp ${file.name}")
        return file
    }

    private fun ocr(call: MethodCall): Map<String, Any?> {
        val image = benchFile(call.argument<String>("path"))
        val threads = (call.argument<Int>("threads") ?: 4).coerceIn(1, 8)
        val recPath = call.argument<String>("recModel")
        val recFile = recPath?.let { benchFile(it) }
        // Lines recognized at once (1 = one line after another); default = the app's setting.
        val recWorkers = (call.argument<Int>("recWorkers") ?: threads).coerceIn(1, 8)
        val key = "$threads|$recWorkers|${recFile?.path ?: "bundled"}"
        // The first call of a new engine also loads the ONNX sessions.
        val coldStart = ocrKey != key
        if (coldStart) {
            ocrEngine?.close()
            ocrEngine = LocalReceiptOcrEngine(context, threads, recFile, recWorkers)
            ocrKey = key
        }
        val engine = ocrEngine!!
        val bytes = image.readBytes()
        val started = SystemClock.elapsedRealtimeNanos()
        val ocr = engine.recognizeReceipt(bytes)
        val wallMs = (SystemClock.elapsedRealtimeNanos() - started) / 1_000_000L
        return mapOf(
            "imageWidth" to ocr.imageWidth,
            "imageHeight" to ocr.imageHeight,
            "rotation" to ocr.rotation,
            "detMs" to ocr.detMs,
            "recMs" to ocr.recMs,
            "kieMs" to ocr.kieMs,
            "totalMs" to (ocr.detMs + ocr.recMs + ocr.kieMs),
            "wallMs" to wallMs,
            "coldStart" to coldStart,
            "recWorkers" to recWorkers,
            "modelName" to ocr.modelName,
            "lines" to ocr.lines.map { line ->
                buildMap<String, Any?> {
                    put("text", line.text)
                    put("confidence", line.confidence)
                    put("x1", line.x1)
                    put("y1", line.y1)
                    put("x2", line.x2)
                    put("y2", line.y2)
                    if (line.kieProbs != null) put("kieProbs", line.kieProbs)
                }
            },
        )
    }

    private fun stt(call: MethodCall): Map<String, Any?> {
        val wav = benchFile(call.argument<String>("path"))
        val threads = (call.argument<Int>("threads") ?: 4).coerceIn(1, 8)
        val coldStart = sttKey != threads
        if (coldStart) {
            sttEngine?.close()
            sttEngine = LocalSpeechToTextEngine(context, threads, benchmarkFp32 = true)
            sttKey = threads
        }
        val started = SystemClock.elapsedRealtimeNanos()
        val stt = sttEngine!!.transcribeWav(wav.readBytes(), "vi-VN")
        val wallMs = (SystemClock.elapsedRealtimeNanos() - started) / 1_000_000L
        return mapOf(
            "text" to stt.text,
            "audioMs" to stt.audioMs,
            "vadMs" to stt.vadMs,
            "encodeMs" to stt.encodeMs,
            "decodeMs" to stt.decodeMs,
            "totalMs" to stt.totalMs,
            "wallMs" to wallMs,
            "coldStart" to coldStart,
            "modelName" to stt.modelName,
        )
    }

    private fun releaseEngines() {
        ocrEngine?.close()
        ocrEngine = null
        ocrKey = null
        sttEngine?.close()
        sttEngine = null
        sttKey = null
    }

    internal fun deviceInfo(): Map<String, Any?> {
        val activityManager = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val memory = ActivityManager.MemoryInfo().also { activityManager.getMemoryInfo(it) }
        val packageInfo = context.packageManager.getPackageInfo(context.packageName, 0)
        return mapOf(
            "manufacturer" to Build.MANUFACTURER,
            "model" to Build.MODEL,
            "device" to Build.DEVICE,
            "hardware" to Build.HARDWARE,
            "isEmulator" to isEmulator(),
            "socManufacturer" to if (Build.VERSION.SDK_INT >= 31) Build.SOC_MANUFACTURER else null,
            "socModel" to if (Build.VERSION.SDK_INT >= 31) Build.SOC_MODEL else Build.HARDWARE,
            "androidRelease" to Build.VERSION.RELEASE,
            "sdkInt" to Build.VERSION.SDK_INT,
            "incremental" to Build.VERSION.INCREMENTAL,
            "abis" to Build.SUPPORTED_ABIS.toList(),
            "cpuCores" to Runtime.getRuntime().availableProcessors(),
            "totalRamMb" to memory.totalMem / (1024 * 1024),
            "pageSizeBytes" to Os.sysconf(OsConstants._SC_PAGESIZE),
            "packageName" to context.packageName,
            "versionName" to packageInfo.versionName,
        )
    }

    /** Emulator timings are not phone timings: the summary flags them. */
    private fun isEmulator(): Boolean {
        val hw = Build.HARDWARE.lowercase()
        val fp = Build.FINGERPRINT.lowercase()
        val model = Build.MODEL.lowercase()
        return hw.contains("ranchu") || hw.contains("goldfish") ||
            fp.startsWith("generic") || fp.contains("emulator") ||
            model.contains("sdk_gphone") || model.contains("emulator") ||
            Build.PRODUCT.lowercase().contains("sdk")
    }

    /** Memory of this process and the device temperature right now. */
    internal fun sample(): Map<String, Any?> {
        val status = readProcStatus()
        val battery = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val tempTenths = battery?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Int.MIN_VALUE)
        val level = battery?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = battery?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
        val power = context.getSystemService(Context.POWER_SERVICE) as PowerManager
        return mapOf(
            "rssKb" to status["VmRSS"],
            "peakRssKb" to status["VmHWM"],
            "nativeHeapKb" to Debug.getNativeHeapAllocatedSize() / 1024,
            "batteryTempC" to tempTenths?.takeIf { it != Int.MIN_VALUE }?.let { it / 10.0 },
            "batteryPct" to if (level >= 0 && scale > 0) level * 100 / scale else null,
            "thermalStatus" to if (Build.VERSION.SDK_INT >= 29) power.currentThermalStatus else null,
            "uptimeMs" to SystemClock.elapsedRealtime(),
        )
    }

    private fun readProcStatus(): Map<String, Long> = try {
        File("/proc/self/status").readLines().mapNotNull { line ->
            val parts = line.split(":")
            if (parts.size != 2) return@mapNotNull null
            val kb = parts[1].trim().split(" ").firstOrNull()?.toLongOrNull() ?: return@mapNotNull null
            parts[0] to kb
        }.toMap()
    } catch (_: Throwable) {
        emptyMap()
    }

    /** Resets VmHWM (peak RSS) so the next sample reports the peak of one suite. */
    private fun resetPeakRss(): Boolean = try {
        File("/proc/self/clear_refs").writeText("5")
        true
    } catch (_: Throwable) {
        false
    }

    fun dispose() {
        executor.shutdownNow()
        Thread {
            executor.awaitTermination(10, TimeUnit.SECONDS)
            releaseEngines()
        }.apply { isDaemon = true }.start()
    }
}
